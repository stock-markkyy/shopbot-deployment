"""Public storefront with email sign-in and the linked Telegram shop wallet."""

import hmac
import os
import re
import secrets
import smtplib
import threading
import time
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from types import SimpleNamespace
from urllib.parse import urlsplit

import jwt
import qrcode
import requests
from flask import Flask, abort, flash, g, jsonify, make_response, redirect, render_template, request, send_file, session, url_for
from itsdangerous import BadData, URLSafeTimedSerializer
from pymongo.errors import DuplicateKeyError
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from utils.channel_gate_settings import channel_gate_enabled, chat_member_is_joined, validate_channel_settings, validate_group_join_link
from utils.data_guard import work_guard
from utils.group_notifications import settings as group_settings
from web_admin.admin_security import active_path
from web_admin.api_security import rate_limit
from web_admin.buyer_api import purchase_with_wallet
from web_admin import storefront_payments as deposits
from web_admin.storefront_auth import (
    TELEGRAM_ISSUER, TelegramLinkError, TelegramSigningKeyClient, begin_email, email_ready,
    normalize_email, telegram_link_request, telegram_ready, telegram_user_id, verify_email,
)

SHOP_PATH = "/shop"


def _url_at_mount(value: str, mount: str) -> str:
    try:
        parsed = urlsplit(value)
        if (parsed.scheme == "https" and parsed.hostname and parsed.username is None
                and parsed.path.rstrip("/") == mount and not parsed.query and not parsed.fragment):
            return value.rstrip("/")
    except ValueError:
        pass
    return ""


def _money(value) -> str:
    try:
        price = Decimal(str(value if value is not None else 0))
        if price.is_finite():
            formatted = f"{price:.6f}".rstrip("0")
            whole, _, fraction = formatted.partition(".")
            return whole + "." + fraction.ljust(2, "0")
    except (InvalidOperation, ValueError, TypeError):
        pass
    return "0.00"


def _membership(shop, db, user_id):
    raw = shop.get_secret_settings(db)
    targets = []
    try:
        if channel_gate_enabled(raw.get("required_channel_enabled")):
            channel = validate_channel_settings(True, raw.get("required_channel_id"), raw.get("required_channel_join_url"))
            targets.append(("channel", channel["required_channel_id"], channel["required_channel_join_url"]))
        if channel_gate_enabled(raw.get("required_group_enabled")):
            group_id = group_settings(raw)["group_notifications_chat_id"]
            targets.append(("sales group", group_id, validate_group_join_link(True, group_id, raw.get("required_group_join_url"))))
        if not targets:
            return [], False
        token = shop.get_bot_token(db)
        if not token:
            return [], True
        missing = []
        for label, chat_id, link in targets:
            with requests.post(f"https://api.telegram.org/bot{token}/getChatMember",
                               json={"chat_id": int(chat_id) if chat_id.startswith("-") else chat_id, "user_id": user_id},
                               timeout=(3, 4), allow_redirects=False) as response:
                result = response.json()
            if not result.get("ok") or not isinstance(result.get("result"), dict):
                return [], True
            if not chat_member_is_joined(SimpleNamespace(**result["result"])):
                missing.append((label, link))
        return missing, False
    except (ValueError, requests.RequestException, AttributeError, TypeError):
        return [], True


def create_storefront_app(db, shop, mount=SHOP_PATH):
    app = Flask(__name__, static_folder="static/storefront", static_url_path="/assets", template_folder="templates/storefront")
    app.db = db
    secret = os.getenv("STOREFRONT_SECRET_KEY", "").strip()
    bot_name = os.getenv("STOREFRONT_BOT_USERNAME", "").strip().lstrip("@")
    smtp_port = os.getenv("STOREFRONT_SMTP_PORT", "587").strip()
    app.config.update(
        SECRET_KEY=secret if len(secret) >= 32 else secrets.token_hex(32),
        MAX_CONTENT_LENGTH=16384, SESSION_COOKIE_NAME="shop_web_session", SESSION_COOKIE_PATH=mount,
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7), SESSION_REFRESH_EACH_REQUEST=False,
        SHOP_SECRET_CONFIGURED=len(secret) >= 32, SHOP_NAME=os.getenv("STOREFRONT_NAME", "Stock Markkyy").strip() or "Stock Markkyy",
        SHOP_URL=_url_at_mount(os.getenv("STOREFRONT_URL", "").strip(), mount),
        SHOP_BOT_URL=f"https://t.me/{bot_name}" if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", bot_name) else "",
        SHOP_SMTP_HOST=os.getenv("STOREFRONT_SMTP_HOST", "").strip(),
        SHOP_SMTP_PORT=int(smtp_port) if smtp_port.isdecimal() and 1 <= int(smtp_port) <= 65535 else 587,
        SHOP_SMTP_USER=os.getenv("STOREFRONT_SMTP_USER", ""),
        SHOP_SMTP_PASSWORD=os.getenv("STOREFRONT_SMTP_PASSWORD", ""),
        SHOP_RESEND_API_KEY=os.getenv("STOREFRONT_RESEND_API_KEY", "").strip(),
        SHOP_EMAIL_FROM=os.getenv("STOREFRONT_FROM_EMAIL", "").strip(),
        SHOP_TELEGRAM_CLIENT_ID=os.getenv("TELEGRAM_LOGIN_CLIENT_ID", "").strip(),
        SHOP_TELEGRAM_SECRET=os.getenv("TELEGRAM_LOGIN_CLIENT_SECRET", "").strip(),
    )
    app.extensions["shop_telegram_jwks"] = TelegramSigningKeyClient(TELEGRAM_ISSUER + "/.well-known/jwks.json", timeout=6)
    app.config["SHOP_CRYPTO_DEPOSITS"] = deposits.ensure_deposit_indexes(db)
    db.storefront_accounts.create_index("telegram_user_id", unique=True, sparse=True)
    db.storefront_email_challenges.create_index("expires_at", expireAfterSeconds=0)
    quote = URLSafeTimedSerializer(app.secret_key, salt="storefront-wallet-checkout")
    stock_cache = {"timestamp": 0.0, "products": []}
    stock_lock = threading.Lock()

    @app.before_request
    def session_account():
        if request.endpoint == "static":
            return
        email = session.get("email")
        g.account = db.storefront_accounts.find_one({"_id": email}) if email else None
        uid = (g.account or {}).get("telegram_user_id")
        g.wallet = db.users.find_one({"user_id": uid, "blocked": {"$ne": True}}) if uid else None

    @app.after_request
    def security_headers(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self'; style-src 'self'; script-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self' https://oauth.telegram.org"
        )
        return response

    @app.context_processor
    def common_context():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return {"shop_name": app.config["SHOP_NAME"], "bot_url": app.config["SHOP_BOT_URL"],
                "account": g.get("account"), "wallet": g.get("wallet"), "csrf_token": session["csrf"], "money": _money}

    def check_csrf():
        expected = session.get("csrf")
        received = request.form.get("csrf", "")
        if not expected or not received.isascii() or not hmac.compare_digest(expected, received):
            abort(403)

    def wallet_redirect():
        return redirect(url_for("wallet" if g.account else "login"))

    def resume_checkout():
        product_id = session.get("checkout_product")
        if product_id:
            return redirect(url_for("checkout", product_id=product_id))
        return redirect(url_for("wallet"))

    def current_products():
        with stock_lock:
            now = time.monotonic()
            if not stock_cache["timestamp"] or stock_cache["timestamp"] + 20 <= now:
                products = shop.get_products_with_availability(db)
                stock_cache.update(timestamp=now, products=[row for row in products if row.get("api_enabled") is not False])
            return stock_cache["products"]

    def normalize_product(row, prices=None):
        wallet = g.wallet
        override = (prices or {}).get(shop.product_name_key(row["name"]))
        product = shop.product_effective_price(row, wallet, override) if wallet else row
        product_id = shop.public_api_product_id(row)
        return {"id": product_id, "name": row["name"], "group": str(row.get("shop_group") or "Products"),
                "description": row.get("description_en") or row.get("description") or "",
                "stock": max(0, int(row.get("available_stock") or 0)), "price": product.get("price_usdt", 0),
                "min": shop.parse_positive_int(row.get("min_order_quantity"), 1, minimum=1),
                "max": shop.parse_positive_int(row.get("max_order_quantity"), 100, minimum=1)}

    @app.get("/")
    def index():
        query = request.args.get("q", "").strip()[:100]
        selected = request.args.get("group", "").strip()[:100]
        in_stock = request.args.get("stock") == "1"
        sort = request.args.get("sort", "")
        if sort not in {"price-asc", "price-desc", "name"}:
            sort = ""
        wallet = g.wallet
        prices = shop.user_product_custom_price_map(db, wallet["user_id"]) if wallet else {}
        products = []
        groups = set()
        for row in current_products():
            product = normalize_product(row, prices)
            if product["price"] <= 0:
                continue
            groups.add(product["group"])
            if selected and product["group"] != selected:
                continue
            if query.casefold() not in f"{product['name']} {product['group']}".casefold():
                continue
            if in_stock and product["stock"] < product["min"]:
                continue
            products.append(product)
        if sort.startswith("price"):
            products.sort(key=lambda product: product["price"], reverse=sort == "price-desc")
        elif sort == "name":
            products.sort(key=lambda product: product["name"].casefold())
        else:
            products.sort(key=lambda product: product["stock"] < product["min"])
        featured = None
        nord_feature = False
        if products and not (query or selected or in_stock or sort):
            available = [item for item in products if item["stock"] >= item["min"] and item["max"] >= item["min"]]
            nord = next((item for item in products
                         if re.search(r"\bnord[\s-]*vpn\b", item["name"], re.IGNORECASE)
                         and re.search(r"\b(?:3|three)[\s–—-]*m(?:os?|onths?)?\b", item["name"], re.IGNORECASE)), None)
            featured = nord or (available or products)[0]
            nord_feature = nord is not None
        return render_template("index.html", products=products, groups=sorted(groups, key=str.casefold), query=query,
                               selected=selected, in_stock=in_stock, sort=sort, filtered=bool(query or selected or in_stock),
                               featured=featured, nord_feature=nord_feature,
                               maintenance=shop.get_setting(db, "maintenance_mode", False))

    @app.get("/login")
    def login():
        product_id = request.args.get("product", "").strip()
        if product_id and len(product_id) <= 100:
            session["checkout_product"] = product_id
        if g.account:
            return resume_checkout() if g.wallet else wallet_redirect()
        return render_template("login.html", ready=email_ready(app.config), has_challenge=bool(session.get("challenge")))

    @app.post("/login/send")
    def send_code():
        check_csrf()
        if not email_ready(app.config):
            abort(503)
        email = normalize_email(request.form.get("email", ""))
        if email is None:
            flash("Enter a valid email address.")
            return redirect(url_for("login"))
        requester = session.setdefault("email_requester", secrets.token_urlsafe(18))
        if (rate_limit(db, f"shop-email-ip:{request.remote_addr or 'unknown'}", 60)
                or rate_limit(db, f"shop-email-browser:{requester}", 4)
                or rate_limit(db, f"shop-email-address:{email}", 2)):
            flash("Please wait a minute before requesting another code.")
            return redirect(url_for("login"))
        try:
            session["challenge"] = begin_email(db, app.config, email=email, previous=session.get("challenge"), now=shop.utcnow())
        except (OSError, ValueError, smtplib.SMTPException) as error:
            app.logger.warning("Could not send storefront sign-in email (%s)", type(error).__name__)
            flash("The sign-in email could not be sent. Try again in a moment.")
            return redirect(url_for("login"))
        flash("Check your inbox for your six-digit sign-in code.")
        return redirect(url_for("login"))

    @app.post("/login/verify")
    def confirm_code():
        check_csrf()
        challenge = session.get("challenge")
        email = verify_email(db, app.config, challenge=challenge, code=request.form.get("code", "").strip(), now=shop.utcnow()) if challenge and email_ready(app.config) else None
        if email is None:
            flash("That code couldn’t be verified. Check it or request a new one.")
            return redirect(url_for("login"))
        try:
            db.storefront_accounts.update_one({"_id": email}, {"$setOnInsert": {"created_at": shop.utcnow()}}, upsert=True)
        except DuplicateKeyError:
            # A second independently verified browser can create the account first.
            if not db.storefront_accounts.find_one({"_id": email}, {"_id": 1}):
                raise
        product_id = session.get("checkout_product")
        session.clear()
        session["email"] = email
        session.permanent = True
        if product_id:
            session["checkout_product"] = product_id
            if db.storefront_accounts.find_one({"_id": email, "telegram_user_id": {"$exists": True}}):
                return resume_checkout()
        return redirect(url_for("wallet"))

    @app.post("/logout")
    def logout():
        check_csrf()
        session.clear()
        return redirect(url_for("index"))

    @app.get("/wallet")
    def wallet():
        if not g.account:
            return redirect(url_for("login"))
        activity = list(db.pending_payments.find(
            {"user_id": g.wallet["user_id"], "web_deposit": True}
        ).sort("created_at", -1).limit(8)) if g.wallet else []
        return render_template("wallet.html", ready=telegram_ready(app.config), activity=activity,
                               now_ts=shop.utcnow().timestamp(),
                               checkout_product=session.get("checkout_product"))

    def available_deposits():
        settings = shop.get_payment_settings(db)
        manual = shop.get_setting(db, deposits.METHODS_KEY, [])
        return deposits.deposit_methods(settings, manual, crypto_ready=app.config["SHOP_CRYPTO_DEPOSITS"]), deposits.deposit_minimum(settings)

    @app.get("/deposit")
    def deposit():
        if not g.wallet:
            return wallet_redirect()
        methods, minimum = available_deposits()
        return render_template("deposit.html", methods=methods.values(), minimum=minimum, form_id=secrets.token_hex(16))

    @app.post("/deposit")
    def open_deposit():
        check_csrf()
        if not g.wallet:
            return wallet_redirect()
        user_id = g.wallet["user_id"]
        form_id = request.form.get("form_id", "")
        if deposits.FORM_ID.fullmatch(form_id):
            existing = deposits.find_deposit(db, "WEB-" + form_id.upper(), user_id)
            if existing:
                return redirect(url_for("deposit_detail", ref_id=existing["ref_id"]))
        methods, minimum = available_deposits()
        method = methods.get(request.form.get("method", ""))
        if not method:
            flash("Choose an available payment method.")
            return redirect(url_for("deposit"))
        if rate_limit(db, f"shop-deposit:{user_id}", 8):
            flash("Please wait a minute before opening another deposit.")
            return redirect(url_for("wallet"))
        try:
            timeout = max(1, shop.get_runtime_int(db, "payment_timeout_minutes", 30))
            row = deposits.create_deposit(db, form_id=form_id, user_id=user_id, method=method,
                                          amount_text=request.form.get("amount", "").strip(), minimum=minimum,
                                          now=shop.utcnow(), timeout_minutes=timeout)
        except deposits.DepositError as error:
            flash(str(error))
            return redirect(url_for("deposit"))
        return redirect(url_for("deposit_detail", ref_id=row["ref_id"]))

    def own_deposit(ref_id):
        row = deposits.find_deposit(db, ref_id, g.wallet["user_id"])
        if not row:
            abort(404)
        return row

    @app.get("/deposit/<ref_id>")
    def deposit_detail(ref_id):
        if not g.wallet:
            return wallet_redirect()
        row = own_deposit(ref_id)
        return render_template("deposit_detail.html", row=row, checkout_product=session.get("checkout_product"),
                               expired=row["web_method"]["kind"] == "crypto" and row["web_pay_before"] <= shop.utcnow().timestamp())

    @app.get("/deposit/<ref_id>/status")
    def deposit_status(ref_id):
        if not g.wallet:
            abort(403)
        return jsonify(status=own_deposit(ref_id)["status"])

    @app.get("/deposit/<ref_id>/qr")
    def deposit_qr(ref_id):
        if not g.wallet:
            abort(403)
        method = own_deposit(ref_id)["web_method"]
        if method["kind"] != "crypto":
            abort(404)
        buffer = BytesIO()
        qrcode.make(method["destination"]).save(buffer, format="PNG")
        buffer.seek(0)
        return send_file(buffer, mimetype="image/png")

    @app.post("/deposit/<ref_id>")
    def check_deposit(ref_id):
        check_csrf()
        if not g.wallet:
            return wallet_redirect()
        row = own_deposit(ref_id)
        detail_url = url_for("deposit_detail", ref_id=ref_id)
        if rate_limit(db, f"shop-check-deposit:{g.wallet['user_id']}", 8):
            flash("Please wait a minute before checking another transfer.")
            return redirect(detail_url)
        try:
            with work_guard(db, wait=False):
                if row["status"] == "web_payment_verified":
                    if not deposits.settle_deposit(db, row, shop.utcnow()):
                        flash("This deposit is confirmed and waiting to be added to your wallet.")
                elif row["status"] == "web_payment_open":
                    reference = request.form.get("reference", "").strip()
                    if row["web_method"]["kind"] == "crypto":
                        if not app.config["SHOP_CRYPTO_DEPOSITS"]:
                            flash("Crypto verification is temporarily unavailable. Keep your transfer reference and try again later.")
                        elif not deposits.verify_crypto(db, row, reference, find_used_hash=shop._find_used_usdt_tx_hash, now=shop.utcnow()):
                            flash("This deposit is still processing. Check again in a moment.")
                    else:
                        deposits.submit_manual(db, row, reference, shop.utcnow())
        except deposits.DepositError as error:
            flash(str(error))
        except RuntimeError:
            flash("The shop is busy. You can check this same deposit again in a moment.")
        return redirect(detail_url)

    @app.post("/wallet/link")
    def link_telegram():
        check_csrf()
        if not g.account:
            return redirect(url_for("login"))
        if not telegram_ready(app.config):
            abort(503)
        if g.account.get("telegram_user_id"):
            return redirect(url_for("wallet"))
        url, pending = telegram_link_request(app.config, now=shop.utcnow(), email=g.account["_id"])
        session["telegram_link"] = pending
        return redirect(url)

    @app.get("/auth/telegram/callback")
    def telegram_callback():
        pending = session.pop("telegram_link", None)
        state = request.args.get("state", "")
        code = request.args.get("code", "")
        if (not g.account or not pending or pending.get("email") != g.account["_id"]
                or not state.isascii() or not hmac.compare_digest(pending["state"], state)
                or not 0 <= shop.utcnow().timestamp() - pending["started_at"] <= 600 or not code or len(code) > 1024):
            flash("Telegram linking expired. Start again from your wallet.")
            return wallet_redirect()
        try:
            uid = telegram_user_id(app.config, code, pending["verifier"])
        except (requests.RequestException, jwt.PyJWTError, ValueError, KeyError, AttributeError) as error:
            reason = str(error) if isinstance(error, TelegramLinkError) else type(error).__name__
            app.logger.warning("Telegram linking could not be verified (%s)", reason)
            flash("Telegram linking could not be verified. Try again from your wallet.")
            return redirect(url_for("wallet"))
        if not db.users.find_one({"user_id": uid, "blocked": {"$ne": True}}):
            flash("Open the Telegram bot and start it first, then link your wallet here.")
            return redirect(url_for("wallet"))
        try:
            linked = db.storefront_accounts.update_one(
                {"_id": g.account["_id"], "telegram_user_id": {"$exists": False}},
                {"$set": {"telegram_user_id": uid, "linked_at": shop.utcnow()}},
            )
        except DuplicateKeyError:
            flash("This Telegram wallet is already linked to a website email.")
            return redirect(url_for("wallet"))
        if linked.modified_count:
            flash("Your Telegram wallet is linked.")
        return resume_checkout()

    @app.get("/checkout/<product_id>")
    def checkout(product_id):
        if g.wallet and g.wallet.get("api_enabled") is False:
            abort(403)
        found = next((row for row in current_products() if shop.public_api_product_id(row) == product_id), None)
        if found is None:
            abort(404)
        product = normalize_product(found, shop.user_product_custom_price_map(db, g.wallet["user_id"]) if g.wallet else {})
        if product["price"] <= 0:
            abort(404)
        ticket = None
        if g.account:
            session["checkout_product"] = product_id
        if g.wallet:
            ticket = quote.dumps({"user": g.wallet["user_id"], "product": product_id,
                                  "price": str(product["price"]), "id": "web-" + secrets.token_hex(16)})
        return render_template("checkout.html", product=product, ticket=ticket,
                               maintenance=shop.get_setting(db, "maintenance_mode", False))

    @app.post("/checkout/<product_id>")
    def pay(product_id):
        check_csrf()
        if not g.wallet:
            return wallet_redirect()
        if g.wallet.get("api_enabled") is False:
            abort(403)
        signed_quote = request.form.get("ticket", "")
        try:
            fields = quote.loads(signed_quote, max_age=900)
        except BadData:
            flash("This checkout expired. Review the current price before buying.")
            return redirect(url_for("checkout", product_id=product_id))
        if fields["user"] != g.wallet["user_id"] or fields["product"] != product_id:
            abort(403)
        uid = g.wallet["user_id"]
        if rate_limit(db, f"shop-purchase:{uid}", 10):
            flash("Please wait a minute before trying another checkout.")
            return redirect(url_for("orders"))
        missing, unavailable = _membership(shop, db, uid)
        if unavailable or missing:
            return render_template("membership.html", missing=missing, unavailable=unavailable, product_id=product_id), 503 if unavailable else 403
        try:
            with work_guard(db, wait=False):
                response = make_response(purchase_with_wallet(app, shop, g.wallet, {
                    "client_order_id": fields["id"], "product_id": product_id, "quantity": request.form.get("quantity", "1"),
                }, expected_unit_price=Decimal(fields["price"])))
        except RuntimeError:
            flash("The shop is temporarily busy. Check your orders before retrying.")
            return redirect(url_for("orders"))
        result = response.get_json(silent=True) or {}
        order_id = result.get("orderCode")
        if order_id:
            session.pop("checkout_product", None)
            return redirect(url_for("order_detail", order_id=order_id))
        flash(result.get("message") or "Purchase could not be confirmed. Check your orders before retrying.")
        return redirect(url_for("checkout", product_id=product_id) if response.status_code in {400, 404, 409} else url_for("orders"))

    @app.get("/orders")
    def orders():
        if not g.wallet:
            return wallet_redirect()
        items = list(db.orders.find({"user_id": g.wallet["user_id"], "is_replacement": {"$ne": True}},
                                    {"items": 0, "api_purchase_response": 0}).sort("created_at", -1).limit(40))
        return render_template("orders.html", orders=items)

    @app.get("/orders/<order_id>")
    def order_detail(order_id):
        if not g.wallet:
            return wallet_redirect()
        order = db.orders.find_one({"order_id": order_id.upper(), "user_id": g.wallet["user_id"]})
        if order is None:
            abort(404)
        delivered = order.get("status") == "delivered" and not order.get("delivery_revoked")
        items = (order.get("items") or []) if delivered else []
        return render_template("order_detail.html", order=order, items=items)

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(503)
    def error_page(error):
        titles = {403: "Access unavailable", 404: "Page not found", 503: "Shop temporarily unavailable"}
        return render_template("error.html", title=titles[error.code]), error.code

    return app


def mount_storefront(admin, shop):
    path = SHOP_PATH
    if active_path(admin.db) == path:
        path = "/storefront"
    admin.config["STOREFRONT_MOUNT"] = path
    storefront = create_storefront_app(admin.db, shop, mount=path)
    admin.wsgi_app = DispatcherMiddleware(admin.wsgi_app, {path: storefront})
    config = storefront.config
    status = "ready" if email_ready(config) else "unavailable"
    secret_status = "set" if config["SHOP_SECRET_CONFIGURED"] else "missing or too short"
    resend_status = "set" if config["SHOP_RESEND_API_KEY"] else "missing"
    from_status = "set" if config["SHOP_EMAIL_FROM"] else "missing"
    smtp_status = "set" if config["SHOP_SMTP_HOST"] else "missing"
    print(
        f"Storefront email setup: {status} | STOREFRONT_SECRET_KEY={secret_status} | "
        f"STOREFRONT_RESEND_API_KEY={resend_status} | STOREFRONT_FROM_EMAIL={from_status} | "
        f"STOREFRONT_SMTP_HOST={smtp_status}",
        flush=True,
    )

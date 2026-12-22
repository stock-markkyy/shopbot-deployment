"""Public storefront with email sign-in and email or Telegram shop wallets."""

import hashlib
import hmac
import xml.etree.ElementTree as ET
from ipaddress import ip_address
import os
import re
import secrets
import smtplib
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from io import BytesIO
from types import SimpleNamespace
from urllib.parse import quote as url_quote, urlsplit

import jwt
import qrcode
import requests
from flask import Flask, abort, flash, g, jsonify, make_response, redirect, render_template, request, send_file, session, url_for
from itsdangerous import BadData, URLSafeTimedSerializer
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from utils.channel_gate_settings import channel_gate_enabled, chat_member_is_joined, validate_channel_settings, validate_group_join_link
from utils.data_guard import work_guard
from utils.stock_reservations import reserve_stock, release_stock
from utils.group_notifications import settings as group_settings
from web_admin.admin_security import active_path
from web_admin.api_security import rate_limit
from web_admin.pass_copy import session_risk
from web_admin.buyer_api import purchase_with_wallet
from web_admin import storefront_payments as deposits
from web_admin import storefront_listings as listing_settings
from web_admin import storefront_guest as guest
from web_admin import storefront_korapay as korapay
from web_admin.storefront_views import page_response
from web_admin.product_copy import hierarchy
from web_admin.product_guides import guide_slug, is_product_guide, make_guide
from web_admin.product_defaults import brand_for, shorten
from web_admin.pass_preview import pass_image
from web_admin import storefront_seo as seo, shop_features as tools
from web_admin.storefront_auth import (
    TELEGRAM_CALLBACK_PATH, TELEGRAM_ISSUER, TelegramLinkError, TelegramSigningKeyClient, begin_email, email_ready,
    PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, hash_password, new_password, normalize_email, password_matches,
    send_email, telegram_link_request, telegram_ready, telegram_user_id, verify_email, verify_email_record,
)

SHOP_PATH = "/shop"
CART_LIMIT = 12
ORDER_PAGE_SIZE = 20
ORDER_FIELDS = {"order_id": 1, "product_name": 1, "created_at": 1, "quantity": 1,
                "amount_usdt": 1, "status": 1, "delivery_revoked": 1}
ORDER_FILTERS = {
    "": "All orders",
    "open": "In progress",
    "delivered": "Delivered",
    "closed": "Closed",
}
WALLET_ACTIVITY_LABELS = {
    "api_purchase": "Purchase", "api_refund": "Purchase reversal",
    "storefront_topup": "Website deposit", "topup": "Wallet deposit",
    "wallet_purchase": "Purchase", "wallet_refund": "Refund", "admin_adjustment": "Balance adjustment",
}
PRODUCT_KINDS = (
    ("privacy", r"vpns?\b|\bprivacy\b|\bsecurity\b"),
    ("streaming", r"\b(?:streaming|video|music|entertainment|netflix|spotify|youtube|moviebox|prime video)\b"),
    ("creative", r"\b(?:canva|capcut|adobe|design|creativity|creative|editing)\b"),
    ("ai", r"\b(?:ai|chatgpt|claude|gemini|perplexity|lovable)\b"),
    ("productivity", r"\b(?:workspace|productivity|office|microsoft|telegram|social|software)\b"),
    ("gaming", r"\b(?:game|gaming|steam|xbox|playstation)\b"),
)
PRODUCT_CATEGORIES = {
    "privacy": "VPN & Privacy",
    "streaming": "Streaming",
    "creative": "Design & Editing",
    "ai": "AI Tools",
    "productivity": "Productivity",
    "gaming": "Gaming",
    "general": "Other Products",
}
PLAN_TERM = re.compile(r"\b(\d{1,3}|one|three|six|twelve)[\s–—-]*(months?|mos?|m|weeks?|wks?|yrs?|years?|days?|[dwy])\b", re.I)


def _display_shop_name(value):
    return re.sub(r"(?i)\bstock[ -]?markkyy?\b", "Stock Markky", value) if isinstance(value, str) else value


def _product_kind(value):
    return next((kind for kind, pattern in PRODUCT_KINDS if re.search(pattern, value, re.I)), "general")


def _plan_term(value):
    result = PLAN_TERM.search(value)
    if result:
        number = result[1].lower()
        quantity = int(number) if number.isdecimal() else {"one": 1, "three": 3, "six": 6, "twelve": 12}[number]
        unit = {"m": "month", "w": "week", "y": "year", "d": "day"}[result[2][0].lower()]
        return f"{quantity} {unit}{'s' if quantity != 1 else ''}"
    return ""


def _display_date(value):
    try:
        if isinstance(value, (int, float)):
            value = datetime.fromtimestamp(value, timezone.utc)
        elif isinstance(value, str):
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if isinstance(value, datetime):
            return value.strftime("%d %b %Y")
    except (OverflowError, OSError, ValueError):
        pass
    return ""


def _url_at_mount(value: str, mount: str) -> str:
    try:
        parsed = urlsplit(value)
        if (parsed.scheme == "https" and parsed.hostname and parsed.username is None
                and parsed.path.rstrip("/") == mount and not parsed.query and not parsed.fragment):
            return value.rstrip("/")
    except ValueError:
        pass
    return ""


def _storefront_redirects(destination):
    redirects = Flask(__name__, static_folder=None)

    @redirects.get("/", defaults={"path": ""})
    @redirects.get("/<path:path>")
    def moved(path):
        if f"/{path}" == TELEGRAM_CALLBACK_PATH:
            # An in-progress OAuth request is bound to the original host and session.
            return redirect_storefront_path(destination, "wallet", include_query=False)
        return redirect_storefront_path(destination, path)

    return redirects


def redirect_storefront_path(destination, path, *, include_query=True):
    location = f"{destination}/{url_quote(path.lstrip('/'), safe='/')}"
    if include_query and request.query_string:
        location += "?" + request.query_string.decode("latin-1")
    response = redirect(location)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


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


def create_storefront_app(db, shop, mount=SHOP_PATH, *, telegram_callback_path=TELEGRAM_CALLBACK_PATH, next_frontend=False):
    class ShopRequest(Flask.request_class):
        @property
        def max_content_length(self):
            if self.endpoint == "profile" and self.method == "POST":
                return listing_settings.MAX_IMAGE_BYTES + 65536
            return super().max_content_length

    app = Flask(__name__, static_folder="static/storefront", static_url_path="/assets", template_folder="templates/storefront")
    app.db = db
    secret = os.getenv("STOREFRONT_SECRET_KEY", "").strip()
    bot_name = os.getenv("STOREFRONT_BOT_USERNAME", "").strip().lstrip("@")
    smtp_port = os.getenv("STOREFRONT_SMTP_PORT", "587").strip()
    configured_url = os.getenv("STOREFRONT_URL", "").strip()
    shop_url = _url_at_mount(configured_url, mount)
    if not mount and not shop_url:
        shop_url = _url_at_mount(configured_url, SHOP_PATH).removesuffix(SHOP_PATH)
    app.config.update(
        SECRET_KEY=secret if len(secret) >= 32 else secrets.token_hex(32),
        MAX_CONTENT_LENGTH=16384, SESSION_COOKIE_NAME="shop_web_session" if mount else "shop_root_session",
        SESSION_COOKIE_PATH=mount or "/",
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=7), SESSION_REFRESH_EACH_REQUEST=False,
        SHOP_SECRET_CONFIGURED=len(secret) >= 32, SHOP_NAME=_display_shop_name(os.getenv("STOREFRONT_NAME", "").strip() or "Stock Markky"),
        SHOP_URL=shop_url,
        # Comma-separated, individually reviewed public slugs only.
        GOOGLE_PRODUCTS=os.getenv("STOREFRONT_GOOGLE_PRODUCTS", ""),
        SHOP_KORAPAY_ENABLED=os.getenv("STOREFRONT_KORAPAY_ENABLED") == "1",
        SHOP_KORAPAY_SECRET=os.getenv("STOREFRONT_KORAPAY_SECRET_KEY", "").strip(),
        SHOP_TELEGRAM_REDIRECT_URI=shop_url + telegram_callback_path if shop_url else "",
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
    app.request_class = ShopRequest
    app.extensions["shop_telegram_jwks"] = TelegramSigningKeyClient(TELEGRAM_ISSUER + "/.well-known/jwks.json", timeout=6)
    app.config["SHOP_CRYPTO_DEPOSITS"] = deposits.ensure_deposit_indexes(db)
    db.storefront_accounts.create_index("shop_handle", unique=True, sparse=True)
    db.storefront_accounts.create_index("telegram_user_id", unique=True, sparse=True)
    db.storefront_email_challenges.create_index("expires_at", expireAfterSeconds=0)
    db.website_alerts.create_index("accepted_record_expires_at", expireAfterSeconds=0)
    db.website_alerts.create_index([("state", 1), ("due", 1)])
    quote = URLSafeTimedSerializer(app.secret_key, salt="storefront-wallet-checkout")
    guest_quote = URLSafeTimedSerializer(app.secret_key, salt="storefront-guest-checkout")
    db.pending_payments.create_index("guest_account_key", sparse=True)
    db.pending_payments.create_index([("method", 1), ("status", 1), ("korapay_check_at", 1)],
                                     name="website_korapay_checks",
                                     partialFilterExpression={"method": korapay.METHOD})
    stock_cache = {"timestamp": 0.0, "products": []}
    stock_lock = threading.Lock()

    def client_ip():
        peer = request.remote_addr
        if next_frontend and peer in {"127.0.0.1", "::1"}:
            try:
                address = ip_address(request.headers.get("X-Storefront-Client-IP", ""))
                return str(getattr(address, "ipv4_mapped", None) or address)
            except ValueError:
                pass
        return peer or "unknown"

    @app.before_request
    def session_account():
        if request.endpoint in {"static", "product_image", "healthcheck", "legacy_shop", "korapay_webhook"}:
            return
        if request.endpoint in {"login", "wallet", "deposit", "signup"}:
            remember_quantity(request.args.get("product"), request.args.get("quantity"))
        email = session.get("email")
        g.account = db.storefront_accounts.find_one({"_id": email}, {"password_hash": 0, "avatar_data": 0}) if email else None
        if email and (not g.account or g.account.get("auth_version") != session.get("auth_version")):
            g.account = None
            for key in ("email", "auth_version", "telegram_link"):
                session.pop(key, None)
        account = g.account or {}
        uid = account.get("telegram_user_id")
        g.wallet = None
        if uid:
            g.wallet = db.users.find_one({"user_id": uid, "web_only": {"$ne": True}, "blocked": {"$ne": True}})
        elif account.get("web_wallet_id"):
            g.wallet = db.users.find_one({"_id": account["web_wallet_id"], "web_only": True,
                                          "user_id": account["web_user_id"], "blocked": {"$ne": True}})

    @app.after_request
    def security_headers(response):
        image_response = request.endpoint == "product_image" and response.status_code in {200, 206, 304}
        # Only shared storefront assets may be reused between navigations.
        if request.endpoint == "static" and response.status_code in {200, 304}:
            if request.path.endswith(".woff"):
                response.headers["Cache-Control"] = "public, max-age=604800"
            elif request.path.endswith((".css", ".js")) and request.args.get("v", "").isdigit():
                response.headers["Cache-Control"] = "public, max-age=3600"
        elif request.endpoint != "static" and not image_response:
            response.headers["Cache-Control"] = "no-store"
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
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
        integrations = shop.get_setting(db, "storefront_integrations", {}) or {}
        return {"reference_date":g.get("reference_date"), "country":(g.account or {}).get("country",""), "ngn":tools.rate(db,shop), "ga": integrations.get("ga",""), "trust": integrations.get("trust",""), "shop_name": _display_shop_name(presentation().get("name") or app.config["SHOP_NAME"]), "bot_url": app.config["SHOP_BOT_URL"],
                "account": g.get("account"), "wallet": g.get("wallet"), "csrf_token": session["csrf"],
                "money": _money, "display_date": _display_date, "product_kind": _product_kind,
                "password_min": PASSWORD_MIN_LENGTH, "password_max": PASSWORD_MAX_LENGTH,
                "cart_count": len(session.get("cart", {}))}

    def render_page(template, **data):
        if request.endpoint in ("signup","profile"):
            data["countries"] = tools.COUNTRIES
        if next_frontend and request.method == "GET" and request.headers.get("X-Storefront-View") == "next":
            return page_response(template.removesuffix(".html"), common_context(), data,
                                 category_kind=_product_kind, display_date=_display_date)
        return render_template(template, **data)

    def presentation():
        if "storefront_presentation" not in g:
            settings = shop.get_setting(db, listing_settings.SETTINGS_KEY, {})
            g.storefront_presentation = settings if isinstance(settings, dict) else {}
        return g.storefront_presentation

    def check_csrf():
        expected = session.get("csrf")
        received = request.form.get("csrf", "")
        if not expected or not received.isascii() or not hmac.compare_digest(expected, received):
            abort(403)

    def wallet_redirect():
        return redirect(url_for("wallet" if g.account else "login"))

    def remember_quantity(pid, value):
        if pid and len(pid) <= 100 and re.fullmatch(r"[1-9][0-9]{0,4}", value or ""):
            session.update(checkout_product=pid, checkout_quantity=int(value))

    def resume_checkout():
        product_id = session.get("checkout_product")
        if product_id:
            return redirect(url_for("checkout", product_id=product_id))
        return redirect(url_for("dashboard"))

    def available_products(query=None):
        return listing_settings.available_products(db, shop, query)

    def current_products():
        revision = shop.get_setting(db, "storefront_catalogue_revision")
        with stock_lock:
            now = time.monotonic()
            if (not stock_cache["timestamp"] or stock_cache["timestamp"] + 20 <= now
                    or stock_cache.get("revision") != revision):
                stock_cache.update(timestamp=now, revision=revision, products=available_products())
            return stock_cache["products"]

    def manual_window(row, listing):
        minutes = listing_settings.delivery_minutes(listing)
        if (not minutes or listing.get("hidden")
                or row.get("available_stock") != 0 or row.get("api_enabled") is False):
            return 0
        custom = db.website_copy.find_one({"_id": row["_id"]})
        if session_risk(row.get("description"), row.get("description_en"), listing, custom):
            return 0
        return minutes

    def accepts_manual(row, minutes):
        if not row or (request.form.get("delivery_minutes") != str(minutes) and request.form.get("manual_ack") != "1"):
            return False
        current = next(iter(available_products({"_id": row["_id"]})), None)
        listing = db.storefront_listings.find_one({"_id": row["_id"]}, listing_settings.LISTING_FIELDS)
        return bool(current and listing and manual_window(current, listing) == minutes)

    def bulk_maximum(row, listing):
        if listing.get("allow_bulk") is not True or listing.get("hidden") or row.get("available_stock", 0) <= 0:
            return 0
        limit = listing.get("bulk_limit") or 99999
        if type(limit) is not int or not 1 <= limit <= 99999:
            return 0
        return limit

    def website_order_policy(product, quantity, normal_max):
        # Read the current policy on submission. Never trust a client-supplied flag.
        listing = db.storefront_listings.find_one({"_id": product["_id"]}, listing_settings.LISTING_FIELDS) or {}
        if listing.get("hidden"):
            return 0, 0
        if listing.get("allow_bulk") is not True:
            return normal_max, 0
        current = next(iter(available_products({"_id": product["_id"]})), None)
        if not current:
            return 0, 0
        limit = bulk_maximum(current, listing)
        if not limit:
            return normal_max, 0
        shortage = max(0, quantity - current["available_stock"])
        if shortage:
            prefs = db.website_mail.find_one({"_id": "owner"})
            custom = db.website_copy.find_one({"_id": product["_id"]})
            if ((prefs and (not prefs.get("enabled") or "manual" not in prefs.get("topics", [])))
                    or not email_ready(app.config)
                    or session_risk(current.get("description"), current.get("description_en"), listing, custom)):
                return 0, 0
        return limit, shortage

    def normalize_product(row, prices=None, listing=None):
        wallet = g.wallet
        override = (prices or {}).get(shop.product_name_key(row["name"]))
        product = shop.product_effective_price(row, wallet, override) if wallet else row
        product_id = shop.public_api_product_id(row)
        name = (listing or {}).get("website_name") or row["name"]
        group = str(row.get("shop_group") or "").strip()
        kind = _product_kind(f"{name} {group}")
        group = (listing or {}).get("website_category") or group or PRODUCT_CATEGORIES[kind]
        group, subgroup = hierarchy(name, group, (listing or {}).get("website_subgroup"))
        stock = max(0, int(row.get("available_stock") or 0))
        minimum = shop.parse_positive_int(row.get("min_order_quantity"), 1, minimum=1)
        maximum = shop.parse_positive_int(row.get("max_order_quantity"), 100, minimum=1)
        bulk = bulk_maximum(row, listing or {})
        maximum = bulk or maximum
        term = _plan_term(name)
        media = listing or {}
        version = None if media.get("use_art") else media.get("image_version")
        brand = media.get("card_brand", "")
        logo = media.get("logo_version") if brand == "custom" else None
        logo_url = url_for("product_image", product_id=product_id, version="logo-" + logo) if logo else ""
        url = url_for("product_image", product_id=product_id, version=version) if version else ""
        brand_name = media.get("seo_brand") or brand_for(name, brand)
        manual = manual_window(row, media)
        # Use the same effective limit in every quantity input and cart validation.
        if not (bulk or manual):
            maximum = min(stock, maximum)
        return {"manual_minutes": manual, "family":media.get("family",""),"variant":media.get("variant",""),"warranty":media.get("warranty",""),
                "ngn":display_rate(), "public_path": seo.product_path(name, product_id, media.get("seo_slug", "")),
                "seo_title": media.get("seo_title", ""), "seo_description": media.get("seo_description", ""),
                "seo_hidden": bool(media.get("seo_hidden")), "brand_name": brand_name,
                "plan_details": media.get("plan_details", ""),
                "card_brand": brand, "logo_url": logo_url, "card_colour": media.get("card_colour", ""),
                "id": product_id, "name": name, "group": group, "subgroup": subgroup, "term": term, "kind": kind,
                "db_key": row["_id"], "key": str(row["_id"]), "image_url": url, "image_alt": media.get("image_alt") or shorten(name, 160),
                "preview_image": url or url_for("product_image", product_id=product_id, version="pass"),
                "image_width": media.get("image_width"), "image_height": media.get("image_height"),
                "nord_art": term == "3 months" and bool(re.search(r"\bnord[\s-]*vpn\b", name, re.I)),
                "description": row.get("description_en") or row.get("description") or "",
                "stock": stock, "price": product.get("price_usdt", 0), "min": minimum, "max": maximum,
                "available": not manual and maximum >= minimum}

    # Only storefront estimates use this cache. No payment or account data leaves the app.
    fx_lock = threading.Lock()
    fx = {"retry": 0, "updated": 0, "value": None}

    def public_reference():
        now = time.time()
        if now >= fx["retry"] and fx_lock.acquire(blocking=False):
            try:
                if now >= fx["retry"]:
                    fx["retry"] = now + 3600
                    response = requests.get("https://open.er-api.com/v6/latest/USD",
                                            timeout=(1, 2), allow_redirects=False)
                    response.raise_for_status()
                    data = response.json()
                    updated = int(data["time_last_update_unix"])
                    rate = Decimal(str(data["rates"]["NGN"]))
                    if (data["result"] == "success" and data["base_code"] == "USD"
                            and rate.is_finite() and 0 < rate <= 10000000
                            and -300 <= now - updated < 172800):
                        fx.update(updated=updated, value=float(rate),
                                  retry=max(now + 3600, updated + 86400))
            except (requests.RequestException, TypeError, KeyError, ValueError, InvalidOperation, OverflowError):
                app.logger.warning("Naira reference rate unavailable")
            finally:
                fx_lock.release()
        if fx["value"] and now - fx["updated"] < 172800:
            g.reference_date = datetime.fromtimestamp(fx["updated"], timezone.utc).date().isoformat()
            return fx["value"]

    def naira_account():
        return bool(g.account and g.account.get("country") == "NG")

    def display_rate():
        # Gate both configured estimates and the reference feed before any lookup.
        if not naira_account():
            return None
        if request.endpoint not in {"index", "catalogue", "collection", "product_by_slug",
                                    "product_detail", "nigeria", "plan_finder"}:
            return tools.rate(db, shop)
        if not hasattr(g, "estimate_rate"):
            settings = shop.get_setting(db, "website_naira", {}) or {}
            try:
                rate = Decimal(str(settings.get("rate")))
                valid = rate.is_finite() and Decimal("0.0001") <= rate <= Decimal("10000000")
                g.estimate_rate = float(rate) if settings.get("enabled") and valid else None
            except (InvalidOperation, ValueError, AttributeError):
                g.estimate_rate = None
            if g.estimate_rate is None and app.config.get("PUBLIC_REFERENCE_ENABLED", not app.testing):
                g.estimate_rate = public_reference()
        return g.estimate_rate

    def listed_products(*, cart_ids=None):
        prices = shop.user_product_custom_price_map(db, g.wallet["user_id"]) if g.wallet else {}
        if cart_ids is None:
            rows = current_products()
        else:
            ids = list(cart_ids)
            keys = ids + [ObjectId(pid) for pid in ids if ObjectId.is_valid(pid)]
            rows = available_products({"$or": [{"_id": {"$in": keys}}, {"api_product_id": {"$in": ids}}]})
        settings = listing_settings.listings_by_product(db, rows)
        products = (normalize_product(row, prices, settings.get(row["_id"])) for row in rows
                    if not settings.get(row["_id"], {}).get("hidden"))
        visible = [product for product in products if product["price"] > 0]
        seo.collections(visible)
        return visible

    def product_groups(products):
        counts = {}
        for product in products:
            group = product["group"]
            counts[group] = counts.get(group, 0) + 1
        return dict(sorted(counts.items(), key=lambda item: item[0].casefold()))

    def public_brands(products):
        paths = {p["brand_name"]: p["brand_path"] for p in products
                 if p.get("brand_path") and not p["seo_hidden"]}
        return [{"name": name, "path": paths[name]} for name in sorted(paths, key=str.casefold)]

    @app.get("/")
    def index():
        if any(request.args.get(key) for key in ("q", "group", "stock", "sort")):
            return catalogue()
        products = listed_products()
        available = [item for item in products if item["available"]]
        ordered = available + [item for item in products if not item["available"]]
        homepage = presentation()
        pinned = homepage.get("featured_product_key")
        featured = next((item for item in products if item["key"] == pinned), None)
        if not featured:
            featured = next((item for item in products if item["nord_art"]), ordered[0] if ordered else None)
        return render_page("index.html", products=tools.collapse(ordered)[:6], featured=featured,
                               groups=product_groups(products), count=len(products),
                               homepage=homepage, brands=public_brands(products), support_email=listing_settings.get_support_email(db, shop),
                               maintenance=shop.get_setting(db, "maintenance_mode", False))

    @app.get("/catalogue")
    def catalogue():
        query = request.args.get("q", "").strip()[:100]
        selected = request.args.get("group", "").strip()[:100]
        subgroup = request.args.get("subgroup", "").strip()[:48] if selected else ""
        if selected.casefold() == "chatgpt":
            selected, subgroup = "AI Tools", "ChatGPT"
        in_stock = request.args.get("stock") == "1"
        sold_out = request.args.get("stock") == "sold"
        sort = request.args.get("sort", "")
        if sort not in {"price-asc", "price-desc", "name"}:
            sort = ""
        all_products = listed_products()
        groups = product_groups(all_products)
        products = [item for item in all_products
                    if (not selected or item["group"] == selected)
                    and (not subgroup or item["subgroup"] == subgroup)
                    and query.casefold() in tools.search_text(item)
                    and (not in_stock or item["available"]) and (not sold_out or not (item["available"] or item["manual_minutes"]))]
        if sort.startswith("price"):
            products.sort(key=lambda product: product["price"], reverse=sort == "price-desc")
        elif sort == "name":
            products.sort(key=lambda product: product["name"].casefold())
        else:
            products.sort(key=lambda item: not item["available"])
        return render_page("catalogue.html", products=tools.collapse(products) if not query else products, groups=groups, category_paths={p["group"]: p["category_path"] for p in all_products if not p["seo_hidden"]}, query=query, count=len(all_products),
                               subgroup=subgroup, subgroups=sorted({p["subgroup"] for p in all_products
                                       if p["group"] == selected and p["subgroup"]}, key=str.casefold),
                               selected=selected, in_stock=in_stock, sold_out=sold_out, sort=sort, filtered=bool(query or selected or in_stock or sold_out),
                               maintenance=shop.get_setting(db, "maintenance_mode", False))

    @app.get("/llms.txt")
    def store_directory():
        g.wallet = None
        origin = seo.ORIGIN
        lines = [
            "# Stock Markky", "",
            "> Stockmarkky.com is the Stock Markky online store for digital subscriptions, including AI tools, streaming, design software and VPNs.",
            "", "## Shopping", "",
            f"- [About the store and digital delivery]({origin}/about)",
            f"- [Current plans, prices and availability]({origin}/catalogue)",
            f"- [Buying guides]({origin}/blog)",
            f"- [Order support]({origin}/help#support-contact)",
            f"- [Returns and replacements]({origin}/about#returns)",
            f"- [Subscription prices in Nigeria]({origin}/nigeria)",
            f"- [Public sitemap]({origin}/sitemap.xml)",
        ]
        links = [f"- [{item['name']}]({origin}{item['path']})"
                 for item in public_brands(listed_products())
                 if re.fullmatch(r"[\w .+&'-]{1,80}", item["name"])
                 and re.fullmatch(r"/brand/[a-z0-9-]+", item["path"])]
        if links:
            lines.extend(["", "## Browse by brand", "", *links])
        return app.response_class("\n".join(lines) + "\n", mimetype="text/plain")

    @app.get("/google-products.xml")
    def google_products():
        # Keep Merchant Center's scheduled fetch isolated from customer
        # prices, order data, editorial drafts and private supplier offers.
        g.account = g.wallet = None
        allowed = {slug.strip() for slug in app.config["GOOGLE_PRODUCTS"].split(",") if slug.strip()}
        rss = ET.Element("rss", {"version": "2.0", "xmlns:g": "http://base.google.com/ns/1.0"})
        channel = ET.SubElement(rss, "channel")
        ET.SubElement(channel, "title").text = "Stock Markky"
        ET.SubElement(channel, "link").text = seo.ORIGIN + "/"
        ET.SubElement(channel, "description").text = "Digital products from Stock Markky"
        paused = shop.get_setting(db, "maintenance_mode", False)
        rows = [p for p in listed_products() if p["public_path"].split("/")[-1] in allowed
                and not p["seo_hidden"] and p["min"] == 1 and p["image_url"]] if allowed else []
        mark_safety(rows)
        for p in rows:
            if p.get("safety_notice") or not p.get("brand_name"):
                continue
            description = p.get("seo_description") or p.get("plan_details")
            if not description or session_risk(description):
                continue
            price = _money(p["price"])
            if not re.fullmatch(r"[0-9]+[.][0-9]{2}", price) or price == "0.00":
                continue
            ready = not paused and (p["available"] or p["manual_minutes"])
            item = ET.SubElement(channel, "item")
            for field, value in {
                "id": seo.key(p["id"]), "title": p["name"][:150],
                "description": description[:5000], "brand": p["brand_name"][:70],
                "link": seo.ORIGIN + p["public_path"], "image_link": seo.ORIGIN + p["image_url"],
                "price": price + " USD", "availability": "in_stock" if ready else "out_of_stock",
                "excluded_destination": "Shopping_ads",
            }.items():
                ET.SubElement(item, "g:" + field).text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", value)
        return app.response_class(ET.tostring(rss, encoding="utf-8", xml_declaration=True),
                                  mimetype="application/xml", headers={"X-Robots-Tag": "noindex"})

    @app.get("/sitemap.xml")
    def sitemap():
        # Never base discovery on account pricing or a customer's wallet.
        g.wallet = None
        products = listed_products()
        return app.response_class(seo.sitemap(products, seo.published_guides(db, compact=True, products=products)), mimetype="application/xml")

    @app.get("/blog")
    @app.get("/blog/<article>")
    def guides(article=None):
        products = listed_products() if not article or is_product_guide(article) else ()
        published = seo.published_guides(db, article, compact=not article, products=products)
        if article and article not in published:
            abort(404)
        brands = public_brands(listed_products()) if article == "choosing-a-chatgpt-plan" else []
        return render_page("guides.html", article=article, brands=brands, guides=published if article else {k: dict(title=v["title"], intro=v["intro"]) for k,v in published.items()})

    @app.get("/nigeria")
    @app.get("/nigeria/<slug>")
    def nigeria(slug=None):
        rows = [p for p in listed_products() if not p["seo_hidden"]]
        if slug:
            rows = [p for p in rows if p.get("brand_path") == "/brand/" + slug]
            if not rows:
                abort(404)
        mark_safety(rows)
        rows.sort(key=lambda p: (not (p["available"] or p["manual_minutes"]),
                                 p["price"] * p["min"], p["name"].casefold()))
        guides = ["paying-for-subscriptions-in-nigeria", "activating-subscriptions-in-nigeria"]
        unpublished = {r["_id"] for r in db.website_articles.find(
            {"_id": {"$in": guides}, "published": {"$ne": True}}, {"_id": 1})}
        return render_page("nigeria.html", guides=[k for k in guides if k not in unpublished], products=rows, brand=rows[0]["brand_name"] if slug else "",
                           region_path=request.path, estimate_rate=display_rate(),
                           maintenance=shop.get_setting(db, "maintenance_mode", False))

    def mark_safety(rows):
        copies = {r["_id"]: r for r in db.website_copy.find(
            {"_id": {"$in": [item["db_key"] for item in rows]}}, {"copy": 1, "faq": 1})}
        for item in rows:
            if session_risk(item["description"], item["plan_details"], item["seo_description"], copies.get(item["db_key"])):
                item["safety_notice"] = True

    @app.get("/category/<parent>/<slug>")
    @app.get("/category/<slug>")
    @app.get("/brand/<slug>")
    def collection(slug, parent=None):
        groups = seo.collections(listed_products())
        entry = groups.get(request.path)
        old_path = {"/category/chatgpt": "/category/ai-tools/chatgpt",
                    "/category/capcut": "/category/design-editing/capcut"}.get(request.path)
        if not entry and old_path in groups:
            return redirect(old_path, 301)
        if not entry:
            abort(404)
        # Use the same safety signals as the product page for buying summaries.
        rows = entry["products"]
        mark_safety(rows)
        return render_page("collection.html", collection=entry["name"], kind=entry["kind"],
                           collection_path=entry["path"], products=entry["products"],
                           maintenance=shop.get_setting(db, "maintenance_mode", False))

    @app.get("/products/<slug>")
    def product_by_slug(slug):
        products = listed_products()
        product = next((item for item in products if item["public_path"] == request.path), None)
        if product is None:
            suffix = slug.rsplit("-", 1)[-1]
            old = next((item for item in products if seo.key(item["id"]) == suffix), None)
            if old:
                return redirect(old["public_path"], 301)
            abort(404)
        return product_screen(products, product)

    @app.get("/product/<product_id>")
    def product_detail(product_id):
        products = listed_products()
        product = next((item for item in products if item["id"] == product_id), None)
        if product is None:
            abort(404)
        if next_frontend:
            return redirect(product["public_path"], 301)
        return product_screen(products, product)

    def product_screen(products, product):
        product_id = product["id"]
        # A buyer may have arrived from a cached catalogue in another worker.
        current = next(iter(available_products({"_id": product["db_key"]})), None)
        if not current or shop.public_api_product_id(current) != product_id:
            abort(404)
        listing = db.storefront_listings.find_one({"_id": current["_id"]}, listing_settings.LISTING_FIELDS) or {}
        if listing.get("hidden"):
            abort(404)
        fresh = normalize_product(current, listing=listing)
        for key in ("stock", "min", "max", "available", "manual_minutes"):
            product[key] = fresh[key]
        custom = db.website_copy.find_one({"_id": product["db_key"]}) or {}
        product["source_description"] = product["description"]
        product["description"] = custom.get("copy") or product["description"]
        reviews = list(db.website_reviews.find({"product":product_id, "state":"approved"},
                        {"_id":0, "rating":1, "text":1}).sort("created",-1).limit(20))
        family = tools.families(products).get(product["family"],[])
        customer = g.account or {}
        guide_path = None
        if make_guide(product, custom):
            slug = guide_slug(product["db_key"])
            override = db.website_articles.find_one({"_id": slug}, {"published": 1})
            if not override or override.get("published"):
                guide_path = "/blog/" + slug
        return render_page("product.html", guide_path=guide_path, variants=[{k:x[k] for k in ("name","variant","public_path","available","price","id","term","ngn","seo_hidden","min","manual_minutes")} for x in family],
                           saved=product_id in customer.get("wishlist",[]),
                           waiting=bool(customer and db.website_alerts.find_one({"_id": tools.digest(customer["_id"], "stock", product_id),
                                                             "state": {"$in": ["waiting", "sending"]}}, {"_id": 1})),
                           product=product, related=seo.recommendations(products, product),
                           faq=custom.get("faq", []), reviews=reviews, safety_choices=custom,
                           maintenance=shop.get_setting(db, "maintenance_mode", False))

    def save_review(order, pid, destination):
        check_csrf()
        if (not pid or not order or order.get("status")!="delivered" or order.get("delivery_revoked")
                or order.get("is_replacement")):
            abort(403)
        rating = request.form.get("rating","")
        text = " ".join(request.form.get("review","").split())
        if rating not in ("1","2","3","4","5") or not 5 <= len(text) <= 600:
            flash("Choose 1 to 5 stars and write 5 to 600 characters.")
        else:
            try:
                db.website_reviews.insert_one({"_id":order["order_id"], "product":pid,
                    "name":order["product_name"], "rating":int(rating), "text":text,
                    "state":"pending","created":shop.utcnow()})
                flash("Thanks. Your review is waiting for moderation.")
            except DuplicateKeyError:
                flash("A review was already submitted for this order.")
        return redirect(destination)

    @app.post("/orders/<order_id>/review")
    def review_wallet(order_id):
        if not g.wallet:
            abort(403)
        order = db.orders.find_one({**own_orders(),"order_id":order_id,"guest_order":{"$ne":True}})
        return save_review(order, (order or {}).get("api_product_id"), url_for("order_detail",order_id=order_id))

    @app.post("/guest/orders/<ref_id>/review")
    def review_guest(ref_id):
        row = guest.find_payment(db,ref_id)
        if not guest_owns(row) or row.get("status")!="completed":
            abort(403)
        order = db.orders.find_one({"_id":ref_id,"guest_order":True})
        return save_review(order,row.get("guest_product_id"),url_for("guest_order",ref_id=ref_id))

    def receipt(order, pid):
        if not order or not pid or order.get("status")!="delivered" or order.get("delivery_revoked") or order.get("is_replacement"):
            return {}
        token = hashlib.sha256(("web-sale-"+order["order_id"]).encode()).hexdigest()[:32]
        created = order.get("created_at")
        recent = isinstance(created, datetime) and 0 <= time.time()-created.replace(tzinfo=timezone.utc).timestamp() < 86400
        website = order.get("guest_order") or str(order.get("api_client_order_id","")).startswith("web-")
        email = order.get("guest_email") or (g.account or {}).get("_id")
        case = db.website_cases.find_one({"_id":order["order_id"]},{"_id":0,"state":1,"reply":1})
        alert = db.website_alerts.find_one({"_id": tools.digest(email, "expiry", order["order_id"]),
                                           "state": {"$in": ["waiting", "sending"]}}, {"date": 1})
        original = listing_settings.lookup_product(db,shop,pid)
        meta = db.storefront_listings.find_one({"_id":original["_id"]},{"warranty":1,"hidden":1}) if original else {}
        meta = meta or {}
        care = dict(case=case, reminder=(alert or {}).get("date"), warranty=meta.get("warranty",""),
                    reorder=pid if original and not listing_settings.unpublished_reason(original,meta) else None)
        return {"care":care, "can_review": not db.website_reviews.find_one({"_id":order["order_id"]},{"_id":1}),
                "purchase": {"transaction_id":token,"items":[{"item_id":pid,"quantity":order["quantity"]}]}
                            if website and recent else None}

    def save_cart(lines):
        if lines:
            session["cart"] = lines
        else:
            session.pop("cart", None)

    def complete_cart_line(product_id, quantity, revision):
        if not revision:
            return
        lines = dict(session.get("cart", {}))
        line = lines.get(product_id)
        if not line or line["revision"] != revision:
            return
        remaining = line["quantity"] - quantity
        if remaining > 0:
            lines[product_id] = {"quantity": remaining, "revision": secrets.token_hex(6)}
        else:
            lines.pop(product_id)
        save_cart(lines)

    @app.get("/cart")
    def cart():
        lines = session.get("cart", {})
        products = {product["id"]: product for product in listed_products(cart_ids=lines)} if lines else {}
        cart_items = []
        for product_id, line in lines.items():
            product = products.get(product_id)
            quantity = line["quantity"]
            available = bool(product and product["min"] <= quantity <= product["max"])
            pending = guest.find_payment(db, line.get("pending", ""))
            resume = (pending and guest_owns(pending) and pending["status"] == "web_payment_open"
                      and pending["web_pay_before"] > shop.utcnow().timestamp())
            cart_items.append({"id": product_id, "product": product, "quantity": quantity,
                               "available": available, "resume": pending["ref_id"] if resume else None})
        return render_page("cart.html", cart_items=cart_items,
                               maintenance=shop.get_setting(db, "maintenance_mode", False))

    @app.post("/cart/<product_id>")
    def update_cart(product_id):
        check_csrf()
        if not 1 <= len(product_id) <= 100:
            abort(404)
        lines = dict(session.get("cart", {}))
        action = request.form.get("action")
        if action == "remove":
            lines.pop(product_id, None)
            save_cart(lines)
            return redirect(url_for("cart"))
        if action == "checkout":
            value = request.form.get("quantity", "")
            if not re.fullmatch(r"[1-9][0-9]{0,4}", value):
                abort(400)
            return redirect(url_for("checkout", product_id=product_id, quantity=value))
        if action not in {"add", "update"}:
            abort(400)
        product = next((item for item in listed_products(cart_ids=[product_id]) if item["id"] == product_id), None)
        if not product:
            abort(404)
        value = request.form.get("quantity", "")
        quantity = int(value) if re.fullmatch(r"[0-9]{1,5}", value) else 0
        maximum = product["max"]
        if maximum < product["min"]:
            flash("This product is currently unavailable.")
        elif not product["min"] <= quantity <= maximum:
            flash("That quantity is unavailable. Choose a different quantity.")
        elif product_id not in lines and len(lines) >= CART_LIMIT:
            flash(f"Your cart can hold up to {CART_LIMIT} products.")
        elif lines.get(product_id, {}).get("quantity") != quantity:
            lines[product_id] = {"quantity": quantity, "revision": secrets.token_hex(6)}
            save_cart(lines)
            if product_id == session.get("checkout_product"):
                session.pop("checkout_quantity", None)
        return redirect(url_for("cart"))

    @app.get("/images/<product_id>/<version>.webp")
    def product_image(product_id, version):
        if version != "pass" and not re.fullmatch(r"(?:logo-)?[a-f0-9]{28}", version):
            abort(404)
        product = listing_settings.lookup_product(db, shop, product_id)
        if not product or product.get("enabled") is False or product.get("api_enabled") is False:
            abort(404)
        if version == "pass":
            listing = db.storefront_listings.find_one({"_id":product["_id"]}, listing_settings.LISTING_FIELDS) or {}
            if listing_settings.unpublished_reason(product, listing) or listing.get("seo_hidden"):
                abort(404)
            name = listing.get("website_name") or product["name"]
            group = listing.get("website_category") or product.get("shop_group") or PRODUCT_CATEGORIES[_product_kind(name)]
            brand = listing.get("seo_brand") or brand_for(name, listing.get("card_brand"))
            group, child = hierarchy(name, group, listing.get("website_subgroup"))
            group = " › ".join(filter(None, (group, child)))
            raw = pass_image(name[:150], group[:48], brand, _plan_term(name))
            return listing_settings.image_response({"image_data":raw, "image_version":hashlib.sha256(raw).hexdigest()}, public=True)
        return listing_settings.listing_asset(db, product["_id"], version, public=True)

    @app.get("/about")
    def about():
        return render_page("about.html", **public_support())

    def public_support():
        telegram_url = app.config["SHOP_BOT_URL"]
        for username in shop.get_support_usernames(db):
            name = username.lstrip("@")
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,31}", name):
                telegram_url = f"https://t.me/{name}"
                break
        email = listing_settings.get_support_email(db, shop)
        email_url = f"mailto:{url_quote(email, safe='@')}" if email else ""
        return dict(telegram_url=telegram_url, email_url=email_url, support_email=email)

    @app.get("/help")
    def help_center():
        return render_page("help.html", **public_support())

    auth_endpoint = {"signup": "signup", "signin": "email_signin", "reset": "reset_password", "legacy": "login"}

    @app.get("/password/reset", endpoint="reset_password")
    @app.get("/login/code", endpoint="email_signin")
    @app.get("/signup", endpoint="signup")
    @app.get("/login")
    def login():
        product_id = request.args.get("product", "").strip()
        if product_id and len(product_id) <= 100 and product_id != session.get("checkout_product"):
            session.pop("checkout_quantity", None)
            session["checkout_product"] = product_id
        endpoint = request.endpoint
        if g.account and endpoint != "reset_password":
            return resume_checkout() if g.wallet else redirect(url_for("dashboard"))
        pending = session.get("account_challenge", {})
        challenge_endpoint = auth_endpoint.get(pending.get("mode", "legacy"))
        has_challenge = bool(session.get("challenge")) and challenge_endpoint == endpoint
        return render_page("login.html", signup=endpoint == "signup", reset=endpoint == "reset_password",
                               code_signin=endpoint == "email_signin" or (has_challenge and endpoint == "login"),
                               ready=email_ready(app.config), password_ready=app.config["SHOP_SECRET_CONFIGURED"],
                               has_challenge=has_challenge, checkout_product=session.get("checkout_product"))

    def renew_session():
        preserved = {key: session[key] for key in ("checkout_product", "checkout_quantity", "guest_browser", "verified_guest_orders", "cart") if key in session}
        session.clear()
        session.update(preserved)

    def sign_in(account):
        renew_session()
        session.update(email=account["_id"], auth_version=account.get("auth_version"))
        session.permanent = True
        if session.get("checkout_product") and (account.get("telegram_user_id") or account.get("web_wallet_id")):
            return resume_checkout()
        return redirect(url_for("dashboard"))

    @app.post("/login")
    def password_signin():
        check_csrf()
        if not app.config["SHOP_SECRET_CONFIGURED"]:
            abort(503)
        email = normalize_email(request.form.get("email", ""))
        if (rate_limit(db, f"shop-password-ip:{client_ip()}", 120)
                or rate_limit(db, f"shop-password-address:{email or 'invalid'}", 12)):
            flash("Too many sign-in attempts. Wait a minute or use an email code.")
            return redirect(url_for("login"))
        account = db.storefront_accounts.find_one({"_id": email}) if email else None
        if not password_matches((account or {}).get("password_hash"), request.form.get("password", "")):
            flash("That email and password combination didn’t work. Try again or use an email code.")
            return redirect(url_for("login"))
        return sign_in(account)

    def email_throttled(email):
        requester = session.setdefault("email_requester", secrets.token_urlsafe(18))
        return (rate_limit(db, f"shop-email-ip:{client_ip()}", 60)
                or rate_limit(db, f"shop-email-browser:{requester}", 4)
                or rate_limit(db, f"shop-email-address:{email}", 2))

    @app.post("/login/send")
    def send_code():
        check_csrf()
        if not email_ready(app.config):
            abort(503)
        mode = request.form.get("mode", "legacy")
        if mode not in auth_endpoint:
            abort(400)
        endpoint = auth_endpoint[mode]
        country = request.form.get("country","")
        if mode=="signup" and country not in tools.COUNTRIES:
            flash("Please confirm your country.")
            return redirect(url_for(endpoint))
        email = normalize_email(request.form.get("email", ""))
        name = " ".join(request.form.get("name", "").split())
        if email is None or (mode == "signup" and (not 1 <= len(name) <= 80 or not name.isprintable())):
            flash("Enter your name and a valid email address." if mode == "signup" else "Enter a valid email address.")
            return redirect(url_for(endpoint))
        try:
            password = new_password(request.form.get("password", ""), request.form.get("confirm_password", "")) if mode == "signup" else None
        except ValueError as error:
            flash(str(error))
            return redirect(url_for(endpoint))
        if email_throttled(email):
            flash("Please wait a minute before requesting another code.")
            return redirect(url_for(endpoint))
        try:
            session["challenge"] = begin_email(
                db, app.config, email=email, previous=session.pop("challenge", None), now=shop.utcnow(),
                password_hash=hash_password(password) if password else None, resetting_password=mode == "reset",
            )
        except (OSError, ValueError, smtplib.SMTPException) as error:
            app.logger.warning("Could not send storefront account email (%s)", type(error).__name__)
            flash("The email could not be sent. Try again in a moment.")
            return redirect(url_for(endpoint))
        session["account_challenge"] = {"mode": mode, "name": name, "country":country}
        flash("Check your inbox for your six-digit code.")
        return redirect(url_for(endpoint))

    @app.post("/login/verify")
    def confirm_code():
        check_csrf()
        challenge = session.get("challenge")
        pending = session.get("account_challenge", {})
        mode = pending.get("mode", "legacy")
        endpoint = auth_endpoint[mode]
        now = shop.utcnow()
        record = verify_email_record(db, app.config, challenge=challenge, code=request.form.get("code", "").strip(),
                                     now=now) if challenge and email_ready(app.config) else None
        if not record:
            flash("That code couldn’t be verified. Check it or request a new one.")
            return redirect(url_for(endpoint))
        session.pop("challenge", None)
        session.pop("account_challenge", None)
        email = record["email"]
        account = db.storefront_accounts.find_one({"_id": email}, {"password_hash": 0})
        if not account and mode in {"signin", "reset"}:
            flash("There’s no account for this email yet. You can create one here.")
            return redirect(url_for("signup"))
        if account and mode == "signup":
            flash("You already have an account with this email. Sign in or reset your password.")
            return redirect(url_for("login"))
        if mode == "reset":
            old_grant = session.pop("password_grant", None)
            if old_grant:
                db.storefront_email_challenges.delete_one({"_id": old_grant, "kind": "password_reset"})
            grant = secrets.token_urlsafe(24)
            db.storefront_email_challenges.insert_one({
                "_id": grant, "kind": "password_reset", "email": email,
                "auth_version": account.get("auth_version"), "expires_at": now + timedelta(minutes=10),
            })
            session["password_grant"] = grant
            return redirect(url_for("set_password"))
        if not account:
            profile = {"created_at": now}
            if mode == "signup":
                profile["name"] = pending["name"]
                if pending.get("country") in tools.COUNTRIES:
                    profile["country"] = pending["country"]
                if record.get("password_hash"):
                    profile["password_hash"] = record["password_hash"]
                    profile["auth_version"] = secrets.token_urlsafe(18)
            created = None
            try:
                created = db.storefront_accounts.update_one({"_id": email}, {"$setOnInsert": profile}, upsert=True)
            except DuplicateKeyError:
                # Another verified request created this email first.
                if not db.storefront_accounts.find_one({"_id": email}, {"_id": 1}):
                    raise
            if mode == "signup" and (created is None or created.upserted_id is None):
                flash("You already have an account with this email. Sign in or reset your password.")
                return redirect(url_for("login"))
            account = db.storefront_accounts.find_one({"_id": email}, {"password_hash": 0})
        return sign_in(account)

    @app.route("/password/set", methods=["GET", "POST"])
    def set_password():
        if request.method == "POST":
            check_csrf()
        query = {"_id": session.get("password_grant"), "kind": "password_reset", "expires_at": {"$gt": shop.utcnow()}}
        if not session.get("password_grant") or not db.storefront_email_challenges.find_one(query, {"_id": 1}):
            flash("Request a fresh email code to set your password.")
            return redirect(url_for("reset_password"))
        if request.method == "GET":
            return render_page("set_password.html")
        try:
            password = new_password(request.form.get("password", ""), request.form.get("confirm_password", ""))
        except ValueError as error:
            flash(str(error))
            return redirect(url_for("set_password"))
        query["expires_at"]["$gt"] = shop.utcnow()
        grant = db.storefront_email_challenges.find_one_and_delete(query)
        if not grant:
            flash("Your email verification expired. Request another code.")
            return redirect(url_for("reset_password"))
        updated = db.storefront_accounts.update_one(
            {"_id": grant["email"], "auth_version": grant["auth_version"]},
            {"$set": {"password_hash": hash_password(password), "auth_version": secrets.token_urlsafe(18)}},
        )
        renew_session()
        if not updated.matched_count:
            flash("Request a fresh email code to set your password.")
            return redirect(url_for("reset_password"))
        flash("Password saved. Sign in with your email and new password.")
        return redirect(url_for("login"))

    @app.post("/logout")
    def logout():
        check_csrf()
        session.clear()
        return redirect(url_for("index"))

    def recent_deposits(limit):
        return list(db.pending_payments.find(
            {"user_id": g.wallet["user_id"], "web_deposit": True},
            {"ref_id": 1, "web_method.label": 1, "web_method.kind": 1, "created_at": 1, "load_amount": 1,
             "status": 1, "web_pay_before": 1},
        ).sort("created_at", -1).limit(limit))

    def own_orders():
        # Manual settlement can run in a separate admin service. Join via the
        # authenticated invoice, never via guest_email or the shared guest UID.
        owners = []
        if g.wallet:
            owners.append({"user_id": g.wallet["user_id"], "guest_order": {"$ne": True}})
        key = g.account.get("direct_order_key")
        if key:
            refs = [row["_id"] for row in db.pending_payments.find(
                {"guest_account_key": key, "pay_type": guest.PAY_TYPE, "status": "completed"}, {"_id": 1})]
            owners.append({"guest_order": True, "_id": {"$in": refs}})
        return {"$and": [{"$or": owners or [{"_id": {"$in": []}}]}], "is_replacement": {"$ne": True}}

    def recent_orders(limit):
        return list(db.orders.find(own_orders(), ORDER_FIELDS).sort([("created_at", -1), ("_id", -1)]).limit(limit))

    def wallet_activity():
        uid = g.wallet["user_id"]
        events = {row["_id"]: row for row in db.wallet_ledger.find(
            {"user_id": uid, "currency": "usdt"},
            {"created_at": 1, "delta": 1, "after": 1, "source": 1},
        ).sort([("created_at", -1), ("_id", -1)]).limit(30)}
        for identifier, event in (g.wallet.get("wallet_outbox") or {}).items():
            if event.get("currency") == "usdt" and event.get("user_id") == uid:
                events.setdefault(identifier, event)

        def event_time(event):
            stamp = event.get("created_at")
            return stamp.replace(tzinfo=stamp.tzinfo or timezone.utc).timestamp() if isinstance(stamp, datetime) else 0

        latest = sorted(events.values(), key=event_time, reverse=True)[:30]
        activity = []
        for row in latest:
            delta = row.get("delta")
            if not isinstance(delta, (int, float)) or not Decimal(str(delta)).is_finite():
                continue
            label = WALLET_ACTIVITY_LABELS.get(row.get("source"), "Wallet credit" if delta >= 0 else "Wallet debit")
            activity.append({"label": label, "created_at": row.get("created_at"),
                             "amount": abs(delta), "credit": delta >= 0, "balance": row.get("after")})
        return activity

    @app.get("/dashboard")
    def dashboard():
        if not g.account:
            return redirect(url_for("login"))
        orders = recent_orders(5)
        deposits = recent_deposits(4) if g.wallet else []
        return render_page("dashboard.html", recent_orders=orders, recent_deposits=deposits,
                               now_ts=shop.utcnow().timestamp(), ready=telegram_ready(app.config),
                               checkout_product=session.get("checkout_product"))

    @app.get("/images/me/avatar/<version>.webp")
    def my_avatar(version):
        if not g.account or version != g.account.get("avatar_version"):
            abort(404)
        row = db.storefront_accounts.find_one({"_id": g.account["_id"], "avatar_version": version},
                                              {"avatar_data": 1})
        if not row or not row.get("avatar_data"):
            abort(404)
        return send_file(BytesIO(row["avatar_data"]), mimetype="image/webp", conditional=False)

    @app.route("/profile", methods=["GET", "POST"])
    def profile():
        if not g.account:
            return redirect(url_for("login"))
        if request.method == "POST":
            from werkzeug.exceptions import RequestEntityTooLarge
            try:
                check_csrf()
            except RequestEntityTooLarge:
                flash("Choose a profile photo up to 5 MB.")
                return redirect(url_for("profile"))
            if rate_limit(db, "profile:" + g.account["_id"], 10):
                flash("Please wait a minute before editing your profile again.")
                return redirect(url_for("profile"))
            name = " ".join(request.form.get("name", "").split())
            if not 1 <= len(name) <= 80 or not name.isprintable():
                flash("Enter a display name between 1 and 80 characters.")
                return redirect(url_for("profile"))
            changes = {"$set": {"name": name}}
            remove = {}
            if "username" in request.form:
                handle = request.form["username"].strip().removeprefix("@").lower()
                if not handle:
                    remove["shop_handle"] = ""
                elif (not re.fullmatch(r"[a-z][a-z0-9_]{2,23}", handle)
                      or handle.replace("_", "") in {"admin", "support", "help", "staff", "stockmarkky", "stockmarkkyy", "owner", "moderator"}):
                    flash("Choose another username. Start with a letter and use 3–24 letters, numbers or underscores.")
                    return redirect(url_for("profile"))
                else:
                    changes["$set"]["shop_handle"] = handle
            photo = request.files.get("photo")
            if request.form.get("remove_photo") == "1":
                remove.update(avatar_data="", avatar_version="")
            elif photo and photo.filename:
                try:
                    image = listing_settings.prepare_image(photo, edge=256)
                except listing_settings.ListingError as error:
                    flash(str(error))
                    return redirect(url_for("profile"))
                changes["$set"].update(avatar_data=image["image_data"], avatar_version=secrets.token_hex(12))
            if remove:
                changes["$unset"] = remove
            try:
                updated = db.storefront_accounts.update_one(
                    {"_id": g.account["_id"], "auth_version": g.account.get("auth_version")}, changes)
            except DuplicateKeyError:
                flash("That username is taken. Try another one.")
                return redirect(url_for("profile"))
            if not updated.matched_count:
                return redirect(url_for("login"))
            flash("Profile saved.")
            return redirect(url_for("profile"))
        return render_page("profile.html")

    @app.get("/wallet")
    def wallet():
        if not g.account:
            return redirect(url_for("login"))
        return render_page("wallet.html", ready=telegram_ready(app.config),
                               activity=recent_deposits(8) if g.wallet else [],
                               transactions=wallet_activity() if g.wallet else [],
                               now_ts=shop.utcnow().timestamp(),
                               checkout_product=session.get("checkout_product"))

    def available_deposits():
        settings = shop.get_payment_settings(db)
        manual = shop.get_setting(db, deposits.METHODS_KEY, [])
        methods = deposits.deposit_methods(settings, manual, crypto_ready=app.config["SHOP_CRYPTO_DEPOSITS"])
        if not naira_account():
            methods = {k: m for k, m in methods.items() if m.get("unit") != "NGN"}
        kora = korapay.method(app.config, g.account, tools.rate(db, shop))
        if kora:
            methods[kora["id"]] = kora
        return methods, deposits.deposit_minimum(settings)

    def korapay_details(row, *, owned, seconds):
        if (row.get("method") != korapay.METHOD or not owned
                or row["status"] != "web_payment_open" or seconds <= 0):
            return {}
        ready = bool(korapay.method(app.config, g.account, row["web_method"].get("rate")))
        return {"korapay_ready": ready,
                "korapay_checkout_url": korapay.valid_checkout_url(row.get("korapay_checkout_url")) if ready else None}

    def check_korapay(row, *, owner):
        now = shop.utcnow()
        if request.form.get("korapay_action") == "start":
            if not owner:
                abort(403)
            korapay.start_checkout(db, app.config, row, g.account, now)
        elif not korapay.verify_payment(db, shop, app.config, row, now):
            flash("KoraPay has not confirmed this payment yet. Check again after paying.")

    @app.post(korapay.WEBHOOK_PATH)
    def korapay_webhook():
        payload = request.get_json(silent=True)
        try:
            authenticated = korapay.authentic_event(app.config, payload, request.headers.get("x-korapay-signature", ""))
        except (ValueError, TypeError, UnicodeError):
            authenticated = False
        if not authenticated:
            abort(401)
        if payload.get("event") == "charge.success" and payload["data"].get("status") == "success":
            try:
                with work_guard(db, wait=False):
                    korapay.wake_payment(db, payload["data"].get("reference"), shop.utcnow())
            except RuntimeError:
                return "", 503
        return "", 204

    @app.get(korapay.RETURN_PATH)
    def korapay_return():
        ref_id = korapay.invoice_id(request.args.get("reference", ""))
        if not ref_id:
            abort(404)
        row = db.pending_payments.find_one(korapay.invoice_filter(ref_id))
        if not g.account:
            return redirect(url_for("login"))
        if row and row.get("pay_type") == guest.PAY_TYPE and account_owns(row):
            return redirect(direct_destination(row))
        if row and row.get("pay_type") == "wallet" and g.wallet and row.get("user_id") == g.wallet["user_id"]:
            return redirect(url_for("deposit_detail", ref_id=ref_id))
        abort(404)

    @app.get("/deposit")
    def deposit():
        if not g.wallet:
            return wallet_redirect()
        methods, minimum = available_deposits()
        return render_page("deposit.html", methods=methods.values(), minimum=minimum, form_id=secrets.token_hex(16))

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
        seconds_left = max(0, row["web_pay_before"] - shop.utcnow().timestamp())
        return render_page("deposit_detail.html", row=row, checkout_product=session.get("checkout_product"),
                               seconds_left=seconds_left, expired=row["web_method"]["kind"] in {"crypto", korapay.METHOD} and seconds_left == 0,
                               **korapay_details(row, owned=True, seconds=seconds_left))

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
                elif row.get("method") == korapay.METHOD and row["status"] in korapay.UNPAID:
                    check_korapay(row, owner=True)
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

    @app.post("/wallet/email")
    def open_email_wallet():
        check_csrf()
        if not g.account:
            return redirect(url_for("login"))
        if g.account.get("telegram_user_id") or g.account.get("web_wallet_id"):
            return redirect(url_for("wallet"))

        try:
            with work_guard(db, wait=False):
                return activate_email_wallet()
        except RuntimeError:
            flash("Wallet setup is temporarily busy. Please try again.")
            return redirect(url_for("wallet"))

    def activate_email_wallet():
        # Reserve the choice before writing a user. Concurrent Telegram callbacks
        # use the same account document. An interrupted activation can resume.
        key = g.account.get("web_wallet_pending") or ObjectId()
        selector = {"_id": g.account["_id"], "auth_version": g.account.get("auth_version"),
                    "telegram_user_id": {"$exists": False}, "web_wallet_id": {"$exists": False}}
        if not g.account.get("web_wallet_pending"):
            claimed = db.storefront_accounts.update_one(
                {**selector, "web_wallet_pending": {"$exists": False}},
                {"$set": {"web_wallet_pending": key}})
            if not claimed.modified_count:
                return redirect(url_for("wallet"))
        session.pop("telegram_link", None)
        # Keep internal numeric IDs above Telegram's 52-bit range and within
        # JS safe integers. Both _id and user_id are unique in the shared store.
        for _ in range(3):
            user = db.users.find_one({"_id": key, "web_only": True})
            if user:
                break
            user = {"_id": key, "user_id": (1 << 52) + secrets.randbits(52),
                    "web_only": True, "username": "", "created_at": shop.utcnow(),
                    "wallet_usdt": 0.0, "wallet_inr": 0.0, "blocked": False}
            try:
                db.users.insert_one(user)
                break
            except DuplicateKeyError:
                continue
        else:
            abort(503)
        activated = db.storefront_accounts.update_one(
            {**selector, "web_wallet_pending": key},
            {"$set": {"web_wallet_id": key, "web_user_id": user["user_id"]},
             "$unset": {"web_wallet_pending": ""}})
        if activated.modified_count:
            flash("Your wallet is ready. You can add funds now.")
            return redirect(url_for("deposit"))
        return redirect(url_for("wallet"))

    @app.post("/wallet/link")
    def link_telegram():
        check_csrf()
        if not g.account:
            return redirect(url_for("login"))
        if not telegram_ready(app.config):
            abort(503)
        if g.account.get("telegram_user_id") or g.account.get("web_wallet_id") or g.account.get("web_wallet_pending"):
            return redirect(url_for("wallet"))
        url, pending = telegram_link_request(app.config, now=shop.utcnow(), email=g.account["_id"])
        session["telegram_link"] = pending
        return redirect(url)

    @app.get(telegram_callback_path)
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
        if not db.users.find_one({"user_id": uid, "web_only": {"$ne": True}, "blocked": {"$ne": True}}):
            flash("Open the Telegram bot and start it first, then link your wallet here.")
            return redirect(url_for("wallet"))
        try:
            linked = db.storefront_accounts.update_one(
                {"_id": g.account["_id"], "telegram_user_id": {"$exists": False},
                 "web_wallet_pending": {"$exists": False}, "web_wallet_id": {"$exists": False}},
                {"$set": {"telegram_user_id": uid, "linked_at": shop.utcnow()}},
            )
        except DuplicateKeyError:
            flash("This Telegram wallet is already linked to a website email.")
            return redirect(url_for("wallet"))
        if linked.modified_count:
            flash("Your Telegram wallet is linked.")
        return resume_checkout()

    def guest_ready():
        return email_ready(app.config) and bool(app.config["SHOP_URL"])

    def guest_browser_digest():
        return hashlib.sha256(session["guest_browser"].encode()).hexdigest() if session.get("guest_browser") else None

    def direct_key(email):
        if not g.account or email != g.account["_id"]:
            return {}
        if not g.account.get("direct_order_key"):
            account = {"_id": email, "auth_version": g.account.get("auth_version")}
            db.storefront_accounts.update_one({**account, "direct_order_key": {"$exists": False}},
                                              {"$set": {"direct_order_key": secrets.token_hex(24)}})
            current = db.storefront_accounts.find_one(account, {"direct_order_key": 1})
            if not current or not current.get("direct_order_key"):
                abort(403)
            g.account["direct_order_key"] = current["direct_order_key"]
        return {"guest_account_key": g.account["direct_order_key"]}

    def account_owns(row):
        return bool(row and row.get("guest_account_key")
                    and row["guest_account_key"] == (g.account or {}).get("direct_order_key"))

    def guest_owns(row):
        if not row:
            return False
        return (account_owns(row) or row["ref_id"] in session.get("verified_guest_orders", [])
                or row["guest_browser"] == guest_browser_digest())

    def sync_guest_cart(row):
        pid, revision = row["guest_product_id"], row.get("guest_cart_revision")
        if (not revision or row["status"] in {"cancelled", "web_payment_expired", "rejected"}
                or row["guest_browser"] != guest_browser_digest()):
            return
        if row.get("guest_receipt_sent_at"):
            complete_cart_line(pid, row["guest_quantity"], revision)
        else:
            lines = dict(session.get("cart", {}))
            if lines.get(pid, {}).get("revision") == revision:
                lines[pid] = {**lines[pid], "pending": row["ref_id"]}
                save_cart(lines)

    def send_guest_receipt(row):
        if row.get("guest_receipt_sent_at"):
            return
        sync_guest_cart(row)
        if row["status"] != "web_payment_open" or row["web_pay_before"] <= shop.utcnow().timestamp():
            flash("This payment window ended. Start a new checkout.")
            return
        email, ref = row["guest_email"], row["ref_id"]
        if not guest_ready() or email_throttled(email):
            flash("Please wait a minute before requesting the order email again.")
            return
        now = shop.utcnow()
        claim = db.pending_payments.update_one(
            {"_id": ref, "status": "web_payment_open", "guest_receipt_sent_at": {"$exists": False},
             "$or": [{"mail_until": {"$exists": False}}, {"mail_until": {"$lte": now}}]},
            {"$set": {"mail_until": now + timedelta(minutes=2)}})
        if not claim.modified_count:
            return
        url = f'{app.config["SHOP_URL"]}/guest/orders/{ref}'
        try:
            provider_id = send_email(app.config, email, f'{app.config["SHOP_NAME"]} order {ref}',
                       f"Your order reference is {ref}. Open this page to view payment and delivery:\n{url}\n"
                       "On a new device, use a one-time code sent to the email address you entered at checkout.",
                       kind="guest_receipt", idempotency_key="guest-receipt/" + ref)
        except (OSError, ValueError, smtplib.SMTPException) as error:
            db.pending_payments.update_one({"_id": ref}, {"$unset": {"mail_until": ""}})
            app.logger.warning("Could not send guest order email (%s)", type(error).__name__)
            flash("The order email could not be sent. Check the email address and try again.")
            return
        row["guest_receipt_sent_at"] = shop.utcnow()
        sent = db.pending_payments.update_one(
            {"_id": ref, "status": "web_payment_open"},
            {"$set": {"guest_receipt_sent_at": row["guest_receipt_sent_at"],
                      "guest_receipt_provider_id": provider_id}, "$unset": {"mail_until": ""}})
        if sent.matched_count:
            sync_guest_cart(row)

    def direct_destination(row):
        if account_owns(row):
            return url_for("order_detail", order_id=row["ref_id"])
        return url_for("guest_order", ref_id=row["ref_id"])

    @app.post("/checkout/<product_id>/direct")
    @app.post("/checkout/<product_id>/guest")
    def open_guest_checkout(product_id):
        check_csrf()
        if not guest_ready():
            abort(503)
        back = url_for("checkout", product_id=product_id)
        try:
            fields = guest_quote.loads(request.form.get("guest_ticket", ""), max_age=900)
        except BadData:
            flash("This checkout expired. Review the current price and try again.")
            return redirect(back)
        digest = guest_browser_digest()
        if not digest or fields["browser"] != digest or fields["product"] != product_id:
            abort(403)
        # Do not silently switch buyer or fall back to an anonymous order on logout.
        if fields.get("account") != (g.account or {}).get("_id"):
            flash("Your sign-in changed. Review checkout again.")
            return redirect(back)
        ref = fields["ref"]
        existing = guest.find_payment(db, ref)
        if existing:
            if not guest_owns(existing):
                abort(403)
            sync_guest_cart(existing)
            return redirect(direct_destination(existing))
        email = g.account["_id"] if g.account else normalize_email(request.form.get("guest_email", ""))
        quantity_raw = request.form.get("quantity", "")
        if not email or not re.fullmatch(r"[0-9]{1,5}", quantity_raw):
            flash("Enter a valid email address and quantity.")
            return redirect(back)
        quantity = int(quantity_raw)
        remember_quantity(product_id, quantity_raw)
        methods, _ = available_deposits()
        method = methods.get(request.form.get("method", ""))
        if not method:
            flash("Choose an available payment method.")
            return redirect(back)
        if (rate_limit(db, f"guest-checkout-browser:{digest}", 6)
                or rate_limit(db, f"guest-checkout-ip:{client_ip()}", 60)):
            flash("Please wait a minute before opening another order.")
            return redirect(back)
        if shop.get_setting(db, "maintenance_mode", False):
            flash("Checkout is temporarily paused.")
            return redirect(back)
        listing = listing_settings.lookup_product(db, shop, product_id)
        if not listing or db.storefront_listings.find_one({"_id": listing["_id"], "hidden": True}, {"_id": 1}):
            abort(404)
        product = db.products.find_one({"_id": listing["_id"], "enabled": {"$ne": False}, "api_enabled": {"$ne": False}},
                                       {"name": 1, "price_usdt": 1, "min_order_quantity": 1, "max_order_quantity": 1})
        if not product:
            abort(404)
        try:
            price = Decimal(str(product["price_usdt"]))
            amount = price * quantity
            if not price.is_finite() or not 0 < amount <= Decimal("99999999") or price != Decimal(fields["price"]):
                raise InvalidOperation
        except (InvalidOperation, KeyError, TypeError, ValueError):
            flash("The price changed. Review the current price before continuing.")
            return redirect(back)
        minimum = shop.parse_positive_int(product.get("min_order_quantity"), 1, minimum=1)
        maximum = shop.parse_positive_int(product.get("max_order_quantity"), 100, minimum=1)
        maximum, shortage = website_order_policy(product, quantity, maximum)
        if not minimum <= quantity <= maximum:
            flash("That quantity is unavailable. Choose a different quantity.")
            return redirect(back)
        name = product["name"]
        owner = direct_key(email)
        timeout = max(1, shop.get_runtime_int(db, "payment_timeout_minutes", 30))
        manual = listing_settings.delivery_minutes(fields)
        if manual:
            if not accepts_manual(product, manual):
                flash("Availability or delivery time changed. Please review your order.")
                return redirect(back)
        elif not shortage:
            pending = shop.get_pending_stock_quantity(db, name)
            capacity = 0
            if shop.get_stock_count(db, name) - pending < quantity:
                capacity = shop.get_external_supplier_available_stock(db, name)
            hold = reserve_stock(db, ref, name, quantity, 0, minutes=timeout, protected=True,
                                 partial=bool(capacity), pending_quantity=pending,
                                 website_capacity=capacity, direct_product=product)
            if not hold.get("ok"):
                existing = guest.find_payment(db, ref)
                if guest_owns(existing):
                    return redirect(direct_destination(existing))
                flash("Stock or price changed. Review availability before paying.")
                return redirect(back)
        # A concurrent replay can finish and discard its hold between our
        # initial lookup and reservation. Never leave a second hold behind.
        existing = guest.find_payment(db, ref)
        if existing:
            release_stock(db, ref, name)
            if not guest_owns(existing):
                abort(403)
            return redirect(direct_destination(existing))
        try:
            row = deposits.create_payment_quote(
                db, {"_id": ref, "ref_id": ref, "pay_type": guest.PAY_TYPE, "user_id": 0,
                     **owner, "guest_stock_held": not (manual or shortage), "bulk_shortage": shortage, "manual_minutes": manual, "guest_cart_revision": fields.get("cart_revision"),
                     "guest_browser": digest, "guest_email": email, "guest_product_id": product_id,
                     "guest_product_key": product["_id"], "guest_product_name": name, "guest_quantity": quantity},
                method, amount, shop.utcnow(), timeout,
                owner={"guest_browser": digest, "pay_type": guest.PAY_TYPE},
            )
        except deposits.DepositError as error:
            release_stock(db, ref, name)
            flash(str(error))
            return redirect(back)
        send_guest_receipt(row)
        return redirect(direct_destination(row))

    @app.route("/guest/orders", methods=["GET", "POST"])
    def guest_lookup():
        if request.method == "POST":
            check_csrf()
            ref_id = request.form.get("ref_id", "").strip().upper()
            if guest.REF.fullmatch(ref_id):
                return redirect(url_for("guest_order", ref_id=ref_id))
            flash("Enter the order reference from your email.")
        return render_page("guest_access.html", ref_id=None, has_challenge=False)

    @app.get("/guest/orders/<ref_id>")
    def guest_order(ref_id):
        if not guest.REF.fullmatch(ref_id):
            abort(404)
        row = guest.find_payment(db, ref_id)
        if not guest_owns(row):
            challenge = session.get("guest_challenge", {})
            return render_page("guest_access.html", ref_id=ref_id, has_challenge=challenge.get("ref") == ref_id)
        if request.endpoint == "guest_order" and account_owns(row):
            return redirect(direct_destination(row))
        sync_guest_cart(row)
        order = db.orders.find_one({"_id": ref_id, "guest_order": True}) if row["status"] == "completed" else None
        items = (order.get("items") or []) if order and order.get("status") == "delivered" and not order.get("delivery_revoked") else []
        seconds_left = max(0, row["web_pay_before"] - shop.utcnow().timestamp())
        owned = account_owns(row)
        return render_page("guest_order.html", account_order=owned, row=row, order=order, items=items,
                           seconds_left=seconds_left, **korapay_details(row, owned=owned, seconds=seconds_left),
                           **receipt(order, row.get("guest_product_id")))

    @app.post("/guest/orders/<ref_id>/access")
    def guest_access(ref_id):
        check_csrf()
        if not guest.REF.fullmatch(ref_id):
            abort(404)
        target = url_for("guest_order", ref_id=ref_id)
        if not email_ready(app.config):
            abort(503)
        row = guest.find_payment(db, ref_id)
        if guest_owns(row):
            return redirect(target)
        if "code" in request.form:
            challenge = session.get("guest_challenge", {})
            verified = verify_email(db, app.config, challenge=challenge["id"], code=request.form.get("code", "").strip(),
                                    now=shop.utcnow()) if row and challenge.get("ref") == ref_id and challenge.get("id") else None
            if verified and verified == row["guest_email"]:
                session.pop("guest_challenge", None)
                session["verified_guest_orders"] = (session.get("verified_guest_orders", []) + [ref_id])[-12:]
                return redirect(target)
            flash("That code couldn’t be verified. Check it or request a new one.")
            return redirect(target)

        email = normalize_email(request.form.get("email", ""))
        if not email:
            flash("Enter the email address used at checkout.")
            return redirect(target)
        if email_throttled(email):
            flash("Please wait a minute before requesting another code.")
            return redirect(target)
        previous = session.pop("guest_challenge", {}).get("id")
        challenge_id = None
        if row and email == row["guest_email"]:
            try:
                challenge_id = begin_email(db, app.config, email=email, previous=previous, now=shop.utcnow(), order_ref=ref_id)
            except (OSError, ValueError, smtplib.SMTPException) as error:
                app.logger.warning("Could not send guest order access code (%s)", type(error).__name__)
        session["guest_challenge"] = {"ref": ref_id, "id": challenge_id}
        flash("If the details match, you’ll receive an email with an access code.")
        return redirect(target)

    @app.get("/guest/orders/<ref_id>/qr")
    def guest_qr(ref_id):
        row = guest.find_payment(db, ref_id)
        if (not guest_owns(row) or not row.get("guest_receipt_sent_at") or row["web_method"]["kind"] != "crypto"
                or row["status"] != "web_payment_open" or row["web_pay_before"] <= shop.utcnow().timestamp()):
            abort(404)
        buffer = BytesIO()
        qrcode.make(row["web_method"]["destination"]).save(buffer, format="PNG")
        buffer.seek(0)
        return send_file(buffer, mimetype="image/png")

    @app.get("/guest/orders/<ref_id>/status")
    def guest_status(ref_id):
        row = guest.find_payment(db, ref_id)
        if not guest_owns(row):
            abort(404)
        return jsonify(status=row["status"])

    @app.post("/orders/<ref_id>")
    def check_direct_order(ref_id):
        if not account_owns(guest.find_payment(db, ref_id)):
            abort(404)
        return check_guest_order(ref_id)

    @app.post("/guest/orders/<ref_id>")
    def check_guest_order(ref_id):
        check_csrf()
        row = guest.find_payment(db, ref_id)
        if not guest_owns(row):
            abort(404)
        back = direct_destination(row)
        if rate_limit(db, f"guest-payment-check:{ref_id}", 8):
            flash("Please wait a minute before checking this payment again.")
            return redirect(back)
        if not row.get("guest_receipt_sent_at"):
            if request.form.get("cancel") == "1":
                cancelled = db.pending_payments.update_one(
                    {"_id": ref_id, "status": "web_payment_open", "guest_receipt_sent_at": {"$exists": False},
                     "$or": [{"mail_until": {"$exists": False}}, {"mail_until": {"$lte": shop.utcnow()}}]},
                    {"$set": {"status": "cancelled"}, "$unset": {"web_open_amount": ""}})
                if cancelled.modified_count:
                    release_stock(db, ref_id, row["guest_product_name"])
                    return redirect(url_for("checkout", product_id=row["guest_product_id"], quantity=row["guest_quantity"]))
                return redirect(back)
            send_guest_receipt(row)
            return redirect(back)

        def settle(db, row, now):
            return guest.settle_payment(db, row, now, shop=shop)

        try:
            with work_guard(db, wait=False):
                now = shop.utcnow()
                if row["status"] in {"web_payment_verified", "completed"}:
                    settle(db, row, now)
                elif row.get("method") == korapay.METHOD and row["status"] in korapay.UNPAID:
                    check_korapay(row, owner=account_owns(row))
                elif row["status"] in {"web_payment_open", "web_payment_expired"}:
                    reference = request.form.get("reference", "").strip()
                    if row["web_method"]["kind"] == "crypto":
                        if not app.config["SHOP_CRYPTO_DEPOSITS"]:
                            flash("Crypto verification is temporarily unavailable. Keep your transfer reference and try again later.")
                        else:
                            deposits.verify_crypto(db, row, reference, find_used_hash=shop._find_used_usdt_tx_hash,
                                                   now=now, settle=settle)
                    else:
                        deposits.submit_manual(db, row, reference, now)
        except deposits.DepositError as error:
            flash(str(error))
        except RuntimeError:
            flash("The shop is busy. Check this same order again in a moment.")
        return redirect(back)

    @app.get("/checkout/<product_id>")
    def checkout(product_id):
        if g.wallet and g.wallet.get("api_enabled") is False:
            abort(403)
        # Catalogue snapshots can outlive a sale in another process.
        target = listing_settings.lookup_product(db, shop, product_id)
        if not target or target.get("api_enabled") is False:
            abort(404)
        found = next(iter(available_products({"_id": target["_id"]})), None)
        if not found or found.get("api_enabled") is False or shop.public_api_product_id(found) != product_id:
            abort(404)
        listing = db.storefront_listings.find_one({"_id": found["_id"]}, listing_settings.LISTING_FIELDS) or {}
        if listing.get("hidden"):
            abort(404)
        product = normalize_product(found, shop.user_product_custom_price_map(db, g.wallet["user_id"]) if g.wallet else {}, listing)
        if found.get("external_supplier_available"):
            product["supplier"] = True
        if product["price"] <= 0:
            abort(404)
        ticket = None
        cart_line = session.get("cart", {}).get(product_id, {})
        maximum = product["max"]
        previous = session.get("checkout_quantity") if session.get("checkout_product") == product_id else None
        selected = request.args.get("quantity", "")
        requested = int(selected) if re.fullmatch(r"[1-9][0-9]{0,4}", selected) else previous
        requested = requested or cart_line.get("quantity", product["min"])
        initial_quantity = max(product["min"], min(requested, maximum))
        if requested != initial_quantity and product["available"]:
            flash("The quantity was adjusted to the current limits. Review the total before paying.")
        cart_revision = cart_line.get("revision")
        session.update(checkout_product=product_id, checkout_quantity=initial_quantity)
        if g.wallet:
            ticket = quote.dumps({"manual_minutes": product["manual_minutes"], "user": g.wallet["user_id"], "product": product_id,
                                  "price": str(product["price"]), "id": "web-" + secrets.token_hex(16),
                                  "cart_revision": cart_revision})
        maintenance = shop.get_setting(db, "maintenance_mode", False)
        guest_ticket, methods = None, {}
        if guest_ready() and not maintenance and (product["available"] or product["manual_minutes"]):
            methods, _ = available_deposits()
            if methods:
                session.setdefault("guest_browser", secrets.token_urlsafe(24))
                guest_ticket = guest_quote.dumps({"account": (g.account or {}).get("_id"), "manual_minutes": product["manual_minutes"], "browser": guest_browser_digest(), "product": product_id,
                                                  "price": str(found["price_usdt"]), "ref": "GS-" + secrets.token_hex(16).upper(),
                                                  "cart_revision": cart_revision})
                product["guest_price"] = found["price_usdt"]
        return render_page("checkout.html", product=product, ticket=ticket, guest_ticket=guest_ticket,
                               guest_methods=methods.values(), maintenance=maintenance, initial_quantity=initial_quantity,
                               cart_quantity=cart_line.get("quantity"))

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
        product = listing_settings.lookup_product(db, shop, product_id)
        if product and db.storefront_listings.find_one({"_id": product["_id"], "hidden": True}, {"_id": 1}):
            abort(404)
        quantity = request.form.get("quantity", "1")
        remember_quantity(product_id, quantity)
        uid = g.wallet["user_id"]
        if rate_limit(db, f"shop-purchase:{uid}", 10):
            flash("Please wait a minute before trying another checkout.")
            return redirect(url_for("orders"))
        # Channel membership applies to Telegram identities only.
        missing, unavailable = ([], False) if g.wallet.get("web_only") else _membership(shop, db, uid)
        if unavailable or missing:
            return render_page("membership.html", missing=missing, unavailable=unavailable, product_id=product_id), 503 if unavailable else 403
        try:
            with work_guard(db, wait=False):
                response = make_response(purchase_with_wallet(app, shop, g.wallet, {
                    "client_order_id": fields["id"], "product_id": product_id, "quantity": quantity,
                }, expected_unit_price=Decimal(fields["price"]),
                    manual_minutes=listing_settings.delivery_minutes(fields), validate_manual=accepts_manual,
                    website_policy=website_order_policy))
        except RuntimeError:
            flash("The shop is temporarily busy. Check your orders before retrying.")
            return redirect(url_for("orders"))
        result = response.get_json(silent=True) or {}
        order_id = result.get("orderCode")
        if order_id:
            if result.get("success") is True:
                # Use the recorded quantity so a replay with edited form data cannot remove another item.
                delivered = db.orders.find_one({"order_id": order_id, "user_id": uid}, {"quantity": 1})
                if delivered and isinstance(delivered.get("quantity"), int):
                    complete_cart_line(product_id, delivered["quantity"], fields.get("cart_revision"))
                session.pop("checkout_product", None)
                session.pop("checkout_quantity", None)
            elif result.get("message"):
                flash(result["message"])
            return redirect(url_for("order_detail", order_id=order_id))
        flash(result.get("message") or "Purchase could not be confirmed. Check your orders before retrying.")
        return redirect(url_for("checkout", product_id=product_id) if response.status_code in {400, 404, 409} else url_for("orders"))

    @app.get("/orders")
    def orders():
        if not g.account:
            return wallet_redirect()
        query = own_orders()
        text = request.args.get("q", "").strip()[:100]
        status = request.args.get("status", "")
        if status not in ORDER_FILTERS:
            status = ""
        if text:
            pattern = re.compile(re.escape(text.lstrip("#") if text.startswith("#") and len(text) > 1 else text), re.I)
            query["$or"] = [{"order_id": pattern}, {"product_name": pattern}]
        if status == "delivered":
            query.update(status="delivered", delivery_revoked={"$ne": True})
        elif status == "open":
            query.update(status={"$in": ["pending", "pending_stock", "api_processing", "paid", "processing", "manual_paid", "guest_paid", "guest_review"]},
                         delivery_revoked={"$ne": True})
        elif status == "closed":
            query["$and"].append({"$or": [
                {"status": {"$in": ["expired", "failed", "refunded", "cancelled", "rejected"]}},
                {"delivery_revoked": True},
            ]})
        count = db.orders.count_documents(query)
        total_pages = max(1, (count + ORDER_PAGE_SIZE - 1) // ORDER_PAGE_SIZE)
        page = min(shop.parse_positive_int(request.args.get("page"), 1, minimum=1), total_pages)
        rows = db.orders.find(query, ORDER_FIELDS).sort([("created_at", -1), ("_id", -1)])
        return render_page("orders.html", orders=list(rows.skip((page - 1) * ORDER_PAGE_SIZE).limit(ORDER_PAGE_SIZE)),
                               q=text, status=status, order_filters=ORDER_FILTERS, page=page, total_pages=total_pages)

    @app.get("/orders/<order_id>")
    def order_detail(order_id):
        if guest.REF.fullmatch(order_id.upper()) and g.account:
            row = guest.find_payment(db, order_id.upper())
            if not account_owns(row):
                abort(404)
            return guest_order(row["ref_id"])
        if not g.wallet:
            return wallet_redirect()
        order = db.orders.find_one({"order_id": order_id.upper(), "user_id": g.wallet["user_id"]})
        if order is None:
            abort(404)
        delivered = order.get("status") == "delivered" and not order.get("delivery_revoked")
        items = (order.get("items") or []) if delivered else []
        return render_page("order_detail.html", order=order, items=items, **receipt(order,order.get("api_product_id")))

    from web_admin import market
    market.register(app, shop, render_page, listed_products, mark_safety, check_csrf, client_ip, display_rate)
    tools.register(app,shop,render_page,listed_products,check_csrf,guest,guest_owns)

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(503)
    def error_page(error):
        if request.method == "POST" and request.endpoint in {"supplier_submit", "save_budget"}:
            return "Request could not be completed. Reload the page and try again.", error.code
        if request.endpoint in {"product_image", "my_avatar"}:
            return "", error.code
        return render_page("error.html", code=error.code), error.code

    return app


def mount_storefront(admin, shop):
    path = SHOP_PATH
    if active_path(admin.db) == path:
        path = "/storefront"
    admin.config["STOREFRONT_MOUNT"] = path
    external_url = os.getenv("STOREFRONT_EXTERNAL_URL", "").strip()
    if external_url:
        external_url = _url_at_mount(external_url, "") or _url_at_mount(external_url, SHOP_PATH)
        if not external_url:
            raise ValueError("STOREFRONT_EXTERNAL_URL must be the HTTPS storefront address.")
        admin.config["STOREFRONT_EXTERNAL_URL"] = external_url
        admin.wsgi_app = DispatcherMiddleware(admin.wsgi_app, {path: _storefront_redirects(external_url)})
        return

    storefront = create_storefront_app(admin.db, shop, mount=path)
    admin.wsgi_app = DispatcherMiddleware(admin.wsgi_app, {path: storefront})
    log_email_setup(storefront)


def log_email_setup(storefront):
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

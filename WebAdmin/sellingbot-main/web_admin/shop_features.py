"""Storefront-only merchandising, after-sales requests and opt-in notifications."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.parse import quote
import json
from urllib.parse import unquote
import re
import time
import secrets

from web_admin.api_security import rate_limit
from flask import jsonify, abort, flash, g, redirect, request, session, url_for
from web_admin.shop_countries import COUNTRIES
from web_admin.storefront_auth import email_ready, send_email, normalize_email


def digest(*values):
    return sha256(repr(values).encode()).hexdigest()


def search_text(p):
    return " ".join([p["name"], p["group"], p.get("subgroup", ""), p["family"], p["variant"], p["term"]]).casefold()


def rate(db, shop):
    if not g.account or g.account.get("country") != "NG":
        return None
    if not hasattr(g, "ngn"):
        config = shop.get_setting(db,"website_naira",{}) or {}
        g.ngn = config.get("rate") if config.get("enabled") else None
    return g.ngn


def families(products):
    result = {}
    for p in products:
        group = p.get("family")
        if group:
            result.setdefault(group, []).append(p)
    return result


def collapse(products):
    groups = families(products)
    seen = set()
    out = []
    for p in products:
        key = p.get("family")
        if not key:
            out.append(p)
        elif key not in seen:
            seen.add(key)
            rows = groups[key]
            first = next((r for r in rows if r["available"]),rows[0])
            out.append(dict(first, choices=len(rows), family_stock=sum(r["stock"] for r in rows if r["available"]) if len(rows) > 1 else first["stock"]))
    return out


def register(app, shop, render, listed, csrf, guest, owns):
    db = app.db

    def member():
        if not g.account:
            abort(403)
        return g.account["_id"]

    def find(pid):
        item = next((p for p in listed() if p["id"] == pid),None)
        if not item:
            abort(404)
        return item

    @app.post("/country")
    def country():
        csrf()
        email = member()
        account = g.account
        pending = account.get("country_request")
        query = {"_id":email,"auth_version":account.get("auth_version")}
        if request.form.get("action") == "cancel":
            if pending and request.form.get("requested") == pending and (request.form.get("request_id") or None) == account.get("country_request_id"):
                result = db.storefront_accounts.update_one(
                    dict(query,country_request=pending,country_request_id=account.get("country_request_id")),
                    {"$unset":{"country_request":"","country_request_id":"","country_requested_at":""},
                     "$push":{"country_history":{"requested":pending,"previous":account.get("country"),"status":"cancelled","at":shop.utcnow()}}})
                flash("Request cancelled." if result.modified_count else "Request changed. Refresh and try again.")
            else:
                flash("No matching pending request.")
            return redirect("/profile")
        value = request.form.get("country","")
        if value not in COUNTRIES:
            abort(400)
        if not g.account.get("country"):
            db.storefront_accounts.update_one({"_id":email,"country":{"$in":[None,""]}},{"$set":{"country":value}})
            flash("Country saved.")
        elif value != g.account["country"]:
            result = db.storefront_accounts.update_one(
                dict(query,country=account["country"],country_request={"$exists":False}),
                {"$set":{"country_request":value,"country_request_id":secrets.token_urlsafe(18),"country_requested_at":shop.utcnow()}})
            flash("Country change requested. Support will review it." if result.modified_count else "A request is already pending or your country changed. Refresh and try again.")
        return redirect("/profile")

    @app.get("/browse-data")
    def browse_data():
        return jsonify([{"id":p["id"],"name":p["name"],"group":p["group"],"query":search_text(p),"path":p["public_path"],
                         "image":p["logo_url"] or p["image_url"]} for p in listed()])

    @app.get("/saved")
    @app.get("/compare")
    def library():
        compare = request.path == "/compare"
        ids = request.args.getlist("id")[:4] if compare else (g.account or {}).get("wishlist",[])
        products = {p["id"]:p for p in listed()}
        try:
            recent = json.loads(unquote(request.cookies.get("recent_plans","[]")))
            recent = [i for i in recent if isinstance(i,str)][:10] if not compare and isinstance(recent,list) else []
        except ValueError:
            recent = []
        alerts = []
        cases = []
        if g.account and not compare:
            alerts = [{"id":r["_id"],"label":r["name"],"kind":r["kind"],"date":r.get("date","")}
                      for r in db.website_alerts.find({"email":member(),"state":"waiting"}).limit(100)]
            cases = [{"order":r["_id"],"state":r["state"],"reply":r.get("reply","")}
                     for r in db.website_cases.find({"email":member()}).sort("created",-1).limit(50)]
        return render("library.html", compare=compare, options=[{"id":p["id"],"name":p["name"]} for p in products.values()] if compare else [], products=[products[i] for i in dict.fromkeys(ids) if i in products],
                      recent=[products[i] for i in dict.fromkeys(recent) if i in products],alerts=alerts,cases=cases)

    @app.post("/saved/<pid>")
    def wishlist(pid):
        csrf()
        email = member()
        p = find(pid)
        remove = request.form.get("remove")=="1"
        db.storefront_accounts.update_one({"_id":email},{"$pull" if remove else "$addToSet":{"wishlist":pid}})
        flash("Removed from wishlist." if remove else "Saved to wishlist.")
        return redirect("/saved" if remove else p["public_path"])

    @app.post("/alerts/cancel/<key>")
    def cancel_alert(key):
        csrf()
        db.website_alerts.delete_one({"_id":key,"email":member(),"state":"waiting"})
        return redirect("/saved")

    @app.post("/alerts/stock/<pid>")
    def stock_alert(pid):
        csrf()
        email = member()
        p = find(pid)
        if p["available"]:
            flash("This plan is available now.")
        elif not email_ready(app.config):
            flash("Email alerts are temporarily unavailable.")
        else:
            db.website_alerts.update_one({"_id":digest(email,"stock",pid)},{"$set":dict(
                kind="stock",email=email,pid=pid,name=p["name"],state="waiting",due=shop.utcnow())},upsert=True)
            flash("We’ll email you once when this plan is back in stock.")
        return redirect(p["public_path"])

    @app.post("/aftercare/<kind>/<oid>")
    def aftercare(kind,oid):
        csrf()
        if kind=="guest":
            row = guest.find_payment(db,oid)
            if not owns(row) or row.get("status")!="completed":
                abort(403)
            email, pid = row["guest_email"], row["guest_product_id"]
            order = db.orders.find_one({"_id":oid,"guest_order":True})
        elif kind=="wallet" and g.wallet:
            email = member()
            order = db.orders.find_one({"order_id":oid,"user_id":g.wallet["user_id"],"guest_order":{"$ne":True}})
            pid = (order or {}).get("api_product_id")
        else:
            abort(403)
        if not order or order.get("status")!="delivered" or order.get("delivery_revoked") or order.get("is_replacement"):
            abort(403)
        action = request.form.get("action")
        key = digest(email,"expiry",oid)
        if action=="case":
            msg = request.form.get("issue","").strip()
            if not 8<=len(msg)<=800:
                flash("Describe the issue in 8 to 800 characters.")
            else:
                db.website_cases.update_one({"_id":oid},{"$setOnInsert":dict(email=email,kind=kind,
                    name=order["product_name"],issue=msg,state="Submitted",created=shop.utcnow())},upsert=True)
                flash("Your request is on file. Check this receipt for updates.")
        elif action=="cancel":
            db.website_alerts.delete_one({"_id":key,"state":"waiting"})
        elif action=="expiry":
            try:
                date = datetime.strptime(request.form.get("date",""),"%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                abort(400)
            now = shop.utcnow().replace(tzinfo=timezone.utc)
            if not now.date()<date.date()<=(now+timedelta(days=3650)).date():
                flash("Choose a future expiry date within ten years.")
            elif not email_ready(app.config):
                flash("Email alerts are temporarily unavailable.")
            else:
                db.website_alerts.update_one({"_id":key},{"$set":dict(kind="expiry",email=email,pid=pid,
                    name=order["product_name"],state="waiting",date=date.date().isoformat(),
                    due=max(now,date-timedelta(days=3)))},upsert=True)
                flash("Reminder saved. You can cancel it here.")
        else:
            abort(400)
        return redirect(url_for("guest_order",ref_id=oid) if kind=="guest" else url_for("order_detail",order_id=oid))

    @app.post("/search-event")
    def search_event():
        csrf()
        term = " ".join(request.form.get("q","").lower().split())
        # Aggregate short search phrases without customer or session identifiers.
        if re.fullmatch(r"[a-z][a-z0-9 +&-]{1,47}",term) and not re.search(r"\d{5}|[a-z0-9]{18}",term):
            now = shop.utcnow()
            day = now.date().isoformat()
            if not rate_limit(db,"search:"+session["csrf"],12):
                match = any(term in search_text(p) for p in listed())
                db.website_searches.update_one({"_id":digest(day,term)},{"$set":{"term":term,"day":day},
                    "$inc":{"count":1,"misses":int(not match)}},upsert=True)
        return "",204


def send_due(app,shop):
    if not email_ready(app.config):
        return
    db = app.db
    now = shop.utcnow()
    stock = None
    for row in db.website_alerts.find({"state":"waiting","due":{"$lte":now}}).sort("due",1).limit(50):
        if row["kind"]=="stock":
            if stock is None:
                stock = {shop.public_api_product_id(p):p for p in shop.get_products_with_availability(db)
                         if p.get("api_enabled") is not False and p.get("enabled") is not False}
            p = stock.get(row["pid"])
            minimum = shop.parse_positive_int((p or {}).get("min_order_quantity"),1,minimum=1)
            if (not p or min(int(p.get("available_stock") or 0),shop.parse_positive_int(p.get("max_order_quantity"),100,minimum=1))<minimum or float(p.get("price_usdt") or 0)<=0
                or db.storefront_listings.find_one({"_id":p["_id"],"hidden":True}) or shop.get_setting(db,"maintenance_mode",False)):
                db.website_alerts.update_one({"_id":row["_id"],"state":"waiting"},{"$set":{"due":now+timedelta(minutes=10)}})
                continue
            subject = "Back in stock · Stock Markky"
            body = row["name"]+" was available when we checked. Stock may change."
        else:
            subject = "Subscription reminder · Stock Markky"
            body = f'You set a reminder for {row["name"]}. Your selected expiry date is {row["date"]}.'
        url = "https://stockmarkky.com/product/"+quote(row["pid"],safe="") if row.get("pid") else "https://stockmarkky.com/catalogue"
        claim = {"_id":row["_id"],"state":"waiting","due":row["due"]}
        if not db.website_alerts.update_one(claim,{"$set":{"state":"sending","claimed":now}}).matched_count:
            continue
        try:
            send_email(app.config,row["email"],subject,body+"\n\n"+url+"\n\nThis is a one-time alert you requested.")
        except Exception:
            db.website_alerts.update_one({"_id":row["_id"],"state":"sending"},{"$set":{"state":"waiting","due":now+timedelta(hours=1)}})
        else:
            db.website_alerts.delete_one({"_id":row["_id"],"state":"sending"})


# Owner mail uses the same queues as WebAdmin. Only references leave the dashboard.
def owner_queues(now):
    return [
        ("manual", "orders", {"status": "manual_paid"}, "order_id", "Orders → Manual delivery"),
        ("replacement", "replacement_reports", {"status": {"$in": ["pending", "reviewing", "approved", "replacement_ready"]}},
         "report_id", "Replacement requests"),
        ("replacement", "website_cases", {"state": "Submitted"}, "_id", "Storefront → Sales & operations → Support cases"),
        ("stock", "orders", {"status": {"$in": ["pending_stock", "guest_review"]}}, "order_id", "Orders → Waiting for stock or delivery review"),
        ("stock", "orders", {"status": "guest_paid", "paid_at": {"$lt": now - timedelta(minutes=5)}},
         "order_id", "Orders → Direct payments waiting for delivery"),
        ("payment", "pending_payments", {"status": {"$in": ["upi_submitted", "binance_submitted",
         "usdt_manual_submitted", "web_payment_submitted"]}}, "ref_id", "Payment reviews"),
        ("refund", "orders", {"refund_status": "refund_requested", "is_replacement": {"$ne": True}},
         "order_id", "Orders → Refund requests"),
        ("payout", "stock_manager_payment_requests", {"status": "pending"}, "request_id", "Stock manager payout requests"),
    ]


def claim_mail(collection, query, field, now, limit, projection):
    # A worker shutdown leaves a short lease, never a permanent sending flag.
    eligible = {**query, field + ".done": {"$ne": True},
                "$or": [{field + ".retry": None}, {field + ".retry": {"$lte": now}}]}
    token = secrets.token_hex(16)
    for row in collection.find(eligible, projection).limit(limit):
        lock = {field + ".token": token, field + ".retry": now + timedelta(minutes=5)}
        if collection.update_one({**eligible, "_id": row["_id"]}, {"$set": lock}).modified_count:
            yield row, {"_id": row["_id"], field + ".token": token}


def send_owner_alerts(app, now):
    db = app.db
    settings = db.website_mail.find_one({"_id": "owner"})
    address = normalize_email(settings["email"] if settings else "support@stockmarkky.com")
    if not address:
        return
    if settings and settings.get("test_requested"):
        key = {"_id": "owner", "updated": settings["updated"], "test_requested": True}
        if db.website_mail.update_one(key, {"$set": {"test_requested": False, "test_status": "Sending"}}).modified_count:
            try:
                send_email(app.config, address, "Stock Markky · WebAdmin email test",
                           "This inbox is configured for private Stock Markky alerts. Manage alerts in WebAdmin under Storefront & listings → Email alerts.")
                status = "Accepted by email provider"
            except Exception:
                status = "Failed. Check the address and email configuration."
            db.website_mail.update_one({"_id": "owner", "updated": settings["updated"]}, {"$set": {"test_status": status}})
        # A test must not postpone pending alerts or send them to an outdated inbox.
        current = db.website_mail.find_one({"_id": "owner"})
        if not current or current.get("updated") != settings["updated"]:
            return
        settings = current
    if settings and not settings.get("enabled"):
        return
    sections, claims = [], []
    for topic, name, query, ref, label in owner_queues(now):
        if settings and topic not in settings["topics"]:
            continue
        field = "owner_alert_" + topic
        refs = []
        for row, key in claim_mail(db[name], query, field, now, 20, {ref: 1, "manual_minutes": 1}):
            reference = str(row.get(ref) or row["_id"])
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", reference):
                reference = "See WebAdmin"
            if topic == "manual" and row.get("manual_minutes"):
                reference += f" · {int(row['manual_minutes'])} min estimate"
            refs.append(reference)
            claims.append((name, key, field))
        if refs:
            sections.append(f"{label} ({len(refs)})\n" + "\n".join(refs))
    if not claims:
        return
    # Respect an owner changing or disabling the address during the scan.
    if settings != db.website_mail.find_one({"_id": "owner"}):
        return
    subject = f"Stock Markky · {len(claims)} pending " + ("item" if len(claims) == 1 else "items")
    if any(field == "owner_alert_manual" for _, _, field in claims):
        subject += " · Paid delivery due"
    send_email(app.config, address, subject, "Open WebAdmin to review these items.\n\n" + "\n\n".join(sections))
    for name, key, field in claims:
        db[name].update_one(key, {"$set": {field: {"done": True, "sent": now}}})
    db.website_mail.update_one({"_id": "service"}, {"$set": {"last_owner": now}})
    print("Owner alert accepted by email provider", flush=True)


def delivery_recipient(db, order):
    ref = str(order["order_id"])
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", ref):
        return None
    if order.get("guest_order"):
        invoice = db.pending_payments.find_one({"_id": ref, "pay_type": "guest_order", "status": "completed",
                                                "guest_email": order.get("guest_email")}, {"guest_email": 1})
        if not invoice:
            return None
        return invoice["guest_email"], "/guest/orders/" + ref
    uid = order.get("user_id")
    if not uid or (order.get("api_purchase") and order.get("order_source") != "storefront"):
        return None
    user = db.users.find_one({"user_id": uid, "blocked": {"$ne": True}}, {"web_only": 1})
    if not user:
        return None
    if user.get("web_only"):
        query = {"web_user_id": uid, "web_wallet_id": user["_id"]}
    else:
        query = {"telegram_user_id": uid, "linked_at": {"$lte": order["created_at"]}}
    account = db.storefront_accounts.find_one(query, {"_id": 1})
    if account:
        return account["_id"], "/orders/" + ref


def send_delivery_alerts(app, now, since):
    db = app.db
    base = app.config.get("SHOP_URL", "").rstrip("/")
    if not base:
        return
    query = {"status": "delivered", "delivered_at": {"$gte": since}, "delivery_revoked": {"$ne": True},
             "is_replacement": {"$ne": True}, "items.0": {"$exists": True}}
    fields = dict.fromkeys(("order_id", "guest_order", "guest_email", "user_id", "created_at", "api_purchase", "order_source"), 1)
    failed = False
    for order, key in claim_mail(db.orders, query, "delivery_email", now, 30, fields):
        try:
            target = delivery_recipient(db, order)
            if not target or not normalize_email(target[0]) or any(ch in target[0] for ch in ",;:"):
                # A direct order can be delivered just before its invoice is finalized.
                if order.get("guest_order"):
                    continue
                outcome = {"done": True, "skipped": True}
            else:
                if not db.orders.find_one({**key, **query}, {"_id": 1}):
                    continue
                email, path = target
                send_email(app.config, email, f'{app.config["SHOP_NAME"]} · Your order is ready',
                           f'Your order {order["order_id"]} is ready. Open your private order page to view the delivery.\n\n'
                           + base + path + "\n\nKeep this link private. Never share your sign-in or verification codes.")
                outcome = {"done": True, "sent": now}
        except Exception as error:
            failed = True
            app.logger.warning("Delivery email will retry (%s)", type(error).__name__)
            continue
        db.orders.update_one(key, {"$set": {"delivery_email": outcome}})
    return failed


def send_order_notifications(app, shop):
    now = shop.utcnow()
    db = app.db
    initial = db.website_mail.update_one({"_id": "service"}, {"$setOnInsert": {"since": now}}, upsert=True)
    health = "Email service unavailable"
    if email_ready(app.config):
        health = "Email service configured"
        try:
            send_owner_alerts(app, now)
        except Exception as error:
            app.logger.warning("Owner alerts will retry (%s)", type(error).__name__)
            health = "Owner email failed. Retry scheduled."
        since = db.website_mail.find_one({"_id": "service"})["since"]
        if send_delivery_alerts(app, now, since):
            health = "Some delivery emails failed. Retry scheduled."
    db.website_mail.update_one({"_id": "service"}, {"$set": {"checked": now, "health": health}})
    if initial.upserted_id:
        print("Order email checks started · " + health, flush=True)


def order_mail_worker(app, shop):
    while True:
        try:
            with app.app_context():
                send_order_notifications(app, shop)
        except Exception as error:
            app.logger.warning("Order email checks paused (%s)", type(error).__name__)
        time.sleep(60)


def worker(app,shop):
    while True:
        time.sleep(60)
        try:
            with app.app_context():
                app.db.website_alerts.update_many({"state":"sending","claimed":{"$lt":shop.utcnow()-timedelta(minutes=30)}},
                    {"$set":{"state":"waiting"}})
                send_due(app,shop)
        except Exception as error:
            app.logger.warning("Storefront alerts paused (%s)",type(error).__name__)

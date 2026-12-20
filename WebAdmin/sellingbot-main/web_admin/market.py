"""Private supplier proposals. Only the admin product editor can publish."""
from hashlib import sha256
import re
from flask import abort, flash, g, redirect, request
from pymongo.errors import DuplicateKeyError
from .api_security import rate_limit
from .product_copy import UNSAFE
from .shop_countries import COUNTRIES


def text(key, limit):
    value = " ".join(request.form.get(key, "").split())
    if not 2 <= len(value) <= limit or not value.isprintable() or UNSAFE.search(value):
        raise ValueError("Use short public business and product details. Leave out email addresses and private codes.")
    return value


def register(app, shop, render, listed, mark_safety, csrf, client_ip, rate):
    db = app.db
    # The dashboard retrieves only this account's offers, most recent first.
    db.market_offers.create_index([("supplier", 1), ("created", -1)])
    db.market_offers.create_index([("state", 1), ("created", -1)])
    db.market_suppliers.create_index([("state", 1), ("created", -1)])

    def identity():
        if not g.account:
            abort(403)
        return sha256(g.account["_id"].encode()).hexdigest()

    @app.get("/sell")
    def supplier_portal():
        supplier, offers = None, []
        if g.account:
            key = identity()
            supplier = db.market_suppliers.find_one({"_id":key}, {"_id":0, "company":1, "state":1})
            if supplier:
                offers = list(db.market_offers.find({"supplier":key}, {"_id":1, "name":1, "cost":1, "state":1, "region":1}).sort("created",-1).limit(50))
        return render("supplier.html", supplier=supplier, offers=offers, countries=COUNTRIES if g.account and not supplier else {})

    @app.post("/sell")
    def supplier_submit():
        csrf()
        key = identity()
        if rate_limit(db, "supplier:"+key, 12, 3600) or rate_limit(db, "supplier-ip:"+client_ip(), 60, 3600):
            abort(429)
        action = request.form.get("action")
        now = shop.utcnow()
        try:
            if action == "apply":
                country = request.form.get("country", "")
                if country not in COUNTRIES or request.form.get("rights") != "1":
                    raise ValueError("Choose your registration country and confirm your resale rights.")
                db.market_suppliers.insert_one(dict(_id=key, email=g.account["_id"], company=text("company",90),
                    country=country, reference=text("reference",80), state="Pending", created=now))
                flash("Application received. Return here to check the decision.")
            elif action == "withdraw":
                changed = db.market_offers.update_one({"_id":request.form.get("offer",""), "supplier":key,
                    "state":{"$in":["Pending","Accepted"]}}, {"$set":{"state":"Withdrawn","updated":now}})
                if not changed.modified_count:
                    abort(404)
                flash("Offer withdrawn. Contact support about any existing commitments.")
            elif action == "offer":
                if not db.market_suppliers.find_one({"_id":key,"state":"Approved"}):
                    abort(403)
                cost = request.form.get("cost","")
                if not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,3})?",cost) or float(cost) <= 0:
                    raise ValueError("Enter a positive USD unit cost with up to three decimal places.")
                name, region = text("name",100), text("region",80)
                if request.form.get("rights") != "1":
                    raise ValueError("Confirm that you can supply this product.")
                # Reject a repeated submission, including concurrent double clicks.
                ref = sha256(repr((key,name.casefold(),region.casefold())).encode()).hexdigest()
                row = dict(name=name, region=region, supplier=key, cost=cost, terms=text("terms",400),
                           state="Pending", created=now, updated=now)
                db.market_offers.update_one({"_id":ref,"state":{"$in":["Declined","Withdrawn"]}},
                                            {"$set":row},upsert=True)
                flash("Offer submitted for private review.")
            else:
                abort(400)
        except DuplicateKeyError:
            flash("You already have an application or active offer for these details.")
        except ValueError as error:
            flash(str(error))
        return redirect("/sell")

    @app.get("/plan-finder")
    def plan_finder():
        rows = [p for p in listed() if not p["seo_hidden"] and (p["available"] or p["manual_minutes"])]
        mark_safety(rows)
        rows = sorted((p for p in rows if not p.get("safety_notice")),key=lambda p:p["price"]*p["min"])
        budget = (g.account or {}).get("plan_budget")
        if budget and budget.get("currency") == "NGN" and not rate():
            budget = None
        return render("finder.html", products=rows, budget=budget,
                      saved=(g.account or {}).get("wishlist",[]), estimate_rate=rate(),
                      maintenance=shop.get_setting(db,"maintenance_mode",False))

    @app.post("/plan-finder")
    def save_budget():
        csrf()
        identity()
        if rate_limit(db, "plan-budget:"+g.account["_id"], 15):
            abort(429)
        if request.form.get("clear") == "1":
            update = {"$unset":{"plan_budget":""}}
        else:
            amount, currency = request.form.get("amount",""), request.form.get("currency","")
            if currency != "USD" and not (currency == "NGN" and rate()):
                flash("Choose an available currency.")
                return redirect("/plan-finder")
            if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,3})?",amount) or float(amount)<=0:
                flash("Enter a positive budget.")
                return redirect("/plan-finder")
            budget = {"amount":amount,"currency":currency}
            selected = list(dict.fromkeys(request.form.getlist("selected")))
            if selected:
                if len(selected)>4 or any(len(pid)>100 for pid in selected):
                    abort(400)
                rows = [p for p in listed() if p["id"] in selected and not p["seo_hidden"]
                        and (p["available"] or p["manual_minutes"])]
                mark_safety(rows)
                budget["plans"] = [p["id"] for p in rows if not p.get("safety_notice")]
                if len(budget["plans"]) != len(selected):
                    flash("Availability changed. Review the options and save again.")
                    return redirect("/plan-finder")
            update = {"$set":{"plan_budget":budget}}
        db.storefront_accounts.update_one({"_id":g.account["_id"]},update)
        flash("Budget saved." if "$set" in update else "Budget cleared.")
        return redirect("/plan-finder")

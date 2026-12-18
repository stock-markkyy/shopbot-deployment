"""Owner reporting and storefront preferences. No payment or stock writes."""
from collections import Counter
from decimal import Decimal, InvalidOperation
from datetime import timedelta
from flask import request, flash, render_template, redirect, url_for
from web_admin.shop_countries import COUNTRIES

STATES = ["Submitted","Under review","More information needed","Approved","Replacement sent","Declined","Closed"]


def dashboard(db,shop):
    days = request.args.get("days","30")
    days = int(days) if days in ("1","7","30","90") else 30
    start = shop.utcnow().replace(hour=0,minute=0,second=0,microsecond=0)-timedelta(days=days-1)
    totals, volume, buyers, statuses, daily, plans = (Counter() for _ in range(6))
    query = {"created_at":{"$gte":start},"is_replacement":{"$ne":True},
             "$or":[{"order_source":{"$in":["storefront","storefront_guest"]}},{"api_client_order_id":{"$regex":"^web-"}}]}
    fields = {k:1 for k in ("created_at","status","delivery_revoked","amount_usdt","quantity","guest_email","user_id","product_name")}
    for row in db.orders.find(query,fields):
        status = "revoked" if row.get("delivery_revoked") else row.get("status","unknown")
        statuses[status]+=1
        if status!="delivered":
            continue
        amount = Decimal(str(row.get("amount_usdt") or 0))
        name = row.get("product_name") or "Unknown"
        totals[name]+=amount
        volume[name]+=int(row.get("quantity") or 0)
        daily[row["created_at"].date().isoformat()]+=amount
        buyer = row.get("guest_email") or row.get("user_id")
        if buyer:
            buyers[buyer]+=1
    counts,misses = Counter(),Counter()
    for r in db.website_searches.find({"day":{"$gte":start.date().isoformat()}}):
        counts[r["term"]]+=r["count"]
        if r.get("misses"):
            misses[r["term"]]+=r["misses"]
    for row in db.storefront_listings.find({"family":{"$exists":True,"$ne":""}},{"family":1}):
        plans[row["family"]]+=1
    revenue=sum(totals.values(),Decimal(0))
    n=statuses["delivered"]
    metrics=[("Delivered sales · USDT",f"{revenue:,.2f}"),("Delivered orders",n),
             ("Average · USDT",f"{revenue/max(1,n):,.2f}"),("Repeat buyers",sum(v>1 for v in buyers.values()))]
    q=request.args.get("customer","").strip()[:100]
    show_all = request.args.get("accounts") == "all" and not q
    country_filter = {} if show_all else {"country_request": {"$exists": True}}
    if q:
        country_filter = {"_id": q.lower()} if "@" in q[1:] else {"shop_handle": q.lower().removeprefix("@")}
    country_page=shop.int_arg("country_page",1,minimum=1)
    customers=list(db.storefront_accounts.find(country_filter,{"shop_handle":1,"name":1,"country":1,"country_request":1,"country_request_id":1}).sort("_id",1).skip((country_page-1)*25).limit(26))
    history_page=shop.int_arg("history_page",1,minimum=1)
    history_filter = {"country_history.0": {"$exists": True}}
    if q:
        history_filter["_id"] = customers[0]["_id"] if customers else {"$in": []}
    history=list(db.storefront_accounts.aggregate([
        {"$match": history_filter},
        {"$project": {"country_history": 1}},
        {"$unwind": {"path": "$country_history", "includeArrayIndex": "position"}},
        {"$sort": {"country_history.at": -1, "_id": 1, "position": -1}},
        {"$skip": (history_page-1)*25}, {"$limit": 26}]))
    case_page=shop.int_arg("page",1,minimum=1)
    cases=list(db.website_cases.find({}).sort("created",-1).skip((case_page-1)*25).limit(26))
    return render_template("website_operations.html",days=days,metrics=metrics,totals=totals,volume=volume,
        daily=sorted(daily.items(),reverse=True),statuses=statuses.most_common(), searches=counts.most_common(20),
        misses=misses.most_common(20),families=plans.most_common(),customers=customers[:25],countries=COUNTRIES,
        q=q, show_all=show_all, country_page=country_page, country_more=len(customers)>25, history=history[:25], history_page=history_page, history_more=len(history)>25, cases=cases[:25],page=case_page,more=len(cases)>25,states=STATES,
        config_ng=shop.get_setting(db,"website_naira",{}) or {},
        waiting=db.website_alerts.count_documents({"state":"waiting"}))


def update(db,shop,log):
    f=request.form
    action=f.get("operation")
    try:
        if action=="naira":
            rate=Decimal(f.get("rate","").strip() or "0")
            enabled=f.get("enabled")=="1"
            if not rate.is_finite() or rate<0 or rate>10000000 or (enabled and rate<Decimal("0.0001")):
                raise ValueError
            shop.set_setting(db,"website_naira",{"rate":float(rate),"enabled":enabled})
        elif action=="country":
            requested=f.get("requested","")
            if requested not in COUNTRIES or f.get("decision") not in ("approve","decline"):
                raise ValueError
            query={"_id":f["customer"],"country_request":requested,"country_request_id":f.get("request_id") or None}
            account=db.storefront_accounts.find_one(query,{"country":1})
            if not account:
                raise ValueError
            status="approved" if f["decision"]=="approve" else "declined"
            change={"$unset":{"country_request":"","country_request_id":"","country_requested_at":""},
                    "$push":{"country_history":{"requested":requested,"previous":account.get("country"),
                                               "status":status,"at":shop.utcnow()}}}
            if status=="approved":
                change["$set"]={"country":requested}
            query["country"] = account.get("country")
            if not db.storefront_accounts.update_one(query,change).matched_count:
                raise ValueError
        elif action=="case":
            reply=f.get("reply","").strip()
            if f.get("state") not in STATES or len(reply)>800:
                raise ValueError
            if not db.website_cases.update_one({"_id":f["order"]},{"$set":{"state":f["state"],"reply":reply,"updated":shop.utcnow()}}).matched_count:
                raise ValueError
        else:
            raise ValueError
    except (InvalidOperation,ValueError):
        flash("Check the values or refresh the page. No update was saved.","error")
    else:
        log(db,"website_operation","Updated "+action+(" "+f["order"] if action=="case" else ""))
        flash("Website settings updated.","success")
    return redirect(url_for("website_settings",view="operations",_anchor=action if action in ("case","country","naira") else ""))

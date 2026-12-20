"""Owner-only sourcing workspace. No writes to public products or stock."""
from decimal import Decimal
import re
from flask import abort, flash, redirect, render_template, request, url_for
from .product_copy import UNSAFE

# Stable IDs keep saved edits attached when the list changes.
IDEAS = {
    "steam": ("Steam Wallet gift card", "Gift Cards", "Steam", "Confirm the wallet currency, face value and eligible account countries."),
    "xbox": ("Xbox gift card", "Gift Cards", "Xbox", "Check store country and whether the balance can fund subscriptions."),
    "ps": ("PlayStation Store gift card", "Gift Cards", "PlayStation", "Verify account region, currency and voucher denomination."),
    "nintendo": ("Nintendo eShop gift card", "Gift Cards", "Nintendo", "Check eShop country and face value."),
    "apple": ("Apple Gift Card", "Gift Cards", "Apple", "Check the Apple Account region and where the card can be used."),
    "google": ("Google Play gift card", "Gift Cards", "Google Play", "Confirm residency, location and payment profile requirements."),
    "discord": ("Discord Nitro gift", "Subscriptions", "Discord", "Specify Nitro tier, gift duration and redemption deadline."),
    "minecraft": ("Minecraft game licence", "Gaming", "Minecraft", "Confirm platform, edition and permitted activation countries."),
    "roblox": ("Roblox gift card", "Gaming", "Roblox", "Confirm currency, redemption route and what the buyer receives."),
    "office": ("Microsoft 365 Personal", "Productivity", "Microsoft", "Check licence duration, activation country and renewal rules."),
    "windows": ("Windows 11 Home licence", "Software", "Windows", "Document retail channel, device count, transfer rights and edition."),
    "security": ("Bitdefender Total Security", "Security", "Bitdefender", "Check number of devices, operating systems, region and licence term."),
    "backup": ("Cloud backup subscription", "Cloud Storage", "", "Confirm storage quota, device support and data access after expiry."),
    "esim": ("Travel data eSIM", "Travel", "eSIM", "Confirm destination, supported devices, data allowance and activation window."),
    "design": ("Design software voucher", "Design & Editing", "", "Confirm vendor, software tier, term and eligible users."),
    "hosting": ("Web hosting voucher", "Developer Tools", "Hosting", "Verify hosting term, new customer restrictions and renewal price."),
}


def approved_offer(db, key):
    offer = db.market_offers.find_one({"_id":key,"state":"Accepted"})
    if offer and db.market_suppliers.find_one({"_id":offer["supplier"],"state":"Approved"}):
        return offer


def prefill(db, key):
    row = db.market_drafts.find_one({"_id":key, "ready":True})
    if not row:
        return {}
    if key not in IDEAS:
        offer = approved_offer(db,key)
        if not offer or row.get("version") != str(offer["created"]):
            return {}
    return {k:row[k] for k in ("name","website_category","website_subgroup","supplier_notes","price_usdt")}


def dashboard(db, shop):
    def page(collection, field, states):
        state = request.args.get(field,"Pending")
        if state not in states:
            state = "Pending"
        n = min(10000,shop.int_arg(field+"_page",1,minimum=1))
        rows = list(collection.find({"state":state}).sort([("created",-1),("_id",1)]).skip((n-1)*20).limit(21))
        return dict(rows=rows[:20],more=len(rows)>20,n=n,state=state,states=states,field=field,
                    pending=collection.count_documents({"state":"Pending"}))
    sellers = page(db.market_suppliers,"business",("Pending","Approved","Suspended","Declined"))
    bids = page(db.market_offers,"offer",("Pending","Accepted","Declined","Withdrawn"))
    owners = {r["_id"]:r for r in db.market_suppliers.find({"_id":{"$in":[b["supplier"] for b in bids["rows"]]}})}
    drafts = {r["_id"]:r for r in db.market_drafts.find({"_id":{"$in":list(IDEAS)+[b["_id"] for b in bids["rows"]]}})}
    for offer in bids["rows"]:
        if drafts.get(offer["_id"],{}).get("version") != str(offer["created"]):
            drafts.pop(offer["_id"],None)
    return render_template("supply.html", ideas=IDEAS, drafts=drafts, sellers=sellers, bids=bids, owners=owners)


def price(field):
    raw = request.form.get(field,"").strip()
    if raw and (not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,3})?",raw) or Decimal(raw)<=0):
        raise ValueError("Use a positive amount with up to three decimal places.")
    return raw


def update(db, shop, log):
    key = request.form.get("key","")
    action = request.form.get("supply_action","")
    anchor = "businesses"
    params = {}
    now = shop.utcnow()
    try:
        if action == "draft":
            offer = None if key in IDEAS else approved_offer(db,key)
            if key not in IDEAS and not offer:
                raise ValueError("This offer is no longer available for review.")
            if offer:
                if request.form.get("version") != str(offer["created"]):
                    raise ValueError("This offer changed. Check the new price and terms first.")
                params.update(offer="Accepted",offer_page=int(request.form["offer_page"]) if re.fullmatch(r"[1-9][0-9]{0,3}",request.form.get("offer_page","")) else 1)
            anchor = "draft-"+key
            fields = {}
            for field,limit in (("name",100),("website_category",48),("website_subgroup",48),("supplier_notes",1500)):
                val = " ".join(request.form.get(field,"").split()) if field!="supplier_notes" else request.form.get(field,"").strip()
                if len(val)>limit or UNSAFE.search(val):
                    raise ValueError("Shorten the listing or remove private data.")
                fields[field]=val
            cost = offer["cost"] if offer else price("cost")
            sale = price("price_usdt")
            if not fields["name"] or not fields["website_category"]:
                raise ValueError("Enter a product name and category.")
            ready = request.form.get("ready")=="1"
            if ready and not (cost and sale and fields["supplier_notes"]):
                raise ValueError("Enter the cost, price and public product terms before marking this ready.")
            db.market_drafts.update_one({"_id":key},{"$set":dict(fields,cost=cost,price_usdt=sale,version=str(offer["created"]) if offer else "",
                spread=str(Decimal(sale)-Decimal(cost)) if sale and cost else "", ready=ready,updated=now)},upsert=True)
            flash("Private draft saved. No product was published.", "success")
        else:
            transitions = {"approve":("Pending","Approved"),"decline":("Pending","Declined"),
                           "suspend":("Approved","Suspended"),"restore":("Suspended","Approved"),
                           "accept_offer":("Pending","Accepted"),"decline_offer":("Pending","Declined"),
                           "close_offer":("Accepted","Declined")}
            if action not in transitions:
                abort(400)
            before,after = transitions[action]
            query = {"_id":key,"state":before}
            collection = db.market_suppliers
            if action.endswith("_offer"):
                collection = db.market_offers
                anchor = "offers"
                offer = collection.find_one(query)
                if not offer or str(offer["created"])!=request.form.get("version"):
                    raise ValueError("Offer changed. Refresh and review it again.")
                query["created"] = offer["created"]
                if action=="accept_offer":
                    if not db.market_suppliers.find_one({"_id":offer["supplier"],"state":"Approved"}):
                        raise ValueError("Review the supplier first.")
                    params["offer"]="Accepted"
            if after in {"Approved","Accepted"} and request.form.get("verified")!="1":
                raise ValueError("Confirm your verification first.")
            if not collection.update_one(query,{"$set":{"state":after,"updated":now}}).modified_count:
                raise ValueError("This record changed. Refresh and try again.")
            flash("Status updated to "+after+".", "success")
        log(db,"supply_"+action,key)
    except ValueError as exc:
        flash(str(exc),"error")
        anchor=None
    return redirect(url_for("website_settings",view="supply",_anchor=anchor,**params))

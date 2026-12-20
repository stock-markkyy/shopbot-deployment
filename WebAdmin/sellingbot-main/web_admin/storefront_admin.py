"""Owner controls for website listings, homepage presentation, and support contacts."""

import re
from collections import Counter
from urllib.parse import quote
from hashlib import sha256
import unicodedata

from web_admin import website_operations, supply
from web_admin.answer_review import answer_questions, missed_searches
from web_admin.product_defaults import brand_for, SAFETY_OPTIONS
from web_admin.listing_review import (automatic_category, category_choices, subgroup_choices,
                                      public_text, placement, review)
from web_admin.pass_copy import session_risk
from web_admin.storefront_content import content_page, save_content
from flask import abort, flash, redirect, render_template, request, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from web_admin.storefront_auth import normalize_email
from web_admin.storefront_listings import (
    BRANDS, listing_asset, delivery_minutes, LISTING_FIELDS, PRODUCT_FIELDS, SETTINGS_KEY, SUPPORT_SETTINGS_KEY, ListingError, get_support_email,
    image_response, listings_by_product, lookup_product, prepare_image, unpublished_reason,
)


def register_website_routes(app, shop, login_required, owner_required, csrf_required, log_admin_action):

    db = app.db
    from .catalogue_dec18 import apply_catalogue_edits
    try:
        apply_catalogue_edits(db, shop)
    except Exception:
        app.logger.exception("December storefront copy update did not complete")

    def public_storefront_url():
        return app.config.get("STOREFRONT_EXTERNAL_URL") or app.config["STOREFRONT_MOUNT"]

    def product_record(product_id):
        product = lookup_product(db, shop, product_id)
        if product is None:
            abort(404)
        return product

    def with_description(product):
        source = db.products.find_one({"_id":product["_id"]}, {"description":1,"description_en":1}) or {}
        return {**source, **product}

    def listing_slug(name):
        base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        return re.sub("[^a-z0-9]+", "-", base.lower()).strip("-")[:75].rstrip("-") or "plan"

    def listing_editor(product, product_id, status=200, submitted=None, draft=None, checks=None):
        listing = db.storefront_listings.find_one({"_id": product["_id"]}, LISTING_FIELDS) or {}
        published = not unpublished_reason(product, listing)
        storefront_url = public_storefront_url()
        saved = submitted if submitted is not None else listing
        default_slug = listing_slug(saved.get("website_name") or product["name"])
        custom = db.website_copy.find_one({"_id": product["_id"]}) or {}
        source = with_description(product)
        effective = public_text(source, saved, custom)
        display_group, display_child = placement(source, saved)
        form_fields = dict(saved, manual_minutes=delivery_minutes(saved), website_subgroup=display_child)
        if saved.get("website_category") or display_group != automatic_category(product):
            form_fields["website_category"] = display_group
        suggestions = {"seo_slug": default_slug}
        for key in ("seo_title", "seo_description", "plan_details", "image_alt"):
            suggestions[key] = (public_text(source, {**saved, key:""}, custom) if saved.get(key) else effective)[key]
        suggestions["seo_brand"] = brand_for(effective["name"], saved.get("card_brand"))
        suggestions["copy"] = public_text(source, saved, {})["description"][:3000]
        suggestions["faq"] = public_text(source, saved, {"copy":custom.get("copy")})["faq"]
        if effective.get("safety_notice"):
            for field in ("copy", "seo_description", "plan_details", "faq"):
                suggestions.pop(field, None)
        return render_template("website_product.html", default_slug=default_slug, public_copy=draft or custom,
                               safety_options=SAFETY_OPTIONS, live_faq=effective["faq"], has_saved_faq=bool(custom.get("faq")),
                               suggestions=suggestions, safety=effective.get("safety_notice"),
                               seo_key=sha256(str(product_id).encode()).hexdigest()[:12], product=product, product_id=product_id, listing=listing,
                               automatic=automatic_category(product), categories=category_choices(db),
                               subgroups=subgroup_choices(db), checks=checks or review(db, source, saved, custom),
                               confirmation=checks and checks["confirmation"],
                               brands=BRANDS, fields=form_fields, reason=unpublished_reason(product, listing),
                               preview_url=f"{storefront_url}/product/{quote(product_id, safe='')}" if published else ""), status

    def search_centre(products, metadata, q, page):
        copies = {r["_id"]:r for r in db.website_copy.find({}, {"copy":1,"faq":1})}
        rows = []
        for product in products:
            listing = metadata.get(product["_id"], {})
            name = str(product.get("name") or "")
            group = " › ".join(filter(None, placement(product, listing)))
            custom = copies.get(product["_id"], {})
            item = public_text(product, listing, custom)
            automatic = not (custom.get("copy") or custom.get("faq") or any(listing.get(key) for key in
                ("seo_title", "seo_description", "image_alt", "plan_details", "seo_brand", "seo_slug")))
            reason = unpublished_reason(product, listing)
            published = not reason
            if published and listing.get("seo_hidden"):
                reason = "Excluded from search"
            rows.append(dict(name=item["name"], group=group, title=item["seo_title"], summary=item["seo_description"],
                             questions=answer_questions(item) if not reason else [],
                             brand=item["brand_name"], id=shop.public_api_product_id(product), reason=reason,
                             warnings=item["warnings"], published=published, automatic=automatic, details=bool(item["plan_details"]),
                             faq=bool(item["faq"]), safety=item.get("safety_notice"), missing_alt=not item["image_alt"]))
        eligible = [r for r in rows if not r["reason"]]
        titles = Counter(r["title"].casefold() for r in eligible)
        descriptions = Counter(r["summary"].casefold() for r in eligible if r["summary"])
        labels = {"answers": "Buyer questions", "quality": "Listing details", "all": "All products", "review": "Needs review", "duplicate": "Duplicate text",
                  "summary": "Generic description", "details": "Missing plan details",
                  "alt": "Missing image text", "safety": "Review activation safety", "faq": "Missing FAQs", "ready": "Checks passed", "excluded": "Excluded"}
        counts = Counter()
        for row in rows:
            issues = {}
            if not row["reason"]:
                if titles[row["title"].casefold()] > 1:
                    issues["duplicate"] = "Repeated title"
                if descriptions[row["summary"].casefold()] > 1:
                    issues["duplicate"] = "Repeated title and description" if "duplicate" in issues else "Repeated description"
                if row["questions"]:
                    issues["answers"] = "1 buyer question to check" if len(row["questions"]) == 1 else f'{len(row["questions"])} buyer questions to check'
                if row["warnings"]:
                    issues["quality"] = " ".join(row["warnings"])
                if row["safety"]:
                    issues["safety"] = labels["safety"]
                elif not row["summary"]:
                    issues["summary"] = labels["summary"]
                if not row["details"]:
                    issues["details"] = labels["details"]
                if not row["faq"]:
                    issues["faq"] = labels["faq"]
                if row["missing_alt"]:
                    issues["alt"] = labels["alt"]
            row["issues"] = issues
            row["state"] = "excluded" if row["reason"] else ("review" if issues else "ready")
            counts.update(["all", row["state"], *issues])
        check = request.args.get("check", "all")
        if check not in labels:
            check = "all"
        matches = [r for r in rows if check in ("all", r["state"]) or check in r["issues"]]
        matches = [r for r in matches if q.casefold() in " ".join(
            r[k] for k in ("name", "title", "group", "brand")).casefold()]
        selected, pages = shop.paginate(matches, page, shop.PAGE_SIZE)
        return render_template("website_seo.html", rows=selected, q=q, check=check, labels=labels,
                               missed=missed_searches(db, shop.utcnow()),
                               question_count=sum(len(r["questions"]) for r in eligible),
                               counts=counts, page=min(page, pages), pages=pages, total=len(matches),
                               public_url=public_storefront_url().rstrip("/"))

    alert_types = {
        "replacement": "Replacement requests and website support cases",
        "manual": "Paid orders waiting for manual delivery",
        "stock": "Paid orders waiting for stock or delivery review",
        "payment": "Payment proofs awaiting review",
        "refund": "Refund requests",
        "payout": "Stock manager payout requests",
    }

    def mail_preferences():
        return db.website_mail.find_one({"_id": "owner"}) or {
            "email": "support@stockmarkky.com", "topics": list(alert_types), "enabled": True}

    @app.post("/website/notifications")
    @login_required
    @owner_required
    @csrf_required
    def website_notifications():
        email = normalize_email(request.form.get("email", ""))
        topics = [key for key in alert_types if key in request.form.getlist("topic")]
        enabled = request.form.get("enabled") == "1"
        target = url_for("website_settings", _anchor="email-alerts")
        if not email or any(ch in email for ch in ",;:") or (enabled and not topics):
            flash("Enter a valid inbox and select at least one category when alerts are on.", "error")
            return redirect(target)
        settings = {"email": email, "topics": topics, "enabled": enabled,
                    "updated": shop.utcnow(), "test_requested": request.form.get("action") == "test"}
        settings["test_status"] = "Queued" if settings["test_requested"] else ""
        db.website_mail.update_one({"_id": "owner"}, {"$set": settings}, upsert=True)
        log_admin_action(db, "website_notifications", "Updated private email preferences")
        flash("Saved. A test email is queued for the saved inbox." if settings["test_requested"]
              else "Private email preferences saved.", "success")
        return redirect(target)

    @app.get("/website")
    @login_required
    @owner_required
    def website_settings():
        if request.args.get("view")=="supply":
            return supply.dashboard(db,shop)
        if request.args.get("view")=="operations":
            return website_operations.dashboard(db,shop)
        if request.args.get("view") == "content":
            return content_page(db, shop)
        q = request.args.get("q", "").strip()[:100]
        page = shop.int_arg("page", 1, minimum=1)
        audit = request.args.get("view") == "seo"
        projection = {**PRODUCT_FIELDS, "description": 1, "description_en": 1} if audit else PRODUCT_FIELDS
        products = list(db.products.find({}, projection))
        products.sort(key=lambda row: str(row.get("name", "")).casefold())
        metadata = listings_by_product(db, products)
        if audit:
            return search_centre(products, metadata, q, page)
        rows = []
        for product in products:
            listing = metadata.get(product["_id"], {})
            rows.append({
                "inventory_name": product.get("name", ""),
                "name": listing.get("website_name") or product.get("name", ""),
                "id": shop.public_api_product_id(product),
                "key": str(product["_id"]),
                "group": " › ".join(filter(None, placement(product, listing))),
                "manual_minutes": delivery_minutes(listing),
                "reason": unpublished_reason(product, listing),
                "image_version": listing.get("image_version", ""),
            })
        term = q.casefold()
        matching = [row for row in rows if term in f"{row['name']} {row['group']}".casefold()]
        page_rows, pages = shop.paginate(matching, page, shop.PAGE_SIZE)
        configuration = shop.get_setting(db, SETTINGS_KEY, {})
        if not isinstance(configuration, dict):
            configuration = {}
        return render_template("website_settings.html", configuration=configuration,
                               alerts=mail_preferences(), alert_types=alert_types,
                               mail_health=db.website_mail.find_one({"_id": "service"}) or {},
                               support_email=get_support_email(db, shop),
                               choices=[row for row in rows if not row["reason"]],
                               products=page_rows, page=page, total_pages=pages, q=q, total=len(matching),
                               public_url=public_storefront_url() + "/")

    @app.post("/website")
    @login_required
    @owner_required
    @csrf_required
    def website_settings_save():
        if "supply_action" in request.form:
            return supply.update(db,shop,log_admin_action)
        if "operation" in request.form:
            return website_operations.update(db,shop,log_admin_action)
        if request.form.get("content_action") == "copy":
            # Old editor tabs posted only half of the listing. Never overwrite newer changes.
            product_id = request.form.get("product", "")
            product_record(product_id)
            flash("The editor has changed. Reload the listing and use Save all changes. No edits were saved.", "warning")
            return redirect(url_for("website_product_form", product_id=product_id, _anchor="public-copy"))
        if "content_action" in request.form:
            return save_content(db, shop, log_admin_action)
        values = {}
        for key, limit, label in (("name", 48, "Store name"), ("headline", 72, "Homepage heading"), ("intro", 170, "Homepage description")):
            value = request.form.get(key, "").strip()
            if len(value) > limit:
                flash(f"{label} must be {limit} characters or fewer.", "error")
                return redirect(url_for("website_settings"))
            values[key] = value
        featured = request.form.get("featured_product_id", "").strip()
        if featured:
            product = lookup_product(db, shop, featured)
            if not product:
                flash("Choose a featured product that is visible on the website.", "error")
                return redirect(url_for("website_settings"))
            listing = db.storefront_listings.find_one({"_id": product["_id"]}, {"hidden": 1}) or {}
            if unpublished_reason(product, listing):
                flash("Choose a featured product that is visible on the website.", "error")
                return redirect(url_for("website_settings"))
            values["featured_product_key"] = str(product["_id"])
        shop.set_setting(db, SETTINGS_KEY, values)
        log_admin_action(db, "website_settings_updated", "Saved storefront homepage settings")
        flash("Website settings saved.", "success")
        return redirect(url_for("website_settings"))

    @app.post("/website/support")
    @login_required
    @owner_required
    @csrf_required
    def website_support_save():
        raw_email = request.form.get("email", "").strip()
        email = normalize_email(raw_email)
        if raw_email and not email:
            flash("Enter a valid support email address.", "error")
        else:
            settings = shop.get_setting(db, SUPPORT_SETTINGS_KEY, {})
            if not isinstance(settings, dict):
                settings = {}
            shop.set_setting(db, SUPPORT_SETTINGS_KEY, {**settings, "email": email or ""})
            log_admin_action(db, "website_support_updated", "Saved website support contacts")
            flash("Website support settings saved.", "success")
        return redirect(url_for("website_settings", _anchor="website-support"))

    @app.get("/website/products/<product_id>")
    @login_required
    @owner_required
    def website_product_form(product_id):
        return listing_editor(product_record(product_id), product_id)

    @app.template_global()
    def catalogue_prefill(key):
        return supply.prefill(db,key) if shop.is_owner_role() and key else {}

    @app.template_global()
    def manual_order_count():
        return db.orders.count_documents({"status": "manual_paid"}) if shop.is_owner_role() else 0

    @app.template_global()
    def stock_options(rows):
        if not shop.is_owner_role():
            return {}
        listings = listings_by_product(db, rows)
        return {key: dict(row, manual_minutes=delivery_minutes(row)) for key, row in listings.items()}

    def read_order_settings(product, fields):
        if "bulk_limit" in request.form:
            raw = request.form["bulk_limit"].strip()
            if raw and not re.fullmatch(r"[1-9][0-9]{0,4}", raw):
                raise ListingError("Enter a maximum from 1 to 99,999 or leave it blank.")
            fields.update(allow_bulk=request.form.get("allow_bulk") == "1", bulk_limit=int(raw or 0))
            if fields["allow_bulk"]:
                prefs = mail_preferences()
                if not prefs.get("enabled") or "manual" not in prefs.get("topics", []):
                    raise ListingError("Enable email alerts for paid manual orders before accepting larger orders.")
                source_product = db.products.find_one({"_id": product["_id"]}, {"min_order_quantity": 1}) or {}
                if fields["bulk_limit"] and fields["bulk_limit"] < shop.parse_positive_int(source_product.get("min_order_quantity"), 1, minimum=1):
                    raise ListingError("The maximum must be at least the minimum order quantity.")
        if "manual_hours" in request.form:
            raise ListingError("Reload the listing and enter delivery time in minutes.")
        if "manual_minutes" in request.form or "manual_enabled" in request.form:
            fields["manual_minutes"] = 0
            if request.form.get("manual_enabled") == "1":
                minutes = request.form.get("manual_minutes", "")
                if not (minutes.isascii() and minutes.isdigit() and len(minutes) <= 5 and 1 <= int(minutes) <= 43200):
                    raise ListingError("Enter a delivery estimate from 1 to 43,200 minutes.")
                fields["manual_minutes"] = int(minutes)

    def save_stock_options(product, product_id):
        key = {"_id": product["_id"]}
        current = db.storefront_listings.find_one(key, LISTING_FIELDS) or {}
        changes = {}
        saved = False
        try:
            if not {"manual_minutes", "bulk_limit"}.issubset(request.form):
                raise ListingError("Reload the page and try again. No settings changed.")
            read_order_settings(product, changes)
            if changes["manual_minutes"] or changes["allow_bulk"]:
                source = with_description(product)
                custom = db.website_copy.find_one(key) or {}
                if session_risk(source.get("description"), source.get("description_en"), current, custom):
                    raise ListingError("Check the activation safety warning before enabling manual delivery.")
        except ListingError as error:
            flash(str(error), "error")
        else:
            db.storefront_listings.update_one(key, {"$set": {**changes, "updated_at": shop.utcnow()},
                                                     "$unset": {"manual_hours": ""}}, upsert=True)
            log_admin_action(db, "product_delivery_settings_updated", product["name"])
            saved = True
            flash("Order settings saved for " + product["name"] + ".", "stock_saved")
        anchor = "stock-options" if saved else None
        if request.form.get("return_to") == "listing":
            return redirect(url_for("website_product_form", product_id=product_id, _anchor=anchor))
        return redirect(url_for("product_manage", name=product["name"], _anchor=anchor))

    @app.post("/website/products/<product_id>")
    @login_required
    @owner_required
    @csrf_required
    def website_product_save(product_id):
        product = product_record(product_id)
        if request.form.get("scope") == "stock":
            return save_stock_options(product, product_id)
        alt = request.form.get("image_alt", "").strip()
        fields = {"hidden": request.form.get("visible") != "1", "image_alt": alt}
        uploaded = request.files.get("image")
        remove = request.form.get("remove_image") == "1"
        draft = None
        if "copy" in request.form:
            draft = {"copy": request.form["copy"].strip(), "faq": [
                [request.form.get(f"q{i}", "").strip(), request.form.get(f"a{i}", "").strip()]
                for i in range(6)]}
        try:
            read_order_settings(product, fields)
            for key,limit in (("website_name",100),("family",80),("variant",60),("warranty",500)):
                if key in request.form:
                    fields[key] = " ".join(request.form[key].split())
                    if len(fields[key])>limit:
                        raise ListingError("Plan information exceeds the character limit.")
            if "seo_title" in request.form:
                fields["seo_hidden"] = request.form.get("seo_hidden") == "1"
                for key, limit in (("seo_title", 100), ("seo_description", 160), ("seo_brand", 48),
                                   ("seo_slug", 75), ("plan_details", 3000)):
                    value = request.form.get(key, "").strip()
                    fields[key] = value if key == "plan_details" else " ".join(value.split())
                    if len(value) > limit:
                        raise ListingError(f"{key.replace('_', ' ').title()} is limited to {limit} characters.")
                if fields["seo_slug"] and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", fields["seo_slug"]):
                    raise ListingError("Use lowercase letters, numbers and single hyphens in the URL.")
            if "website_category" in request.form:
                category = " ".join(request.form["website_category"].split())
                fields["website_category"] = category
                if len(category) > 48 or (category and not category.isprintable()):
                    raise ListingError("Use a category name of up to 48 printable characters.")
                if category:
                    fields["website_category"] = next(
                        (name for name in category_choices(db) if name.casefold() == category.casefold()), category)
            if "website_subgroup" in request.form:
                child = " ".join(request.form["website_subgroup"].split())
                if len(child) > 48 or (child and not child.isprintable()):
                    raise ListingError("Use a subgroup of up to 48 printable characters.")
                if child and child.casefold() == placement(product, fields)[0].casefold():
                    raise ListingError("Use a different name for the subgroup or leave it blank.")
                fields["website_subgroup"] = next((x for x in subgroup_choices(db) if x.casefold() == child.casefold()), child)
            if "card_brand" in request.form:
                brand = request.form["card_brand"]
                if brand not in BRANDS and brand not in ("", "custom"):
                    raise ListingError("Choose a supported logo.")
                colour = request.form.get("card_colour", "") if request.form.get("custom_colour") else ""
                if colour and not re.fullmatch(r"#[0-9a-fA-F]{6}", colour):
                    raise ListingError("Choose a valid card colour.")
                fields.update(card_brand=brand, card_colour=colour, use_art=request.form.get("use_art") == "1")
                logo = request.files.get("logo")
                if logo and logo.filename:
                    if request.form.get("remove_logo"):
                        raise ListingError("Choose to replace or remove the logo.")
                    asset = prepare_image(logo, edge=512)
                    fields.update(logo_data=asset["image_data"], logo_version=asset["image_version"], card_brand="custom")
                elif brand == "custom" and (request.form.get("remove_logo") or not db.storefront_listings.find_one(
                        {"_id": product["_id"], "logo_version": {"$exists": True}}, {"_id": 1})):
                    raise ListingError("Upload a custom logo or choose another logo.")
            if len(alt) > 160:
                raise ListingError("Image description must be 160 characters or fewer.")
            if uploaded and uploaded.filename:
                if remove:
                    raise ListingError("Choose to replace or remove the image.")
                fields.update(prepare_image(uploaded))
            previous = db.website_copy.find_one({"_id": product["_id"]}) or {}
            source = with_description(product)
            if draft is not None:
                if len(draft["copy"]) > 3000:
                    raise ListingError("Keep the public description within 3,000 characters.")
                for i, (question, answer) in enumerate(draft["faq"], 1):
                    if bool(question) != bool(answer) or len(question)>140 or len(answer)>650:
                        raise ListingError(f"FAQ {i} needs both a question and an answer. Clear both to remove it.")
                draft["faq"] = [pair for pair in draft["faq"] if pair[0]]
                if session_risk(draft["copy"], draft["faq"]):
                    raise ListingError("Remove requests for private session data from the description and FAQs.")
                for key, options in SAFETY_OPTIONS.items():
                    if key in request.form:
                        if request.form[key] not in options:
                            raise ListingError("Choose one of the listed safety FAQ options.")
                        draft[key] = request.form[key]
                if "faq_locked" in request.form and not request.form.get("discard_faq"):
                    draft["faq"] = previous.get("faq", [])
            effective = public_text(source, fields, draft or previous)
            if (fields.get("manual_minutes") or fields.get("allow_bulk")) and (effective.get("safety_notice") or session_risk(
                    source.get("description"), source.get("description_en"), fields, draft or previous)):
                raise ListingError("Review the safety warning before enabling manual delivery.")
            if effective.get("safety_notice") and draft is not None:
                if draft.get("faq") != previous.get("faq", []) and draft.get("faq"):
                    raise ListingError("This listing has a protected safety FAQ. Custom questions cannot be published.")
                if draft.get("copy") != previous.get("copy", "") and draft["copy"]:
                    raise ListingError("The safety notice replaces the public description. Review the source product first.")
        except ListingError as error:
            flash(str(error), "error")
            return listing_editor(product, product_id, 400, fields, draft)
        if not fields["hidden"] and not effective.get("safety_notice"):
            checks = review(db, source, fields, draft or previous)
            existing = db.storefront_listings.find_one({"_id": product["_id"]}, LISTING_FIELDS) or {}
            new_issues = set(checks["warnings"])
            if new_issues:
                new_issues.difference_update(review(db, source, existing, previous)["warnings"])
            if (new_issues or (existing.get("hidden") and checks["warnings"])) and request.form.get("reviewed") != checks["confirmation"]:
                flash("Review the SEO notes before saving. Reattach any selected image or logo.", "warning")
                return listing_editor(product, product_id, 200, fields, draft, checks)
        # Preserve the previously published path when the owner edits the
        # display name. Explicit URL edits and resets still take precedence.
        if "website_name" in fields and not fields.get("seo_slug"):
            old = db.storefront_listings.find_one({"_id": product["_id"]}, {"website_name": 1, "seo_slug": 1}) or {}
            before = old.get("website_name") or product["name"]
            after = fields["website_name"] or product["name"]
            if before != after and not old.get("seo_slug"):
                fields["seo_slug"] = listing_slug(before)
        update = {"$set": {**fields, "updated_at": shop.utcnow()}}
        if remove:
            update["$unset"] = dict.fromkeys(("image_data", "image_version", "image_width", "image_height"), "")
        if "manual_minutes" in fields:
            update.setdefault("$unset", {})["manual_hours"] = ""
        if request.form.get("remove_logo") and "card_brand" in fields:
            update.setdefault("$unset", {}).update(logo_data="", logo_version="")
        if fields.get("website_category") == "":
            del update["$set"]["website_category"]
            update.setdefault("$unset", {})["website_category"] = ""
        db.storefront_listings.update_one({"_id": product["_id"]}, update, upsert=True)
        if draft is not None and any(value != previous.get(k, [] if k == "faq" else "") for k, value in draft.items()):
            db.website_copy.update_one({"_id":product["_id"]}, {"$set":draft}, upsert=True)
        log_admin_action(db, "website_listing_updated", product["name"])
        if effective.get("safety_notice"):
            flash("Listing saved. Your chosen wording is saved. The safety notice remains public. Other saved questions are withheld.", "warning")
        else:
            flash("Website listing saved. Open the product page to check your changes.", "success")
        return redirect(url_for("website_product_form", product_id=product_id))

    @app.get("/website/products/<product_id>/image/<version>.webp")
    @login_required
    @owner_required
    def website_image_preview(product_id, version):
        product = product_record(product_id)
        return listing_asset(db, product["_id"], version, public=False)

    @app.errorhandler(RequestEntityTooLarge)
    def website_upload_too_large(error):
        if request.endpoint != "website_product_save":
            return error
        flash("Choose an image smaller than 5 MB.", "error")
        return redirect(url_for("website_product_form", **request.view_args))

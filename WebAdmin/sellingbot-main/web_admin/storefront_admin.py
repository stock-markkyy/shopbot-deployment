"""Owner controls for website listings, homepage presentation, and support contacts."""

from urllib.parse import quote

from flask import abort, flash, redirect, render_template, request, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from web_admin.storefront_auth import normalize_email
from web_admin.storefront_listings import (
    LISTING_FIELDS, PRODUCT_FIELDS, SETTINGS_KEY, SUPPORT_SETTINGS_KEY, ListingError, get_support_settings,
    image_response, listings_by_product, lookup_product, normalize_whatsapp_number, prepare_image, unpublished_reason,
)


def register_website_routes(app, shop, login_required, owner_required, csrf_required, log_admin_action):
    db = app.db

    def product_record(product_id):
        product = lookup_product(db, shop, product_id)
        if product is None:
            abort(404)
        return product

    def listing_editor(product, product_id, status=200, submitted=None):
        listing = db.storefront_listings.find_one({"_id": product["_id"]}, LISTING_FIELDS) or {}
        published = not unpublished_reason(product, listing)
        storefront_url = app.config.get("STOREFRONT_MOUNT", "/shop")
        saved = submitted if submitted is not None else listing
        return render_template("website_product.html", product=product, product_id=product_id, listing=listing,
                               fields=saved, reason=unpublished_reason(product, listing),
                               preview_url=f"{storefront_url}/product/{quote(product_id, safe='')}" if published else ""), status

    @app.get("/website")
    @login_required
    @owner_required
    def website_settings():
        q = request.args.get("q", "").strip()[:100]
        page = shop.int_arg("page", 1, minimum=1)
        products = list(db.products.find({}, PRODUCT_FIELDS))
        products.sort(key=lambda row: str(row.get("name", "")).casefold())
        metadata = listings_by_product(db, products)
        rows = []
        for product in products:
            listing = metadata.get(product["_id"], {})
            rows.append({
                "name": product.get("name", ""),
                "id": shop.public_api_product_id(product),
                "key": str(product["_id"]),
                "group": product.get("shop_group", ""),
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
                               support=get_support_settings(db, shop),
                               choices=[row for row in rows if not row["reason"]],
                               products=page_rows, page=page, total_pages=pages, q=q, total=len(matching),
                               public_url=app.config.get("STOREFRONT_MOUNT", "/shop") + "/")

    @app.post("/website")
    @login_required
    @owner_required
    @csrf_required
    def website_settings_save():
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
        raw_number = request.form.get("whatsapp", "").strip()
        email = normalize_email(raw_email)
        number = normalize_whatsapp_number(raw_number)
        if raw_email and not email:
            flash("Enter a valid support email address.", "error")
        elif raw_number and not number:
            flash("Enter a WhatsApp number with its country code.", "error")
        else:
            shop.set_setting(db, SUPPORT_SETTINGS_KEY, {"email": email or "", "whatsapp": number})
            log_admin_action(db, "website_support_updated", "Saved website support contacts")
            flash("Website support settings saved.", "success")
        return redirect(url_for("website_settings", _anchor="website-support"))

    @app.get("/website/products/<product_id>")
    @login_required
    @owner_required
    def website_product_form(product_id):
        return listing_editor(product_record(product_id), product_id)

    @app.post("/website/products/<product_id>")
    @login_required
    @owner_required
    @csrf_required
    def website_product_save(product_id):
        product = product_record(product_id)
        alt = request.form.get("image_alt", "").strip()
        fields = {"hidden": request.form.get("visible") != "1", "image_alt": alt}
        uploaded = request.files.get("image")
        remove = request.form.get("remove_image") == "1"
        try:
            if len(alt) > 160:
                raise ListingError("Image description must be 160 characters or fewer.")
            if uploaded and uploaded.filename:
                if remove:
                    raise ListingError("Choose to replace or remove the image.")
                fields.update(prepare_image(uploaded))
        except ListingError as error:
            flash(str(error), "error")
            return listing_editor(product, product_id, 400, fields)
        update = {"$set": {**fields, "updated_at": shop.utcnow()}}
        if remove:
            update["$unset"] = dict.fromkeys(("image_data", "image_version", "image_width", "image_height"), "")
        db.storefront_listings.update_one({"_id": product["_id"]}, update, upsert=True)
        log_admin_action(db, "website_listing_updated", product["name"])
        flash("Website listing saved.", "success")
        return redirect(url_for("website_product_form", product_id=product_id))

    @app.get("/website/products/<product_id>/image/<version>.webp")
    @login_required
    @owner_required
    def website_image_preview(product_id, version):
        product = product_record(product_id)
        row = db.storefront_listings.find_one({"_id": product["_id"], "image_version": version},
                                             {"image_version": 1, "image_data": 1})
        if not row or not row.get("image_data"):
            abort(404)
        return image_response(row, public=False)

    @app.errorhandler(RequestEntityTooLarge)
    def website_upload_too_large(error):
        if request.endpoint != "website_product_save":
            return error
        flash("Choose an image smaller than 5 MB.", "error")
        return redirect(url_for("website_product_form", **request.view_args))

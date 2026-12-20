"""Public page data for the Next.js storefront. Include only fields shown in the UI."""

from flask import get_flashed_messages, jsonify, request
from .product_defaults import apply_defaults

PRODUCT = ("safety_notice", "manual_minutes", "ngn","family","variant","choices","warranty",
    "public_path", "category_path", "subgroup", "subgroup_path", "brand_path", "brand_name", "seo_title", "seo_description", "seo_hidden", "plan_details",
    "card_brand", "logo_url", "card_colour",
    "id", "name", "group", "term", "kind", "image_url", "image_alt", "image_width",
    "image_height", "nord_art", "description", "supplier", "price", "guest_price", "min", "max", "available",
)
ORDER = ("manual_minutes", "order_id", "product_name", "quantity", "amount_usdt", "amount_inr", "status", "delivery_revoked")
PAYMENT = ("ref_id", "status", "load_amount", "expected_usdt", "web_pay_amount", "web_reference", "web_last_hash")
GUEST = ("manual_minutes", "guest_product_id", "guest_product_name", "guest_quantity", "guest_email")
METHOD = ("id", "label", "unit", "kind")
INSTRUCTIONS = ("destination", "network_label", "instructions")

PAGE_FIELDS = {
    "finder": ("budget","saved","estimate_rate","maintenance"),
    "supplier": ("supplier","offers","countries"),
    "nigeria": ("guides", "brand", "region_path", "maintenance", "estimate_rate"),
    "library": ("compare","options","alerts","cases"),
    "guides": ("article", "guides", "brands"),
    "collection": ("collection", "collection_path", "kind", "maintenance"),
    "index": ("count", "maintenance", "brands", "support_email"),
    "catalogue": ("subgroups", "subgroup", "query", "count", "selected", "in_stock", "sold_out", "sort", "filtered", "maintenance"),
    "product": ("maintenance","guide_path","faq","reviews","variants","saved","waiting"),
    "cart": ("maintenance",),
    "about": ("telegram_url", "email_url", "support_email"),
    "help": ("telegram_url", "email_url", "support_email"),
    "login": ("countries","signup", "reset", "code_signin", "ready", "password_ready", "has_challenge", "checkout_product"),
    "set_password": (),
    "dashboard": ("now_ts", "ready", "checkout_product"),
    "profile": ("countries",),
    "wallet": ("ready", "now_ts", "checkout_product"),
    "deposit": ("minimum", "form_id"),
    "deposit_detail": ("checkout_product", "seconds_left", "expired", "korapay_ready", "korapay_checkout_url"),
    "guest_access": ("ref_id", "has_challenge"),
    "guest_order": ("account_order","seconds_left","can_review","purchase","care","korapay_ready","korapay_checkout_url"),
    "checkout": ("ticket", "guest_ticket", "maintenance", "initial_quantity", "cart_quantity"),
    "orders": ("page", "total_pages", "q", "status", "order_filters"),
    "order_detail": ("can_review","purchase","care"),
    "error": ("code",),
}


def select(row, fields):
    public = {key: row[key] for key in fields if key in row}
    if "manual_minutes" in public:
        public["delivery_minutes"] = public.pop("manual_minutes")
    if public.get("status") == "manual_paid":
        public["status"] = "paid"
    return public


def page_response(view, context, data, *, category_kind, display_date):
    if view not in PAGE_FIELDS:
        raise ValueError(f"Unsupported storefront view: {view}")
    result = select(data, PAGE_FIELDS[view])

    if "variants" in result:
        result["variants"] = [select(variant, variant.keys()) for variant in result["variants"]]

    def product(row):
        if row is None:
            return None
        item = select(row, PRODUCT)
        if item.get("delivery_minutes"):
            item["available"] = True
        if view == "product" and row is data.get("product"):
            item["preview_image"] = row.get("preview_image")
            result["faq"] = apply_defaults(item, data.get("faq"), row.get("source_description"), data.get("safety_choices"))
        else:
            for field in ("seo_title","seo_description","plan_details","description"):
                item.pop(field, None)
        return item

    def dated(row, fields):
        if row.get("manual_hours") and "manual_minutes" not in row:
            row = {**row, "manual_minutes": row["manual_hours"] * 60}
        return {**select(row, fields), "date": display_date(row.get("created_at"))}

    def payment(row, fields=PAYMENT, method_fields=METHOD):
        return {**dated(row, fields), "web_method": select(row.get("web_method") or {}, method_fields)}

    for key in ("product", "featured"):
        if key in data:
            result[key] = product(data[key])
    for key in ("products", "related", "recent"):
        if key in data:
            result[key] = [product(row) for row in data[key]]
    if "groups" in data:
        result["groups"] = [{"name": name, "count": total, "kind": category_kind(name), "path": data.get("category_paths", {}).get(name)}
                            for name, total in data["groups"].items()]
    if "homepage" in data:
        result["homepage"] = select(data["homepage"], ("headline", "intro"))
    if "cart_items" in data:
        result["cart_items"] = [{**select(row, ("id", "quantity", "available", "resume")), "product": product(row["product"])}
                                for row in data["cart_items"]]
    for key in ("orders", "recent_orders"):
        if key in data:
            result[key] = [dated(row, ORDER) for row in data[key]]
    for key in ("activity", "recent_deposits"):
        if key in data:
            result[key] = [payment(row, ("ref_id", "load_amount", "status", "web_pay_before")) for row in data[key]]
    if "transactions" in data:
        result["transactions"] = [dated(row, ("label", "amount", "credit", "balance"))
                                  for row in data["transactions"]]
    for key in ("methods", "guest_methods"):
        if key in data:
            result[key] = [select(row, METHOD) for row in data[key]]
    if "row" in data:
        row = data["row"]
        guest_order = view == "guest_order"
        receipt_sent = bool(row.get("guest_receipt_sent_at"))
        show_instructions = row.get("status") == "web_payment_open" and (not guest_order or (receipt_sent and data["seconds_left"] > 0))
        result["row"] = payment(row, PAYMENT + (GUEST if guest_order else ()),
                                METHOD + INSTRUCTIONS if show_instructions else METHOD)
        if guest_order:
            result["row"]["guest_receipt_sent"] = receipt_sent
    if "order" in data:
        row = data["order"] or {}
        result["order"] = dated(row, ORDER)
        if view == "order_detail":
            error = row.get("api_error_response")
            result["order"]["error_message"] = error.get("message") if isinstance(error, dict) else None
    if "items" in data:
        result["items"] = [str(item) for item in data["items"]]

    common = select(context, ("reference_date","country","ngn","ga", "trust", "shop_name", "bot_url", "csrf_token", "cart_count", "password_min", "password_max"))
    account, wallet = context["account"], context["wallet"]
    common["account"] = ({"email": account["_id"], "name": account.get("name") or "",
                          "username": account.get("shop_handle", ""),
                          "photo": "/images/me/avatar/" + account["avatar_version"] + ".webp" if account.get("avatar_version") else "",
                          "linked": bool(account.get("telegram_user_id")),
                          "email_wallet": bool(account.get("web_wallet_id")),
                          "activating": bool(account.get("web_wallet_pending"))} if account else None)
    if account and view == "profile":
        common["account"].update(country_request=account.get("country_request"),country_request_id=account.get("country_request_id"))
    common["wallet"] = {"wallet_usdt": wallet.get("wallet_usdt") or 0} if wallet else None
    common["endpoint"] = request.endpoint
    common["messages"] = [str(message) for message in get_flashed_messages()]
    return jsonify(view=view, context=common, data=result)

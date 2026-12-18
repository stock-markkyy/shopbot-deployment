"""Use the same derived search text for previews, pre-publication checks and audits."""
from hashlib import sha256
from .product_copy import AI_NAMES, hierarchy, quality_flags
from .product_defaults import apply_defaults, brand_for
from .storefront_listings import PRODUCT_FIELDS, LISTING_FIELDS, listings_by_product, unpublished_reason


def category_choices(db):
    from .storefront import PRODUCT_CATEGORIES
    names = set(PRODUCT_CATEGORIES.values())
    for name in db.storefront_listings.distinct("website_category") + db.products.distinct("shop_group"):
        if isinstance(name, str) and name.strip() and len(name) <= 48:
            names.add(name.strip())
    return sorted(names, key=str.casefold)


def subgroup_choices(db):
    return sorted(set(AI_NAMES).union(x for x in db.storefront_listings.distinct("website_subgroup") if x), key=str.casefold)


def automatic_category(product):
    from .storefront import PRODUCT_CATEGORIES, _product_kind
    return str(product.get("shop_group") or "").strip() or PRODUCT_CATEGORIES[_product_kind(product["name"])]


def placement(product, listing):
    return hierarchy(product["name"], listing.get("website_category") or automatic_category(product),
                     listing.get("website_subgroup"))


def public_text(product, listing, custom):
    from .storefront import _plan_term
    name = listing.get("website_name") or product["name"]
    group, subgroup = placement(product, listing)
    source = product.get("description_en") or product.get("description") or ""
    item = dict(name=name, term=_plan_term(name), group=group, subgroup=subgroup,
                brand_name=listing.get("seo_brand") or brand_for(name, listing.get("card_brand")),
                description=custom.get("copy") or source)
    for key in ("seo_title", "seo_description", "image_alt", "plan_details", "variant", "warranty"):
        item[key] = listing.get(key) or ""
    item["faq"] = apply_defaults(item, custom.get("faq"), source, custom)
    item["warnings"] = quality_flags(item, custom.get("copy") or source, listing)
    return item


def review(db, product, listing=None, custom=None):
    key = product.get("_id")
    if listing is None:
        listing = (db.storefront_listings.find_one({"_id": key}, LISTING_FIELDS) or {}) if key else {}
    if custom is None:
        custom = (db.website_copy.find_one({"_id": key}) or {}) if key else {}
    item = public_text(product, listing, custom)
    issues = item["warnings"]
    if not listing.get("seo_hidden") and not listing.get("hidden"):
        rows = list(db.products.find({"_id": {"$ne": key}}, {**PRODUCT_FIELDS, "description": 1, "description_en": 1}))
        metadata = listings_by_product(db, rows)
        copies = {r["_id"]:r for r in db.website_copy.find({}, {"copy":1, "faq":1})}
        for row in rows:
            other = metadata.get(row["_id"], {})
            if unpublished_reason(row, other) or other.get("seo_hidden"):
                continue
            text = public_text(row, other, copies.get(row["_id"], {}))
            for field, label in (("seo_title", "search title"), ("seo_description", "search description")):
                if item[field] and item[field].casefold() == text[field].casefold():
                    message = f"Another product uses this {label}. Make it specific to this plan."
                    if message not in issues:
                        issues.append(message)
    item["confirmation"] = sha256(repr(item).encode()).hexdigest()
    return item

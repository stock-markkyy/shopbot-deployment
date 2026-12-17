"""One live guide per public product, with stable links and optional editorial overrides."""
import hashlib
import re

from .pass_copy import session_risk
from .product_defaults import ADVICE, apply_defaults, shorten


def guide_slug(db_key):
    return "plan-" + hashlib.sha256(str(db_key).encode()).hexdigest()[:20]


def is_product_guide(slug):
    return bool(re.fullmatch(r"plan-[a-f0-9]{20}", slug))


def make_guide(product, custom):
    """Build from public facts only. Never republish raw descriptions or activation steps."""
    item = dict(product)
    source = item.get("source_description", item.get("description"))
    item["description"] = custom.get("copy") or source or ""
    if item.get("seo_hidden") or session_risk(item):
        return None
    apply_defaults(item, custom.get("faq"), source)
    if item.get("safety_notice"):
        return None
    name = shorten(item["name"], 90)
    group = item["group"]
    variant = item.get("variant")
    term = item.get("term")
    title = shorten(name + (f" · {variant}" if variant and variant.lower() not in name.lower() else ""), 94)
    intro = f"Considering {title}? Check the {group} listing on Stock Markky for the current price and available quantity."
    advice = ADVICE.get((item.get("brand_name") or "").casefold()) or ADVICE.get(
        group.casefold(), "Confirm the supported region, device requirements and activation method before paying.")
    sections = []
    if term:
        sections.append(("When does the plan start?",
                         f"The listed duration is {term}. Ask whether the clock starts at purchase, delivery or activation. "
                         "If you already have a subscription, check whether the new term can be added to it."))
    if variant:
        sections.append(("Choosing the right option", f"Select {variant} on the product page. Compare the plan name and price in your order summary before paying."))
    if item.get("eligibility"):
        advice += " This trial requires an account with no current or previous plan. Check the eligible regions and redeem within seven days of purchase."
    sections.append(("What to check before you order", advice))
    warranty = item.get("warranty")
    if warranty:
        sections.append(("What the warranty covers", f"The listing states “{shorten(warranty, 300)}”. Check which issues qualify and when you need to report them."))
    minimum, maximum = item.get("min", 1), item.get("max", 100)
    if minimum > 1 or maximum != 100:
        limits = f"Each order requires {minimum} units." if minimum == maximum else f"The minimum order is {minimum} and the per-order limit is {maximum}."
        sections.append(("How many can I order?", limits + " The available stock may be lower. Check the quantity picker before checkout."))
    sections.append(("Finding your purchase", f"Look for {name} in Orders after delivery. For guest purchases, use the private receipt link sent to your checkout email. If you need help, provide your order reference and keep passwords and session data private."))
    return dict(title=title + " buying guide", intro=shorten(intro, 300), sections=sections,
                published=True, automatic=True, product_path=item.get("public_path"))


def product_guides(db, products, article=None):
    selected = {guide_slug(p["db_key"]): p for p in products if not p.get("seo_hidden")}
    if article is not None:
        selected = {article: selected[article]} if article in selected else {}
    if not selected:
        return {}
    ids = [p["db_key"] for p in selected.values()]
    copies = {r["_id"]: r for r in db.website_copy.find({"_id": {"$in": ids}}, {"copy": 1, "faq": 1})}
    result = {}
    for slug, product in selected.items():
        guide = make_guide(product, copies.get(product["db_key"], {}))
        if guide:
            result[slug] = guide
    return result

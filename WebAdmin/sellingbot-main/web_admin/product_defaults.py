"""Derive public text from listing fields only. Never store computed copy as an override."""
import re
from markupsafe import Markup
from .product_copy import format_supplier
from .pass_copy import prepare_pass, session_risk
from .storefront_listings import BRANDS

ADVICE = {
    "telegram": "Check the gift duration and recipient before activation. A Premium gift does not require sharing your password or login code.",
    "surfshark": "Confirm the device allowance, supported platforms and warranty terms for this Surfshark plan.",
    "chatgpt": "Confirm the ChatGPT tier, account requirements and renewal terms. Never share private session data or verification codes.",
    "spotify": "Check whether you can keep your playlists and whether your Spotify account region is supported.",
    "nordvpn": "Check that NordVPN supports each device you use and confirm the simultaneous connection limit.",
    "youtube": "Check your Google account region and trial history. Compare music, downloads and background play for the listed YouTube tier.",
    "lovable": "Confirm how Lovable credits reset and who keeps access to your projects when the term ends.",
    "capcut": "Check the CapCut device limit, AI credits and whether you can export your projects before access ends.",
    "canva": "Check whether you need a team invitation and how to save your Canva designs before leaving the team.",
    "netflix": "Check household rules, supported regions, video quality and how many screens can stream at once.",
    "gaming": "Match the game or code to your console, store region and account before redeeming.",
    "productivity": "Confirm the number of users, file storage limit and whether you can use your current workspace.",
    "ai tools": "Compare usage limits and model access. Check when any included credits reset.",
    "streaming": "Check your account region, supported devices and simultaneous streams.",
    "vpn & privacy": "Check which operating systems and how many simultaneous connections the plan supports.",
    "design & editing": "Confirm export formats, resolution limits and who retains access to your projects.",
}


def brand_for(name, card=""):
    if card in BRANDS:
        return BRANDS[card]
    text = re.sub(r"(?i)\b(chat|nord)[ -]+(gpt|vpn)\b", r"\1\2", name)
    return next((b for b in BRANDS.values() if re.search(r"\b"+re.escape(b)+r"\b", text, re.I)), "")


def shorten(text, limit):
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit-1].rsplit(" ", 1)[0].rstrip(" ,.-") + "…"


SAFETY_OPTIONS = {
    "safety_question": {
        "default": "Is it safe to share session data?",
        "activation": "What if activation asks for my session data?",
        "privacy": "How can I protect my account during activation?",
    },
    "safety_answer": {
        "default": "Never share your session data. It can give someone access to your account. Contact support before proceeding.",
        "short": "Keep session data private. Sharing it can give others account access. Stop and contact support.",
        "support": "Never paste session data into another site or send it to anyone. Someone could use it to access your account. Ask support for a different activation method.",
    },
}


def apply_defaults(item, faq=None, source_description="", safety_choices=None):
    """Populate a public product or admin preview and return its effective FAQs."""
    item["description"] = Markup(str(item.get("description") or "")).striptags()
    original = item["description"]
    # Custom public copy cannot suppress a safety notice in the underlying listing.
    if session_risk(source_description, faq):
        item["safety_notice"] = True
    prepare_pass(item)
    name = item["name"]
    term = item.get("term") or ""
    title = re.sub(r"\b(\d{1,3})\s*(?:months?|weeks?|years?|days?|m|mo|mos|d|w|wk|wks|y|yr|yrs)\b",
                   lambda m: term if term.startswith(m[1] + " ") else m[0], name, count=1, flags=re.I)
    title = re.sub(r"\bchat[ -]?gpt\b", "ChatGPT", title, flags=re.I)
    variant = item.get("variant")
    if variant and variant.casefold() not in title.casefold():
        title += " · " + variant
    item["seo_title"] = item.get("seo_title") or shorten(title, 100)
    item["image_alt"] = item.get("image_alt") or shorten(name, 160)
    if item.get("safety_notice"):
        choices = safety_choices or {}
        question, answer = (options.get(str(choices.get(key)), options["default"])
                            for key, options in SAFETY_OPTIONS.items())
        item["plan_details"] = answer
        return [[question, answer]]
    reviewed = original != item["description"]
    if source_description and original and not reviewed and not (safety_choices or {}).get("copy"):
        item["description"] = format_supplier(source_description)
    group = item["group"]
    advice = ADVICE.get((item.get("brand_name") or "").casefold()) or ADVICE.get(
        group.casefold(), "Confirm the activation method, regional restrictions and renewal terms with support before paying.")
    warranty = item.get("warranty")
    facts = []
    if term:
        facts.append("Listed duration · " + term)
    if variant:
        facts.append("Option · " + variant)
    if warranty:
        facts.append("Warranty · " + warranty)
    item["plan_details"] = item.get("plan_details") or "\n".join([*facts, advice])
    description = item["description"]
    item["description"] = description or f"{title} is a digital product in {group}. Check the current price and stock before ordering."
    if not item.get("seo_description"):
        # Keep links, activation steps and login instructions out of automatic snippets.
        if len(description) < 30 or re.search(r"(?i)https?:|www\.|@|password|session|log[ -]?in|token|\bcode\b|paste", description):
            description = advice
        prefix = "" if reviewed or description.casefold().startswith(title.casefold()) else title + ". "
        item["seo_description"] = shorten(prefix + description, 160)
    if faq:
        return faq
    label = shorten(name, 82)
    pairs = []
    if term:
        pairs.append([f"How long does {label} last?", f"The listed term is {term}. Check when the term starts before you activate it."])
    if item.get("eligibility"):
        pairs.append(["Can I redeem this YouTube trial with a previous subscription?",
                      "This offer requires an account with no current or previous plan. Check the eligible regions above and redeem within seven days of purchase."])
    elif reviewed:
        pairs.append([f"What does {label} include?", item["description"]])
    pairs.append([f"What should I check before buying {label}?", advice])
    if warranty:
        pairs.append(["What warranty is listed?", shorten(warranty, 500) + ". Check the plan details for any exclusions."])
    pairs.append([f"Where will I find {label} after delivery?",
                  "Sign in and open Orders. If you checked out as a guest, use the private receipt link sent to your checkout email."])
    return pairs

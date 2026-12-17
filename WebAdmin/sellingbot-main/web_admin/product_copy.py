"""Deterministic storefront copy and category hierarchy. No external service or invented terms."""
import re
from markupsafe import Markup

AI_NAMES = ("ChatGPT", "Lovable", "Claude", "Gemini", "Perplexity")
UNSAFE = re.compile(r"(?i)/api/auth/session|\b(?:password|token|secret|otp|api[ _-]?key)\s*[:=]\s*\S|\S+@\S+\.\S+")
DURATION = re.compile(r"(?i)(?!\d+m\s+(?:credits?|tokens?|views?|followers?)\b)\b(\d{1,3})[ -]*(months?|mos?|m|weeks?|wks?|w|years?|yrs?|y|days?|d)\b")
UNITS = dict(m="month", w="week", y="year", d="day")


def hierarchy(name, category, subgroup=None):
    """Missing subgroup enables defaults. An explicit empty value opts out."""
    normalize = lambda text: re.sub(r"[ -]", "", text.casefold())
    legacy = next((x for x in AI_NAMES if normalize(category) == normalize(x)), "")
    if legacy and subgroup is None:
        return "AI Tools", legacy
    if category == "Other Products" and re.search(r"(?i)\bchat[ -]?gpt\b", name):
        category = "AI Tools"
    if normalize(category) == "aitools":
        category = "AI Tools"
        if subgroup is None:
            text = re.sub(r"(?i)chat[ -]+gpt", "ChatGPT", name)
            subgroup = next((x for x in AI_NAMES if re.search(r"\b" + x + r"\b", text, re.I)), "")
    return category, subgroup or ""


def duration(match):
    n = int(match[1])
    return f"{n} {UNITS[match[2][0].lower()]}" + ("s" if n != 1 else "")


def customer_sentence(line):
    """Expand only self-contained facts. Keep qualifications attached to the source."""
    fact = line.rstrip(".").strip()
    exact = {
        "activation link": "Use the activation link to set up your plan.",
        "no renewal": "This plan does not renew.",
        "no auto renewal": "This plan does not renew automatically.",
        "no automatic renewal": "This plan does not renew automatically.",
        "instant delivery": "Delivery is instant.",
        "no warranty": "This plan has no warranty.",
        "new users only": "This offer is only for new users.",
        "payment method required": "A payment method is required.",
    }
    if fact.casefold() in exact:
        return exact[fact.casefold()]
    if re.fullmatch(r"\d+ (?:days?|weeks?|months?|years?)", fact):
        return f"Access lasts {fact}."
    if re.fullmatch(r"\d+ devices?", fact):
        return f"Use the plan on {fact}."
    if re.fullmatch(r"[\d,]+ (?:AI )?credits?", fact, re.I):
        return f"The plan includes {fact}."
    coverage = re.fullmatch(r"(\d+ (?:days?|weeks?|months?|years?)) warranty", fact)
    if coverage:
        return f"The warranty lasts {coverage[1]}."
    return line


def format_supplier(value):
    """Normalize common supplier shorthand without dropping restrictions or changing codes."""
    text = re.sub(r"(?i)<(?:br\s*/?|/p|/li)>", "\n", str(value or ""))
    text = "\n".join(Markup(line).striptags() for line in text.splitlines())
    lines = []
    for raw in re.split(r"\n+|\s+[|•–—-]\s+|[•✔✅📌🔹📄]", text):
        line = " ".join(raw.strip(" *•\t").split())
        if not line or not re.search(r"\w", line):
            continue
        if not re.search(r"https?://|www\.|@", line, re.I):
            line = DURATION.sub(duration, line)
            for pattern, wording in (
                (r"chat[ -]?gpt", "ChatGPT"), (r"nord[ -]?vpn", "NordVPN"), (r"youtube", "YouTube"),
                (r"capcut", "CapCut"), (r"spotify", "Spotify"), (r"acc(?:t)?", "account"),
                (r"no renew(?:al)?", "No renewal"), (r"auto renew", "Automatic renewal"),
                (r"inst(?:ant)? delivery", "Instant delivery"), (r"full warranty", "Full warranty"),
                (r"activation link", "Activation link"), (r"warranty", "warranty"),
                (r"devices?", None), (r"credits?", None)):
                line = re.sub(r"\b(?:" + pattern + r")\b", wording or (lambda m: m[0].lower()), line, flags=re.I)
            line = customer_sentence(line)
            line = line[:1].upper() + line[1:]
            if line[-1] not in ".?!:…":
                line += "."
        if line not in lines:
            lines.append(line)
    return "\n".join(lines)


def quality_flags(item, source, listing):
    issues = []
    if not source.strip():
        issues.append("Add a description explaining what the buyer receives.")
    elif len(source.strip()) < 24:
        issues.append("The description is very short. Include a benefit or a restriction.")
    if not item.get("term") and re.search(r"(?i)\b(plan|monthly|subscription|premium|annual)\b", item["name"]) and not DURATION.search(source):
        issues.append("Confirm the plan duration in the product name or description.")
    if item.get("safety_notice"):
        issues.append("Review account safety. Activation must keep session data private.")
    if item.get("group") == "Other Products":
        issues.append("Choose a more specific category if one fits.")
    term = item.get("term")
    for label, text in (("description", source), ("search title", listing.get("seo_title")),
                        ("search description", listing.get("seo_description")), ("variant", listing.get("variant"))):
        if not text or not term:
            continue
        for fragment in re.split(r"[.!?\n|•]|\s+-\s+", text):
            if re.search(r"warranty|guarantee|redeem|refund|replacement|support|delivery|within|hold", fragment, re.I):
                continue
            other = next((duration(m) for m in DURATION.finditer(fragment) if duration(m) != term), None)
            if other:
                issues.append(f"Check the duration. The name says {term} and the {label} mentions {other}.")
                break
    if listing.get("variant") and not listing.get("family"):
        issues.append("This variant has no plan group. Add one to show linked options.")
    if listing.get("seo_description") and len(listing["seo_description"]) < 40:
        issues.append("The search description is short. Add a useful plan detail.")
    return issues

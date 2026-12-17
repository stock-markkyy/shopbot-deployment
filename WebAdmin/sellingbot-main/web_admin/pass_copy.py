"""Editorial copy for reviewed listings, kept separate from inventory and seller data."""
import re

# Match the complete wording so a change in terms or new admin copy takes effect
# immediately. Ignore decorative symbols and layout in imported descriptions.
def words(value):
    return " ".join(re.findall(r"\w+", value.casefold()))


REGIONS = "PL IN BE AR ID CA DK IT MX FR AE NL ZA BR TR US SE AU DE GB ES CH HK"
REVIEWED = {
    ("spotify 1m ready account", "spotify 1 month readymade account 1 week hold warranty"): (
        "A ready-made Spotify account with one month of access.",
        "1 week", "This is a separate account. The seller provides a one-week hold warranty."),
    ("youtube premium lite 3 months", "activation link instant delivery check description payment method required "
     "for activation redeem page https www youtube com redeem trial only works on accounts with no previous active "
     "plans full warranty after activation 3 months must be redeemed within 7 days of purchase list of allowed "
     f"countries {REGIONS.lower()} region of gmail should be same as eligible country delivered automatically after payment"): (
        "A three-month YouTube Premium Lite trial for eligible accounts. Redeem within seven days of purchase.",
        "3 months", "You need a payment method and a Google account with no current or previous plan. "
        "Your Google account region must match an eligible country. The warranty starts after activation.\n"
        "Eligible regions — " + ", ".join(REGIONS.split()) + "."),
    ("nordvpn basic 3m", "nordvpn 3 month activation link 1 week hold warranty"): (
        "Activate NordVPN Basic with a digital link for three months of access.",
        "1 week", "The seller provides a one-week hold warranty for the activation link."),
    ("capcut pro team 1m 1200 credits", "capcut pro 1 month team plan 1200 ai credits full date no renew full "
     "warranty format mail password capcut login limit 1 mobile 1 laptop only no warranty or support if login "
     "restrictions or maximum limit issue occur due to excessive device logins or wrong login tries"): (
        "A one-month CapCut Pro Team plan with 1,200 AI credits for one mobile device and one laptop.",
        "1 month", "This plan does not renew. Delivery includes an email address and password. "
        "The seller excludes warranty and support for lockouts caused by extra devices or incorrect sign-in attempts."),
    ("lovable lite links", "lovable ai 300 credits accounts for 12 months 5 day s hold warranty"): (
        "Lovable Lite includes 300 AI credits and 12 months of access.",
        "5 days", "The seller provides a five-day hold warranty. Confirm when the credit allowance resets before buying."),
}


def session_risk(*texts):
    return any("/api/auth/session" in str(text or "").casefold() for text in texts)


def prepare_pass(item):
    fields = ("description", "plan_details", "seo_description")
    if item.get("safety_notice") or session_risk(*(item.get(key) for key in fields)):
        item.update(description=f"{item['name']} uses an activation process that requests private session data.",
                    plan_details="Never share your session data. It can give someone access to your account. "
                                 "Contact support before proceeding.", seo_description="", safety_notice=True)
        return
    key = (words(item["name"]), words(item["description"]))
    if key not in REVIEWED or item.get("plan_details") or item.get("warranty"):
        return
    summary, warranty, details = REVIEWED[key]
    item.update(description=summary, warranty=warranty, plan_details=details)
    if key[0].startswith("youtube "):
        item["eligibility"] = True
    if key[0].startswith("lovable "):
        item["term"] = "12 months"

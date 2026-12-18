"""One-time, idempotent WebAdmin data migration for the ten reviewed public products."""
from hashlib import sha256
from .pass_preview import pass_image
from .pass_copy import session_risk
from .storefront_listings import BRANDS

# Match both the stable public URL suffix and the original inventory title.
EDITS = {}


def entry(suffix, original, title, brand, category, subgroup, summary, details, warranty, question, answer):
    EDITS[suffix] = (original, title, brand, category, subgroup, summary, details, warranty, question, answer)


for suffix, months in (("8db2f411ead7", 12), ("9ad58a6406d8", 6), ("12f1e096a2d3", 3)):
    entry(suffix, f"Telegram Premium — {months} Months", f"Telegram Premium · {months} Months",
          "telegram", "Telegram", "Premium",
          f"Get Telegram Premium for {months} months through a Telegram gift. You keep your existing account and never need to share a password or sign-in code.",
          f"Check the recipient before activation. The gift covers {months} months of Premium access. Contact support with your order reference if the gift does not activate.",
          "Full warranty", "Do I need to share my Telegram login?",
          "No. The gift activates Premium without giving anyone your password or verification code.")

entry("26d04c258b12", "Capcut Pro 6 Months", "CapCut Pro · 6 Months", "capcut", "Design & Editing", "CapCut",
      "Use CapCut Pro for six months on one mobile device and one laptop. This plan does not renew.",
      "The package includes account and email access. The warranty and support exclude login restrictions caused by extra devices or repeated incorrect sign-in attempts.",
      "Full warranty", "Which devices can I use?", "The limit is one mobile device and one laptop. Extra sign-ins may restrict access and void support for the lockout.")

entry("416e314c2abd", "Capcut Pro 1 Month (FW)", "CapCut Pro · 1 Month", "capcut", "Design & Editing", "CapCut",
      "One month of CapCut Pro on a private account with 500 to 650 AI credits. The device limit is one mobile device and one PC.",
      "The account is checked before delivery. Resellers can pass it on without a second check. Confirm the warranty period and exclusions with support before ordering.",
      "", "How many AI credits are included?", "The listed allowance ranges from 500 to 650 AI credits. The exact amount can vary by account.")

entry("cc28ed49d0d5", "CapCut Pro Team 1M 1600 Credits", "CapCut Pro Team · 1,600 Credits · 1 Month",
      "capcut", "Design & Editing", "CapCut",
      "One month of CapCut Pro Team with 1,600 credits on a ready-made account. Use one mobile device and one PC. The warranty lasts 25 days.",
      "Stay in the assigned team or space to keep Pro access. Keep the profile name unchanged for verification and do not share the account. Lockouts from extra devices or repeated incorrect sign-ins are excluded.",
      "25 days", "Is the warranty as long as the subscription?", "No. The subscription is for one month and the warranty covers 25 days, subject to the restrictions in the plan details.")

entry("8fa0c76680c0", "Chat GPT PLUS 1M (NW)", "ChatGPT Plus · 1 Month", "chatgpt", "AI Tools", "ChatGPT",
      "This listing is for a separate ChatGPT Plus account with a one-month term. Mailbox access is not included. The account may be suspended at any time.",
      "Access for the full term is not guaranteed. The seller lists a 30-minute deadline for account security changes and excludes support if two-factor authentication is removed. Ask support to confirm the restrictions before purchase. Never share private session data or verification codes.",
      "", "Does this upgrade my existing account?", "No. This is a separate account without mailbox access. Review the suspension risk and support restrictions before ordering.")

entry("8bead50c24ef", "Spotify 1m", "Spotify Individual · 1 Month", "spotify", "Streaming", "Spotify",
      "Listen to music without ads for one month on a ready-made Spotify Individual account. Includes on-demand playback, unlimited skips and offline music downloads.",
      "This is a separate account. It does not upgrade your current Spotify profile. No warranty is included.",
      "No warranty", "Can I use my existing Spotify profile?", "This listing provides a separate account. Your existing playlists and library do not transfer automatically.")

entry("01c8010ad262", "NordVpn Basic 3M", "NordVPN Basic · 3 Months", "nordvpn", "VPN & Privacy", "NordVPN",
      "Activate NordVPN Basic on your own account for three months. The plan supports up to 10 devices. Redeem the link or code within 72 hours of purchase.",
      "Use your own NordVPN account for redemption. Access starts when you redeem the link or code. The 72-hour deadline applies to redemption, not the subscription length.",
      "", "When do I need to redeem the code?", "Redeem within 72 hours of purchase. The three-month term begins on redemption.")

entry("da7b66573df4", "Surfshark VPN 2M(FW)", "Surfshark VPN · 2 Months", "surfshark", "VPN & Privacy", "Surfshark",
      "Two months of Surfshark VPN on a ready-made account. This listing includes a warranty for the subscription period.",
      "The seller lists a range of 15 to 20 devices. Confirm the exact allowance before ordering if you need more than 15. This plan uses a separate account.",
      "2 months", "Is this an upgrade to my existing Surfshark account?", "No. The listing includes a separate account for two months.")


def search_summary(brand, title, term):
    if brand == "telegram":
        return f"Telegram Premium for {term} by gift. Keep your existing account. Check the price, availability and warranty on Stock Markky."
    return {
        "capcut": ("CapCut Pro Team for one month with 1,600 credits, a 25-day warranty and access on one mobile device and one PC." if "Team" in title else
                   "CapCut Pro for six months on one mobile device and one laptop. Review non-renewal terms and warranty exclusions." if term == "6 months" else
                   "CapCut Pro for one month on a private account with 500 to 650 AI credits. Check device limits and warranty terms."),
        "chatgpt": "ChatGPT Plus for one month on a separate account. Review the suspension risk, mailbox limitations and support conditions before purchasing.",
        "nordvpn": "NordVPN Basic for three months on your own account. Protect up to 10 devices and redeem within 72 hours of purchase.",
        "spotify": "Spotify Individual for one month on a separate account. Listen offline and skip tracks without limits. No warranty is included.",
        "surfshark": "Surfshark VPN for two months on a ready-made account. Review the device allowance and subscription warranty before buying.",
    }[brand]


def apply_catalogue_edits(db, shop):
    from .storefront import _plan_term
    marker = "website-catalogue-20261218"
    history = db.website_catalogue_history
    if history.find_one({"_id": marker}):
        return
    seen = 0
    for row in db.products.find({"name":{"$in":[v[0] for v in EDITS.values()]}},
                                {"name":1, "api_product_id":1, "description_en":1, "description":1}):
        suffix = sha256(shop.public_api_product_id(row).encode()).hexdigest()[:12]
        if suffix not in EDITS or row["name"] != EDITS[suffix][0]:
            continue
        key = row["_id"]
        original, title, brand, category, subgroup, summary, details, warranty, question, answer = EDITS[suffix]
        previous = db.storefront_listings.find_one({"_id":key}) or {}
        custom = db.website_copy.find_one({"_id":key}) or {}
        if session_risk(row, custom, previous.get("plan_details")):
            continue
        prior_id = marker + "-" + suffix
        if history.find_one({"_id":prior_id,"done":True}):
            seen += 1
            continue
        term = _plan_term(title)
        fields = dict(website_name=title, website_category=category, website_subgroup=subgroup,
                      seo_title="", seo_description=search_summary(brand, title, term), seo_brand=BRANDS[brand], plan_details=details,
                      image_alt=title+" digital pass", card_brand=brand, warranty=warranty,
                      updated_at=shop.utcnow())
        if brand == "chatgpt":
            fields.update(seo_slug="chatgpt-plus-1-month", variant="")
        if not previous.get("image_version"):
            image = pass_image(title, category + " / " + subgroup, BRANDS[brand], term)
            fields.update(image_data=image, image_version=sha256(image).hexdigest()[:28],
                          image_width=1200, image_height=800, use_art=False)
        faq = [[question, answer], ["What should I check before buying?", details],
               ["Where can I find my purchase?", "Open Orders after delivery. Guest buyers can use the private receipt link sent to their checkout email."]]
        history.update_one({"_id":prior_id},{"$setOnInsert":{"product":key,"listing":previous,
                            "website_copy":custom,"created_at":shop.utcnow()}},upsert=True)
        db.storefront_listings.update_one({"_id":key},{"$set":fields},upsert=True)
        db.website_copy.update_one({"_id":key},{"$set":{"copy":summary, "faq":faq}},upsert=True)
        history.update_one({"_id":prior_id},{"$set":{"done":True}})
        seen += 1
    if seen == len(EDITS):
        history.update_one({"_id":marker},{"$setOnInsert":{"count":seen}},upsert=True)

"""Owner-managed public copy. Only explicitly published material is shown."""
import re
from flask import request, redirect, url_for, flash, render_template
from web_admin.storefront_listings import lookup_product

SETTINGS = "storefront_integrations"
GUIDES = {
    'choosing-a-chatgpt-plan': {
        'title': 'How to compare ChatGPT plans before checkout',
        'intro': 'Check the tier, account requirements and renewal terms before you choose a ChatGPT listing on Stock Markky.',
        'sections': [
            ['Match the plan to your work', 'If you need a particular model, upload feature or usage allowance, verify it on the current plan page from OpenAI. A term such as one month tells you the duration. It does not specify a message limit or guarantee every feature.'],
            ['Protect your account', 'Ask whether the offer works with your existing account and when the term begins. Never send passwords, one-time codes, browser cookies or private session data. Stop if an activation step asks for any of these. Use the provider’s own checkout if you cannot verify a safe activation method.'],
            ['Check availability and renewal', 'If the product is sold out, open the listing and sign in for a restock alert. Before paying, check whether renewal is available, who handles support and what the seller covers if activation fails.'],
        ]},
    'editing-plans-and-ai-credits': {
        'title': 'How to budget for editing plans and AI credits',
        'intro': 'Compare CapCut, Canva and Lovable listings by what your project needs, from devices to workspace access.',
        'sections': [
            ['Estimate your usage', 'List the actions that cost credits, including retries. If a tool uses five credits per export, 20 exports need 100 credits before revisions. This example illustrates the calculation. Verify the rate and reset schedule for your chosen tool.'],
            ['Check the devices you use', 'If you edit on a phone and finish on a laptop, check that the plan supports both. Confirm whether a device change counts as another login and read any limits on replacement support.'],
            ['Plan for the end of access', 'For team plans, ask who owns the workspace. Check how to export designs, video files or source code and save copies while you still have access.'],
        ]},
    'vpn-and-streaming-eligibility': {
        'title': 'Check VPN and streaming eligibility before buying',
        'intro': 'Use your device list, billing country and trial history to narrow down VPN and streaming options.',
        'sections': [
            ['Count simultaneous devices', 'For a VPN, list every device you want connected at the same time. For streaming, check simultaneous screens separately from downloads. Confirm compatibility with your TV, phone or computer.'],
            ['Check your account first', 'For a YouTube trial, check previous subscriptions and eligible countries. For a Spotify listing, confirm whether your existing library can carry over. Use your actual account region and follow the provider’s rules.'],
            ['Separate two dates', 'A redemption window limits how long you have to activate a purchase. The subscription term tells you how long access lasts. Confirm both dates before placing an order, especially if you plan to activate later.'],
        ]},
    'choosing-a-software-subscription': {
        'title': 'How to choose a software subscription',
        'intro': 'Compare the full cost, activation method and renewal terms before you pick a plan.',
        'sections': [
            ['Compare the same length of access', 'Divide the total by the months included. A three-month plan at 12 USDT costs 4 USDT per month. A one-month plan at 5 USDT costs more per month, but saves 7 USDT if you only need one month. These are example prices. Check the listing for current terms.'],
            ['Check where your work will live', 'For editing and AI tools, look for export limits, credits and storage. If your files must stay in your own workspace, confirm that the plan works with your existing account before paying.'],
            ['Check compatibility and renewal', 'Confirm the supported country, device count and activation method. Ask whether the term begins at purchase or activation and whether you can renew the same account. If the listing leaves a detail open, contact support first.'],
        ]},
    'finding-a-digital-order': {
        'title': 'How to find your digital order after checkout',
        'intro': 'Use your order reference to find the correct purchase and check its delivery status.',
        'sections': [
            ['If you used a wallet', 'Sign in to the account you used at checkout. Open Orders and search by the product name or order reference. Open the matching order to view its status and delivery details. A wallet deposit and a product purchase have separate references.'],
            ['If you checked out as a guest', 'Open the receipt sent to your checkout email or use Find guest order. Check the address carefully and look in your spam folder if the message is missing. Keep your receipt link private.'],
            ['If payment is still pending', 'Check your receipt and payment status before trying again. Contact support with the order reference if you need help. Never send a password or a verification code.'],
        ]},
}


def content_page(db, shop, **extra):
    articles = {key: dict(value, published=True) for key, value in GUIDES.items()}
    articles.update({r["_id"]: r for r in db.website_articles.find({})})
    slug = request.args.get("article", "")
    state = request.args.get("state", "pending")
    if state not in ("pending", "approved", "declined"):
        state = "pending"
    page = shop.int_arg("page", 1, minimum=1)
    reviews = list(db.website_reviews.find({"state": state}).sort("created", -1).skip((page-1)*25).limit(26))
    return render_template("website_content.html", articles=articles, slug=slug if slug in articles else "",
                           article=articles.get(slug, {}), integrations=shop.get_setting(db, SETTINGS, {}),
                           reviews=reviews[:25], more=len(reviews)>25, page=page, state=state, **extra)


def save_content(db, shop, log):
    form = request.form
    action = form.get("content_action")
    target = dict(view="content")
    try:
        if action == "integrations":
            ga = form.get("ga", "").strip().upper()
            trust = form.get("trust", "").strip().lower().rstrip("/")
            if ga and not re.fullmatch(r"G-[A-Z0-9]{5,20}", ga):
                raise ValueError("Enter the public G- measurement ID.")
            if trust and not re.fullmatch(r"https://(?:www\.)?trustpilot\.com/review/(?:www\.)?stockmarkky\.com", trust):
                raise ValueError("Use the Trustpilot review URL for stockmarkky.com.")
            shop.set_setting(db, SETTINGS, dict(ga=ga, trust=trust))
        elif action == "article":
            slug = form.get("slug", "").strip()
            title = form.get("title", "").strip()
            intro = form.get("intro", "").strip()
            sections = []
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug)>80 or slug in ("constructor","prototype"):
                raise ValueError("Use a short URL with lowercase letters, numbers and single hyphens.")
            if not (title and intro and len(title)<=110 and len(intro)<=300):
                raise ValueError("Enter a title and introduction within the limits.")
            for block in re.split(r"\n\s*\n", form.get("body", "").replace("\r","").strip()):
                heading, _, copy = block.partition("\n")
                if not heading.strip() or not copy.strip() or len(heading)>150 or len(copy)>4000:
                    raise ValueError("Each section needs a heading and a paragraph on the next line.")
                sections.append([heading.strip(),copy.strip()])
            if len(sections)>25 or len(form["body"])>20000:
                raise ValueError("Use up to 25 sections and 20,000 characters.")
            doc = dict(title=title, intro=intro, sections=sections, published=form.get("publish")=="1")
            if form.get("editing")==slug:
                db.website_articles.update_one({"_id":slug},{"$set":doc},upsert=True)
            elif slug in GUIDES or not db.website_articles.update_one({"_id":slug},{"$setOnInsert":doc},upsert=True).upserted_id:
                raise ValueError("That URL already exists. Edit the existing article or choose another URL.")
            target["article"]=slug
        elif action == "review":
            state = form.get("state")
            if state not in ("approved","declined","pending"):
                raise ValueError("Select a review status.")
            if not db.website_reviews.update_one({"_id":form.get("review","")},{"$set":{"state":state}}).matched_count:
                raise ValueError("This review no longer exists.")
        elif action == "copy":
            pid = form.get("product","")
            product = lookup_product(db,shop,pid)
            if not product:
                raise ValueError("Unknown listing.")
            text = form.get("copy","").strip()
            if len(text)>3000:
                raise ValueError("Description too long.")
            faq=[]
            for i in range(6):
                q,a = (form.get(k+str(i),"").strip() for k in ("q","a"))
                if q or a:
                    if not (q and a and len(q)<=140 and len(a)<=650):
                        raise ValueError("Provide both a question and an answer for each FAQ.")
                    faq.append([q,a])
            db.website_copy.update_one({"_id":product["_id"]},{"$set":{"copy":text,"faq":faq}},upsert=True)
        else:
            raise ValueError("Unknown action.")
    except ValueError as error:
        flash(str(error),"error")
        if action=="article":
            return content_page(db,shop,submitted=form),400
        if action=="copy" and product:
            return redirect(url_for("website_product_form",product_id=pid,_anchor="public-copy"))
        return redirect(url_for("website_settings",**target))
    log(db,"website_content_updated","Updated website "+action)
    flash("Saved website "+action+".","success")
    if action=="copy":
        return redirect(url_for("website_product_form",product_id=pid,_anchor="public-copy"))
    return redirect(url_for("website_settings",**target))

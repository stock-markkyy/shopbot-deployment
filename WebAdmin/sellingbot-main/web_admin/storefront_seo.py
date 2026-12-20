"""Search-facing paths and editorial guides. Never use a slug as a checkout ID."""
import hashlib
import re
import unicodedata
from xml.sax.saxutils import escape

ORIGIN = 'https://stockmarkky.com'
GUIDES = {
    'paying-for-subscriptions-in-nigeria': {
        'title': 'How to pay for a digital subscription in Nigeria',
        'intro': 'Compare the price you see on Stock Markky with the total at checkout, then find your receipt after payment.',
        'sections': [
            ['Read the price for the full term', 'Check the minimum quantity and the subscription length. A three-month plan is paid for up front. A monthly equivalent helps compare plans, but it is not a monthly payment option.'],
            ['Check your payment options', 'Sign in and confirm Nigeria in Profile if that is your country. Naira estimates are for comparison. The amount on your invoice can differ. When KoraPay is offered, check the exact naira invoice and follow the hosted checkout instructions. Guest checkout has a different selection of payment methods.'],
            ['Match the amount to the order', 'A wallet payment uses your existing store balance. Direct payment covers the selected order. For USDT, Stock Markky uses 1 USDT per USD of the listed price. Check the currency and any network instructions on your invoice before paying.'],
            ['If a payment is pending', 'Open the original order or wallet transaction to check its status before trying again. If you were charged, keep your payment reference and contact support. Never post your receipt or bank details in a public group.'],
        ]},
    'activating-subscriptions-in-nigeria': {
        'title': 'Activating digital subscriptions in Nigeria',
        'intro': 'Before ordering, check the country on your service account, the activation method and when the subscription starts.',
        'sections': [
            ['Check the account region', 'A price shown in naira does not confirm that a code works on a Nigerian account. Match the listing to your account country and device. Ask support before ordering if the supported regions are unclear.'],
            ['Gift, invitation or separate account?', 'Check the recipient before redeeming a gift. For a team invitation, confirm the email and workspace before accepting. A separate account will not automatically carry over your existing chats, playlists or projects.'],
            ['Find your delivery', 'After fulfilment, open Orders or the private receipt link sent to your guest checkout email. Check the activation deadline and any warranty period before using a code. Never share session data, browser cookies, passwords or login codes with an activation service.'],
            ['If activation fails', 'Check the exact plan, account region and expiry date. Use the replacement option on your receipt when available, or contact support with your order reference and the error message. Remove private details from screenshots.'],
        ]},
    'where-restock-emails-go': {
        'title': 'Which inbox gets your Stock Markky restock alert?',
        'intro': 'If a plan is back on sale but you can’t find the email, start with the account you used when you requested the alert.',
        'sections': [
            ['Check the email in Profile', 'Open Account, then Profile. The email shown there receives new alerts you request while signed in. If you have two accounts, check the inbox for the one you used on the day you set the alert. Changing your username or connecting Telegram won’t move an existing alert.'],
            ['Choose the exact plan', 'An alert belongs to one listing. For example, an alert for a three-month plan won’t fire when the six-month plan comes back. Open the plan you want and select the restock alert while it is sold out.'],
            ['Look in the right place', 'Search your inbox for Stock Markky and the product name. Check Spam and Promotions too. If the alert is still missing, contact support with the plan name and roughly when you requested it. Keep sign-in codes and private order links to yourself.'],
            ['What happens when stock returns?', 'The email is a one-time reminder. It doesn’t reserve an item or charge your wallet. Open the listing to check the current price and availability. If the plan sells out again, you can request another alert.'],
        ],
    },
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


def slug(text):
    ascii_text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub('[^a-z0-9]+', '-', ascii_text.lower()).strip('-')[:75].rstrip('-')


def key(value):
    return hashlib.sha256(str(value).encode()).hexdigest()[:12]


def product_path(name, public_id, custom=''):
    return '/products/' + (slug(custom) or slug(name) or 'plan') + '-' + key(public_id)


def collection_path(kind, name):
    label = slug(name)
    # Keep common category names short and distinguish punctuation-only variants.
    if not label or not re.fullmatch(r'[A-Za-z0-9]+(?: (?:& )?[A-Za-z0-9]+)*', name):
        label = (label or 'collection') + '-' + key(name)
    return '/' + kind + '/' + label


def collections(products):
    result = {}
    owners = {}
    for field, kind in [('group', 'category'), ('brand_name', 'brand')]:
        for name in sorted({p[field] for p in products if p[field]}):
            owners.setdefault(collection_path(kind, name), name)
    for product in products:
        for kind, name in [('category', product['group']), ('brand', product['brand_name'])]:
            if not name:
                continue
            path = collection_path(kind, name)
            if owners[path] != name:
                path += '-' + key(name)
            group = result.setdefault(path, {'kind': kind, 'name': name, 'path': path, 'products': []})
            group['products'].append(product)
            product[kind + '_path'] = path
    for product in products:
        name = product.get("subgroup")
        if not name:
            continue
        suffix = collection_path("category", name).split("/")[-1]
        path = product["category_path"] + "/" + suffix
        if path in result and result[path]["name"] != name:
            path += "-" + key(name)
        product["subgroup_path"] = path
        result.setdefault(path, {"kind": "subgroup", "name": name, "path": path, "products": []})["products"].append(product)
    return result


def sitemap(products, guides=GUIDES):
    published = [p for p in products if not p['seo_hidden']]
    groups = collections(products)
    paths = ['/', '/plan-finder', '/nigeria', '/catalogue', '/about', '/help', '/blog', *('/blog/' + k for k in guides)]
    paths.extend(path for path, g in groups.items() if any(not p['seo_hidden'] for p in g['products']))
    paths.extend('/nigeria/' + p['brand_path'].split('/')[-1] for p in published if p.get('brand_path'))
    paths.extend(p['public_path'] for p in published)
    urls = ''.join('<url><loc>' + escape(ORIGIN + path) + '</loc></url>' for path in sorted(set(paths)))
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + '</urlset>'


def published_guides(db, article=None, compact=False, products=()):
    from .product_guides import product_guides, is_product_guide
    result = dict(GUIDES) if article is None else ({article: GUIDES[article]} if article in GUIDES else {})
    result.update(product_guides(db, products, article))
    query = {"_id": article} if article is not None else {}
    fields = ("title","intro") if compact else ("title","intro","sections")
    for row in db.website_articles.find(query, {"sections":0} if compact else None):
        name = row["_id"]
        if is_product_guide(name) and name not in result:
            continue
        if row.get("published"):
            result[name] = {**result.get(name, {}), **{field: row[field] for field in fields}}
        else:
            result.pop(name, None)
    return result


def buying_copy(product):
    brand = product["brand_name"].casefold()
    hints = {
        "nordvpn": "Check the device limit and supported operating systems before choosing a VPN for several devices.",
        "spotify": "Check the account region and whether you can keep your existing playlists before choosing a music plan.",
        "capcut": "For video editing, check the credit allowance, export options and whether projects stay in your own workspace.",
        "chatgpt": "Check the activation method and whether the plan works with your existing account before ordering.",
        "lovable": "For app development, compare project limits, credits and workspace ownership before selecting a plan.",
        "youtube": "Compare the plan tier with the features you use, such as background play, music and offline viewing.",
        "canva": "Check whether the subscription uses a team workspace and how you can export your designs.",
    }
    duration = " for " + product["term"] if product["term"] else ""
    hint = hints.get(brand, "Check the activation method, device limits and country restrictions before buying.")
    return f'{product["name"]} is a digital listing in {product["group"]}{duration}. {hint}'


def recommendations(products, product):
    def rank(p):
        same_brand = bool(product["brand_name"]) and p["brand_name"] == product["brand_name"]
        return (not same_brand, p["group"] != product["group"], not p["available"], p["name"].casefold())
    return sorted((p for p in products if p["id"] != product["id"] and not p["seo_hidden"]), key=rank)[:4]

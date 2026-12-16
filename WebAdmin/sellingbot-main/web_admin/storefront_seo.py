"""Search-facing paths and editorial guides. Never use a slug as a checkout ID."""
import hashlib
import re
import unicodedata
from xml.sax.saxutils import escape

ORIGIN = 'https://stockmarkky.com'
GUIDES = {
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
    return result


def sitemap(products):
    published = [p for p in products if not p['seo_hidden']]
    groups = collections(products)
    paths = ['/', '/catalogue', '/help', '/blog', *('/blog/' + k for k in GUIDES)]
    paths.extend(path for path, g in groups.items() if any(not p['seo_hidden'] for p in g['products']))
    paths.extend(p['public_path'] for p in published)
    urls = ''.join('<url><loc>' + escape(ORIGIN + path) + '</loc></url>' for path in sorted(set(paths)))
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + '</urlset>'

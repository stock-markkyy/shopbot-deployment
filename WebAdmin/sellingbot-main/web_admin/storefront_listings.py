"""Website settings, listings, and small, versioned product images."""

import re
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from io import BytesIO

from flask import Request, send_file
from PIL import Image, ImageOps
from web_admin.storefront_auth import normalize_email

SETTINGS_KEY = "storefront_presentation"
SUPPORT_SETTINGS_KEY = "storefront_support"
DEFAULT_SUPPORT_EMAIL = "support@stockmarkky.com"
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 24_000_000
MAX_IMAGE_EDGE = 1440
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")

LISTING_FIELDS = {"hidden": 1, "image_version": 1, "image_width": 1, "image_height": 1, "image_alt": 1}
PRODUCT_FIELDS = {"name": 1, "shop_group": 1, "enabled": 1, "api_enabled": 1, "api_product_id": 1, "price_usdt": 1}


def normalize_whatsapp_number(value):
    digits = re.sub(r"[ ()-]", "", value.strip()).removeprefix("+")
    return digits if re.fullmatch(r"[1-9][0-9]{6,14}", digits) else ""


def get_support_settings(db, shop):
    settings = shop.get_setting(db, SUPPORT_SETTINGS_KEY, {})
    if not isinstance(settings, dict):
        settings = {}
    return {
        "email": normalize_email(str(settings.get("email", DEFAULT_SUPPORT_EMAIL) or "")) or "",
        "whatsapp": normalize_whatsapp_number(str(settings.get("whatsapp") or "")),
    }


class ListingError(ValueError):
    pass


class StorefrontAdminRequest(Request):
    @property
    def max_content_length(self):
        if self.endpoint == "website_product_save":
            return MAX_IMAGE_BYTES + 64 * 1024
        return super().max_content_length


def lookup_product(db, shop, product_id):
    if not product_id or len(product_id) > 100:
        return None
    row = shop.find_product_by_public_api_id(db, product_id, projection=PRODUCT_FIELDS)
    if not row or shop.public_api_product_id(row) != product_id:
        row = db.products.find_one({"_id": product_id}, PRODUCT_FIELDS)
    return row if row and shop.public_api_product_id(row) == product_id else None


def listings_by_product(db, rows):
    keys = [row["_id"] for row in rows]
    if not keys:
        return {}
    return {row["_id"]: row for row in db.storefront_listings.find({"_id": {"$in": keys}}, LISTING_FIELDS)}


def unpublished_reason(product, listing):
    if listing.get("hidden"):
        return "Hidden on website"
    if product.get("enabled") is False:
        return "Disabled in shop"
    if product.get("api_enabled") is False:
        return "API listing disabled"
    try:
        price = Decimal(str(product.get("price_usdt", 0)))
    except (InvalidOperation, ValueError):
        return "USDT price required"
    if not price.is_finite() or price <= 0:
        return "USDT price required"
    return ""


def prepare_image(file):
    raw = file.stream.read(MAX_IMAGE_BYTES + 1)
    if len(raw) > MAX_IMAGE_BYTES:
        raise ListingError("Choose an image smaller than 5 MB.")
    try:
        with Image.open(BytesIO(raw), formats=IMAGE_FORMATS) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ListingError("Choose an image with fewer than 24 million pixels.")
            if getattr(image, "is_animated", False):
                raise ListingError("Choose a still JPG, PNG, or WebP image.")
            image.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE), Image.Resampling.LANCZOS)
            picture = ImageOps.exif_transpose(image)
            picture = picture.convert("RGBA" if "A" in picture.getbands() or "transparency" in picture.info else "RGB")
            output = BytesIO()
            picture.save(output, "WEBP", quality=85, method=4)
    except ListingError:
        raise
    except Image.DecompressionBombError as error:
        raise ListingError("Choose an image with fewer than 24 million pixels.") from error
    except (OSError, EOFError, SyntaxError, ValueError) as error:
        raise ListingError("Choose a valid JPG, PNG, or WebP image.") from error
    data = output.getvalue()
    return {
        "image_data": data, "image_version": sha256(data).hexdigest()[:28],
        "image_width": picture.width, "image_height": picture.height,
    }


def image_response(listing, *, public):
    image = listing["image_data"]
    response = send_file(BytesIO(image), mimetype="image/webp", etag=listing["image_version"],
                         conditional=True, max_age=120 if public else 0)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

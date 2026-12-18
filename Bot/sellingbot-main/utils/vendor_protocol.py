"""Request and response formats used by the vendor catalogue and order flows."""

from dataclasses import dataclass
import hashlib
import re
from urllib.parse import urlsplit, urlunsplit

from utils.vendor_custom import (
    CUSTOM_JSON, MAPPED_ORDER, custom_catalogue_request, custom_order_request, custom_settings,
    field_value, mapped_delivery, validate_custom,
)

TELEGRAM_BUYER = "telegram-buyer"
GGSOMA = "ggsoma"
SSON = "sson"
ORDER_FORMATS = (TELEGRAM_BUYER, GGSOMA, SSON)
VENDOR_API_FORMATS = {
    "auto": "Auto-detect",
    TELEGRAM_BUYER: "client_order_id (Telegram Buyer)",
    GGSOMA: "externalOrderId (GGSoma)",
    SSON: "external_order_id (Sson Digital Works)",
    CUSTOM_JSON: "Custom JSON API",
}
_DOCUMENTED_REJECTIONS = {
    "INVALID_API_KEY", "API_KEY_EXPIRED", "USER_BLOCKED", "API_ACCESS_DISABLED", "PARTNER_SUSPENDED",
    "PRODUCT_NOT_FOUND", "PRODUCT_NOT_ALLOWED", "PRODUCT_UNAVAILABLE", "UNSUPPORTED_DELIVERY_TYPE",
    "OUT_OF_STOCK", "INSUFFICIENT_STOCK", "INVALID_QUANTITY", "INSUFFICIENT_BALANCE",
    "INSUFFICIENT_FUNDS", "VALIDATION_ERROR",
}


def vendor_format(supplier: dict) -> str:
    configured = supplier.get("api_format")
    if configured in (*ORDER_FORMATS, CUSTOM_JSON):
        return configured
    try:
        host = urlsplit(str(supplier.get("base_url") or "").strip()).hostname or ""
    except ValueError:
        return TELEGRAM_BUYER
    if host in ("ggsoma.store", "www.ggsoma.store"):
        return GGSOMA
    if host in ("ssondigitalworks.online", "www.ssondigitalworks.online"):
        return SSON
    return TELEGRAM_BUYER


def _base_parts(supplier: dict):
    parsed = urlsplit(str(supplier.get("base_url") or "").strip())
    schemes = {"http", "https"} if vendor_format(supplier) == TELEGRAM_BUYER else {"https"}
    if parsed.scheme not in schemes or not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise ValueError("Enter a vendor base URL without credentials. Use HTTPS for custom, GGSoma and Sson connections.")
    return parsed


def vendor_order_format(supplier: dict) -> str | None:
    kind = vendor_format(supplier)
    if kind != CUSTOM_JSON:
        return kind
    configured = custom_settings(supplier).get("order_format")
    return configured if configured in (*ORDER_FORMATS, MAPPED_ORDER) else None


def validate_vendor(supplier: dict) -> None:
    _base_parts(supplier)
    requires_key = True
    if vendor_format(supplier) == CUSTOM_JSON:
        validate_custom(supplier)
        settings = custom_settings(supplier)
        order_format = settings.get("order_format")
        if order_format and order_format not in (*ORDER_FORMATS, MAPPED_ORDER):
            raise ValueError("Choose a supported order format or catalogue preview only.")
        requires_key = settings.get("auth_mode") != "none" or order_format in ORDER_FORMATS
    key = str(supplier.get("api_key") or "").strip()
    if (requires_key and not key) or any(ord(char) < 32 or ord(char) == 127 for char in key):
        raise ValueError("Enter a valid vendor API key.")


def vendor_cache_key(supplier: dict) -> tuple[str, str]:
    settings = (
        vendor_format(supplier), supplier.get("base_url"), supplier.get("api_key"),
        supplier.get("legacy_query_auth", False), custom_settings(supplier),
    )
    return str(supplier["_id"]), hashlib.sha256(repr(settings).encode()).hexdigest()


def vendor_cache_seconds(supplier: dict) -> int:
    return 60 if vendor_format(supplier) in (GGSOMA, CUSTOM_JSON) else 30


def _endpoint(supplier: dict, *, order: bool) -> tuple[str, dict]:
    parsed = _base_parts(supplier)
    kind = vendor_order_format(supplier) if order else vendor_format(supplier)
    path = parsed.path.rstrip("/")
    params = {}
    if kind == GGSOMA:
        path = "/api/partner/v1" + ("/orders" if order else "/catalog/products")
    elif kind == SSON:
        path = "/api/reseller"
        params["action"] = "order" if order else "products"
    else:
        if path.endswith("/api/telegram-buyer"):
            base_path = path
        elif path.endswith("/api"):
            base_path = path + "/telegram-buyer"
        else:
            base_path = path + "/api/telegram-buyer"
        path = base_path + ("/purchase" if order else "/products")
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", "")), params


def catalogue_request(supplier: dict) -> tuple[str, dict]:
    validate_vendor(supplier)
    if vendor_format(supplier) == CUSTOM_JSON:
        return custom_catalogue_request(supplier)
    url, params = _endpoint(supplier, order=False)
    key = str(supplier["api_key"]).strip()
    if vendor_format(supplier) == TELEGRAM_BUYER and supplier.get("legacy_query_auth", False):
        params["key"] = key
    return url, {"headers": {"Authorization": "Bearer " + key}, "params": params, "allow_redirects": False}


def order_request(supplier: dict, product_id: str, quantity: int, order_id: str) -> tuple[str, dict]:
    validate_vendor(supplier)
    kind = vendor_order_format(supplier)
    if kind is None:
        raise ValueError("This vendor is configured for catalogue preview only.")
    if kind == MAPPED_ORDER:
        return custom_order_request(supplier, product_id, quantity, order_id)
    url, params = _endpoint(supplier, order=True)
    key = str(supplier["api_key"]).strip()
    kwargs = {"params": params, "allow_redirects": False, "headers": {"Authorization": "Bearer " + key}}
    if kind == TELEGRAM_BUYER:
        body = {"product_id": product_id, "quantity": quantity, "client_order_id": order_id}
        if supplier.get("legacy_query_auth", False):
            body["key"] = key
    elif kind == GGSOMA:
        product_ref = {"productId": int(product_id)} if product_id.isascii() and product_id.isdigit() else {"productSlug": product_id}
        body = {**product_ref, "quantity": quantity, "externalOrderId": order_id}
    else:
        body = {"product_id": product_id, "quantity": quantity, "external_order_id": order_id}
    return url, {**kwargs, "json": body}


def _object(value) -> dict:
    return value if isinstance(value, dict) else {}


def _text(value) -> str:
    return str(value).strip() if isinstance(value, (str, int)) and not isinstance(value, bool) else ""


def _count(*values) -> int | None:
    for value in values:
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            return max(0, value)
        if isinstance(value, str) and re.fullmatch(r"[0-9]{1,12}", value.strip()):
            return int(value)
    return None


def catalogue_rows(supplier: dict, payload, *, limit: int | None = None) -> list[dict]:
    kind = vendor_format(supplier)
    data = _object(payload)
    if data.get("success") is False or data.get("ok") is False:
        raise ValueError("Vendor rejected the catalogue request.")
    mapping = custom_settings(supplier)
    if kind == CUSTOM_JSON:
        records = field_value(payload, mapping.get("products_path", ""))
        if not isinstance(records, list):
            raise ValueError("The configured product list path did not point to a JSON array.")
    elif kind == GGSOMA:
        records = data.get("data")
    elif kind == SSON:
        records = data.get("products")
        if records is None:
            records = _object(data.get("data")).get("products", data.get("data", payload))
    else:
        records = data.get("products")
    if not isinstance(records, list):
        raise ValueError("Vendor returned an unrecognized product list.")
    if limit is not None and len(records) > limit:
        raise ValueError(f"Vendor catalogue exceeds the {limit:,} product preview limit.")

    rows = []
    for record in records:
        if not isinstance(record, dict):
            continue
        stock = record.get("stock")
        stats = _object(record.get("stats"))
        flags = _object(record.get("flags"))
        if kind == CUSTOM_JSON:
            product_id = _text(field_value(record, mapping.get("product_id_path", "")))
            name = field_value(record, mapping.get("product_name_path", ""))
            available = _count(field_value(record, mapping.get("stock_path", "")))
            price = field_value(record, mapping.get("price_path", ""))
            currency = field_value(record, mapping.get("currency_path", ""))
            supported = vendor_order_format(supplier) is not None
        elif kind == GGSOMA:
            product_id = _text(record.get("slug") or record.get("id"))
            stock = _object(stock)
            available = _count(stock.get("count"), stock.get("maxQuantity"))
            max_quantity = _count(stock.get("maxQuantity"))
            if available is not None and max_quantity is not None:
                available = min(available, max_quantity)
            if stock.get("inStock") is False:
                available = 0
            name = record.get("name")
            currency = record.get("currency") or "USD"
            price = record.get("yourPrice", _object(record.get("pricing")).get("yourUnitPrice"))
            supported = record.get("deliveryType") in {"LINK", "COUPON", "READY_ACCOUNT"} and flags.get("instantDelivery") is not False
        elif kind == SSON:
            product_id = _text(record.get("product_id") or record.get("id") or record.get("_id"))
            available = _count(record.get("available_stock"), record.get("stock_count"), record.get("stockCount"),
                               record.get("availableStock"), record.get("stock_quantity"), stock,
                               _object(stock).get("count"), _object(stock).get("available"), stats.get("available"),
                               record.get("available"), record.get("in_stock_quantity"), record.get("available_quantity"))
            if record.get("in_stock") is False or _object(stock).get("inStock") is False:
                available = 0
            name = record.get("name") or record.get("product_name") or record.get("title")
            currency = record.get("currency") or record.get("walletCurrency")
            price = record.get("wholesale_price", record.get("price", record.get("unit_price")))
            supported = True
        else:
            product_id = _text(record.get("product_id") or record.get("_id"))
            available = _count(stats.get("available"), 0)
            name = record.get("product_name") or record.get("product_name_raw")
            currency = record.get("walletCurrency", "USDT")
            price = record.get("walletPricing", record.get("pricing", 0))
            supported = currency == "USDT"

        requires_details = any(record.get(field) for field in (
            "isSlotProduct", "requiresCustomerEmail", "requiresSlotMonths", "quantityFixed",
            "requires_customer_email", "requires_details",
        ))
        if product_id and len(product_id) <= 200:
            rows.append({
                "product_id": product_id, "name": _text(name), "stock": available,
                "price": price, "currency": _text(currency).upper(), "description": _text(record.get("description")),
                "supported": bool(supported and not requires_details and available is not None),
            })
    if kind == SSON and records and not any(row["stock"] is not None for row in rows):
        raise ValueError("Sson catalogue did not include a recognizable numeric stock field.")
    if kind == CUSTOM_JSON and records and not any(row["name"] and row["stock"] is not None for row in rows):
        raise ValueError("Check the mapped product ID, name and numeric stock fields against the catalogue response.")
    return rows


def stock_counts(supplier: dict, payload) -> dict[str, int]:
    kind = vendor_format(supplier)
    return {
        row["product_id"]: row["stock"]
        for row in catalogue_rows(supplier, payload)
        if row["stock"] is not None and (kind == TELEGRAM_BUYER or row["supported"])
    }


@dataclass
class VendorOrderResult:
    status: str
    items: list[str]
    order_code: str = ""
    error: str = ""


def _item_text(item, kind: str) -> str:
    if isinstance(item, str):
        return item.strip()
    if kind == TELEGRAM_BUYER and not isinstance(item, dict):
        return str(item or "").strip()
    if not isinstance(item, dict):
        return ""
    if kind == GGSOMA:
        delivery = _object(item.get("delivery")) or item
        return _text(delivery.get("link") or delivery.get("code") or delivery.get("content"))
    if kind == SSON:
        raw = item.get("item") or item.get("code") or item.get("content") or item.get("link") or item.get("raw")
        username = item.get("username") or item.get("user") or item.get("email")
    else:
        raw = item.get("raw") or item.get("item") or item.get("code")
        username = item.get("user")
    if _text(raw):
        return _text(raw)
    credentials = []
    if _text(username):
        credentials.append(f"User: {_text(username)}")
    if _text(item.get("password")):
        credentials.append(f"Pass: {_text(item['password'])}")
    if _text(item.get("verifyEmail")):
        credentials.append(f"Verify Email: {_text(item['verifyEmail'])}")
    return "\n".join(credentials)


def _sson_items(data: dict) -> list:
    for field in ("items", "delivered_items", "codes", "accounts", "deliveredAccounts", "credentials", "stock_data"):
        items = data.get(field)
        if isinstance(items, list) and items:
            return items
    delivery = data.get("delivery")
    if isinstance(delivery, list):
        return delivery
    if isinstance(delivery, dict):
        return _sson_items(delivery) or [delivery]
    if isinstance(delivery, str):
        return [delivery]
    return []


def parse_order_response(supplier: dict, http_status: int, payload, quantity: int, request_id: str) -> VendorOrderResult:
    kind = vendor_order_format(supplier)
    if kind is None:
        return VendorOrderResult("uncertain", [], error="Vendor has no supported order format")
    if kind == MAPPED_ORDER:
        verified, items, code = mapped_delivery(supplier, payload, request_id)
        if 200 <= http_status < 300 and http_status != 202 and verified and len(items) == quantity:
            return VendorOrderResult("success", items, code)
        return VendorOrderResult("uncertain", [], code, f"Mapped vendor delivery requires review (HTTP {http_status})")
    body = _object(payload)
    if kind == GGSOMA:
        result = body
        candidates = body.get("lines") or [body.get("delivery")]
        success = body.get("ok") is True
        returned_id = body.get("externalOrderId")
    elif kind == SSON:
        data = _object(body.get("data"))
        result = _object(body.get("order")) or _object(data.get("order")) or data or body
        candidates = _sson_items(result) or _sson_items(body)
        flags = (body.get("success"), body.get("ok"), result.get("success"), result.get("ok"))
        accepted = not any(flag is False for flag in flags)
        success = accepted and any(flag is True for flag in flags)
        returned_id = result.get("external_order_id") or body.get("external_order_id")
    else:
        result = body
        candidates = body.get("deliveredAccounts") or body.get("items") or body.get("accounts") or []
        success = bool(body.get("success"))
        returned_id = None

    items = [text for item in candidates if (text := _item_text(item, kind))] if isinstance(candidates, list) else []
    order_code = _text(result.get("orderCode") or result.get("order_code") or result.get("order_id") or result.get("orderId")
                       or (result.get("id") if kind == SSON else None) or body.get("order_id"))
    if returned_id is not None and _text(returned_id) != request_id:
        return VendorOrderResult("uncertain", [], order_code, "Vendor returned a different order reference")
    status = _text(result.get("status")).upper()
    completed = kind == TELEGRAM_BUYER or not status or status in {"COMPLETED", "DELIVERED", "FULFILLED", "SUCCESS"}
    if kind == SSON and accepted and order_code and items:
        success = True
    if 200 <= http_status < 300 and success and completed and len(items) >= quantity:
        return VendorOrderResult("success", items[:quantity], order_code)

    error = _object(body.get("error"))
    code = _text(error.get("code") or body.get("error_code") or body.get("code")).upper()
    definite_rejection = (
        not success and not items and not order_code
        and (
            (kind == TELEGRAM_BUYER and bool(body) and http_status < 500 and http_status != 408)
            or (400 <= http_status < 500 and code in _DOCUMENTED_REJECTIONS)
            or (kind == SSON and http_status in {401, 403, 404} and (body.get("ok") is False or body.get("success") is False))
        )
    )
    if definite_rejection:
        detail = code if code in _DOCUMENTED_REJECTIONS else f"HTTP {http_status}"
        return VendorOrderResult("failed", [], error=f"Vendor declined the order ({detail})")
    return VendorOrderResult("uncertain", items, order_code, f"Vendor order requires review (HTTP {http_status})")

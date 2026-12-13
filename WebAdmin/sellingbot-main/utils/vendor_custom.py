"""Owner-configured HTTP JSON vendor routes and field mappings."""

import json
import re
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

CUSTOM_JSON = "custom-json"
MAPPED_ORDER = "mapped-json"
MAX_CATALOGUE_BYTES = 2 * 1024 * 1024
AUTH_MODES = {
    "bearer": "Bearer token", "header": "API key header",
    "query": "API key query parameter", "none": "No authentication",
}
CATALOGUE_FIELDS = (
    ("catalogue_route", "Catalogue route", "/api/products"),
    ("products_path", "Product list path", "data.products or $"),
    ("product_id_path", "Product ID field", "id"),
    ("product_name_path", "Product name field", "name"),
    ("stock_path", "Available stock field", "stock.available"),
    ("price_path", "Wholesale price field (optional)", "price"),
    ("currency_path", "Currency field (optional)", "currency"),
)
ORDER_FIELDS = (
    ("order_route", "Order route", "/api/orders"),
    ("order_product_field", "Product ID request field", "product_id"),
    ("order_quantity_field", "Quantity request field", "quantity"),
    ("order_reference_field", "Order reference field or header name", "external_order_id"),
    ("delivery_path", "Delivery response path", "data.items"),
    ("delivery_fields", "Fields inside each delivered item (optional)", "code or email,password"),
    ("success_path", "Success response field (optional)", "success or data.status"),
    ("success_value", "Expected success value (optional)", "true or completed"),
    ("returned_reference_path", "Returned order reference path (optional)", "data.external_order_id"),
    ("order_code_path", "Supplier order ID path (optional)", "data.order_id"),
)
FIELD_NAME = re.compile(r"[A-Za-z0-9_-]{1,80}")
RESPONSE_PATH = re.compile(r"\$|[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
REQUIRED_PATHS = {"products_path", "product_id_path", "product_name_path", "stock_path"}
RESERVED_HEADERS = {
    "authorization", "host", "content-type", "content-length", "connection", "cookie",
    "transfer-encoding", "proxy-authorization", "forwarded", "x-forwarded-for", "x-forwarded-host",
}


def custom_settings(supplier: dict) -> dict:
    value = supplier.get("custom_api")
    return value if isinstance(value, dict) else {}


def settings_from_form(form) -> dict:
    fields = [key for key, _, _ in (*CATALOGUE_FIELDS, *ORDER_FIELDS)]
    fields += ["auth_mode", "auth_name", "order_format", "reference_location", "product_id_type"]
    return {key: str(form.get("custom_" + key) or "").strip() for key in fields}


def custom_endpoint(supplier: dict, route_field: str = "catalogue_route") -> tuple[str, list[tuple[str, str]]]:
    base = urlsplit(str(supplier.get("base_url") or "").strip())
    if base.scheme != "https" or not base.hostname or base.username is not None or base.password is not None:
        raise ValueError("Custom APIs require an HTTPS base URL without credentials.")
    if base.query or base.fragment:
        raise ValueError("Use a base URL without a query or fragment. Put query parameters in the API route.")
    route_text = str(custom_settings(supplier).get(route_field) or "")
    route = urlsplit(route_text)
    if (not route.path or route.fragment or len(route_text) > 640 or route_text.startswith("//")
            or any(char in route_text for char in "\\{}") or any(char.isspace() for char in route_text)):
        label = "Order route" if route_field == "order_route" else "Catalogue route"
        raise ValueError(f"{label} needs an actual path or HTTPS URL with its optional query parameters.")
    endpoint = urlsplit(urljoin(base.geturl().rstrip("/") + "/", route_text))
    if endpoint.netloc.lower() != base.netloc.lower() or endpoint.scheme != base.scheme:
        raise ValueError("The API route must stay on the configured vendor domain.")
    url = urlunsplit((endpoint.scheme, endpoint.netloc, endpoint.path, "", ""))
    return url, parse_qsl(endpoint.query, keep_blank_values=True)


def validate_custom(supplier: dict) -> None:
    settings = custom_settings(supplier)
    custom_endpoint(supplier)
    auth = settings.get("auth_mode") or "bearer"
    if auth not in AUTH_MODES:
        raise ValueError("Choose a supported catalogue authentication method.")
    if auth in {"header", "query"}:
        name = settings.get("auth_name") or ("X-API-Key" if auth == "header" else "key")
        if not FIELD_NAME.fullmatch(name):
            raise ValueError("Enter a valid API key header or query parameter name.")
        if auth == "header" and name.lower() in RESERVED_HEADERS:
            raise ValueError("Use the vendor's API key header, or select Bearer token for Authorization.")
    for key, label, _ in CATALOGUE_FIELDS[1:]:
        value = settings.get(key) or ""
        if (value or key in REQUIRED_PATHS) and (len(value) > 200 or not RESPONSE_PATH.fullmatch(value)):
            raise ValueError(f"{label} needs a field path such as data.items, or $ for the entire response.")
    if settings.get("order_format") == MAPPED_ORDER:
        validate_mapped_order(supplier)


def validate_mapped_order(supplier: dict) -> None:
    settings = custom_settings(supplier)
    custom_endpoint(supplier, "order_route")
    product = settings.get("order_product_field") or ""
    quantity = settings.get("order_quantity_field") or ""
    reference = settings.get("order_reference_field") or ""
    if not all(FIELD_NAME.fullmatch(name) for name in (product, quantity, reference)):
        raise ValueError("Enter the order's product ID, quantity and order reference field names.")
    reference_location = settings.get("reference_location") or "body"
    if reference_location not in {"body", "header"} or (settings.get("product_id_type") or "text") not in {"text", "integer"}:
        raise ValueError("Choose a valid reference location and product ID type.")
    if product == quantity or (reference_location == "body" and reference in {product, quantity}):
        raise ValueError("Order JSON field names must be different.")
    if reference_location == "header" and reference.lower() in RESERVED_HEADERS | {"accept", "x-api-key"}:
        raise ValueError("Use the supplier's order reference header. It must differ from authentication and HTTP headers.")
    if reference_location == "header" and settings.get("auth_mode") == "header" and reference.lower() == (settings.get("auth_name") or "X-API-Key").lower():
        raise ValueError("The order reference header must differ from the API key header.")
    paths = [settings.get("delivery_path") or ""]
    paths.extend(value.strip() for value in (settings.get("delivery_fields") or "").split(",") if value.strip())
    paths.extend(settings[key] for key in ("success_path", "returned_reference_path", "order_code_path") if settings.get(key))
    if len(paths) > 8 or any(len(path) > 200 or not RESPONSE_PATH.fullmatch(path) for path in paths):
        raise ValueError("Enter the delivery response path and valid JSON field paths such as data.items.")
    if bool(settings.get("success_path")) != bool(settings.get("success_value")):
        raise ValueError("Enter both the success response field and its expected value, or leave both blank.")


def field_value(data, path: str):
    if path == "$":
        return data
    if not path:
        return None
    for key in path.split("."):
        if isinstance(data, dict):
            data = data.get(key)
        elif isinstance(data, list) and key.isascii() and key.isdigit() and len(key) <= 6 and int(key) < len(data):
            data = data[int(key)]
        else:
            return None
    return data


def _authenticated_request(supplier: dict, route_field: str) -> tuple[str, dict]:
    url, params = custom_endpoint(supplier, route_field)
    settings = custom_settings(supplier)
    mode = settings.get("auth_mode") or "bearer"
    key = str(supplier.get("api_key") or "").strip()
    name = settings.get("auth_name")
    headers = {"Accept": "application/json"}
    if mode == "bearer":
        headers["Authorization"] = f"Bearer {key}"
    elif mode == "header":
        headers[name or "X-API-Key"] = key
    elif mode == "query":
        name = name or "key"
        params = [(param, value) for param, value in params if param != name] + [(name, key)]
    return url, {"headers": headers, "params": params, "allow_redirects": False}


def custom_catalogue_request(supplier: dict) -> tuple[str, dict]:
    return _authenticated_request(supplier, "catalogue_route")


def custom_order_request(supplier: dict, product_id: str, quantity: int, order_id: str) -> tuple[str, dict]:
    settings = custom_settings(supplier)
    url, options = _authenticated_request(supplier, "order_route")
    product = product_id
    if settings.get("product_id_type") == "integer":
        if not re.fullmatch(r"[0-9]{1,20}", product_id):
            raise ValueError("This vendor expects a numeric product ID.")
        product = int(product_id)
    body = {settings["order_product_field"]: product, settings["order_quantity_field"]: quantity}
    if settings.get("reference_location") == "header":
        options["headers"][settings["order_reference_field"]] = order_id
    else:
        body[settings["order_reference_field"]] = order_id
    return url, {**options, "json": body}


def mapped_delivery(supplier: dict, payload, reference: str) -> tuple[bool, list[str], str]:
    settings = custom_settings(supplier)
    code = field_value(payload, settings.get("order_code_path", ""))
    order_code = str(code)[:160] if type(code) in (str, int) else ""
    reference_path = settings.get("returned_reference_path")
    if reference_path and field_value(payload, reference_path) != reference:
        return False, [], order_code
    if isinstance(payload, dict) and (payload.get("success") is False or payload.get("ok") is False):
        return False, [], order_code
    success_path = settings.get("success_path")
    if success_path:
        configured = settings["success_value"]
        try:
            expected = json.loads(configured)
        except ValueError:
            expected = configured
        actual = field_value(payload, success_path)
        if type(expected) not in (str, int, float, bool) or type(actual) is not type(expected) or actual != expected:
            return False, [], order_code

    delivery = field_value(payload, settings["delivery_path"])
    records = delivery if isinstance(delivery, list) else [delivery]
    paths = [path.strip() for path in (settings.get("delivery_fields") or "").split(",") if path.strip()]
    items = []
    for record in records:
        parts = [field_value(record, path) for path in paths] if paths else [record]
        if all(isinstance(part, str) and part.strip() for part in parts):
            items.append("\n".join(part.strip() for part in parts))
    return True, items, order_code

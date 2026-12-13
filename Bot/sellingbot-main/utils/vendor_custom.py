"""Owner-configured HTTP JSON catalogue routes and field mappings."""

import re
from urllib.parse import parse_qsl, urljoin, urlsplit, urlunsplit

CUSTOM_JSON = "custom-json"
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
    fields = [key for key, _, _ in CATALOGUE_FIELDS] + ["auth_mode", "auth_name", "order_format"]
    return {key: str(form.get("custom_" + key) or "").strip() for key in fields}


def custom_endpoint(supplier: dict) -> tuple[str, list[tuple[str, str]]]:
    base = urlsplit(str(supplier.get("base_url") or "").strip())
    if base.scheme != "https" or not base.hostname or base.username is not None or base.password is not None:
        raise ValueError("Custom catalogues require an HTTPS base URL without credentials.")
    if base.query or base.fragment:
        raise ValueError("Use a base URL without a query or fragment. Put query parameters in the catalogue route.")
    route_text = str(custom_settings(supplier).get("catalogue_route") or "")
    route = urlsplit(route_text)
    if (not route.path or route.fragment or len(route_text) > 640 or route_text.startswith("//")
            or "\\" in route_text or any(char.isspace() for char in route_text)):
        raise ValueError("Enter a catalogue path or HTTPS URL with its optional query parameters.")
    endpoint = urlsplit(urljoin(base.geturl().rstrip("/") + "/", route_text))
    if endpoint.netloc.lower() != base.netloc.lower() or endpoint.scheme != base.scheme:
        raise ValueError("The catalogue route must stay on the configured vendor domain.")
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


def custom_catalogue_request(supplier: dict) -> tuple[str, dict]:
    url, params = custom_endpoint(supplier)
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

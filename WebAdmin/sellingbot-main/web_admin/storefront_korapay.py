"""Kora hosted checkout and server-side verification of website NGN invoices."""
import hashlib
import hmac
import json
import logging
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import requests
from pymongo import ReturnDocument

from web_admin import storefront_guest, storefront_payments

logger = logging.getLogger(__name__)
METHOD = "korapay"
CHARGES = "https://api.korapay.com/merchant/api/v1/charges"
CHECKOUT_HOST = "checkout.korapay.com"
REFERENCE = re.compile(r"SMK-((?:GS|WEB)-[0-9A-F]{32})")
RETURN_PATH = "/payments/korapay/return"
WEBHOOK_PATH = "/payments/korapay/webhook"
UNPAID = ("web_payment_open", "web_payment_expired")
RETRY_AFTER = timedelta(minutes=2)


def secret_key(config):
    key = config.get("SHOP_KORAPAY_SECRET", "")
    return key if key.startswith("sk_live_") else ""


def method(config, account, rate):
    if (not account or account.get("country") != "NG" or not secret_key(config)
            or not config.get("SHOP_KORAPAY_ENABLED") or not config["SHOP_URL"].startswith("https://")):
        return None
    try:
        ngn = Decimal(str(rate))
        if not ngn.is_finite() or not Decimal("0.0001") <= ngn <= Decimal("10000000"):
            return None
    except (InvalidOperation, ValueError):
        return None
    return {"id": METHOD, "label": "KoraPay · Pay in naira", "kind": METHOD,
            "unit": "NGN", "rate": str(ngn)}


def invoice_filter(ref_id):
    return {"_id": ref_id, "method": METHOD, "web_deposit": True,
            "korapay_started_at": {"$exists": True}}


def invoice_id(reference):
    match = REFERENCE.fullmatch(reference) if isinstance(reference, str) else None
    return match[1] if match else None


def valid_checkout_url(url):
    if not isinstance(url, str) or not url.isascii() or any(c.isspace() or c == "\\" for c in url):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.netloc == CHECKOUT_HOST and parsed.path.startswith("/") and not parsed.fragment:
            return url
    except ValueError:
        pass
    return None


def provider_call(config, verb, path, **kwargs):
    key = secret_key(config)
    if not key:
        raise storefront_payments.DepositError("KoraPay is temporarily unavailable.")
    try:
        with requests.request(verb, CHARGES + path, headers={"Authorization": "Bearer " + key},
                              timeout=(3, 7), allow_redirects=False, **kwargs) as response:
            if verb == "GET" and response.status_code == 404:
                return None
            if not 200 <= response.status_code < 300:
                logger.warning("KoraPay %s returned HTTP %s", verb, response.status_code)
                raise storefront_payments.DepositError("KoraPay could not complete this request. Try again shortly.")
            payload = response.json()
            result = payload.get("data") if isinstance(payload, dict) and payload.get("status") is True else None
            if not isinstance(result, dict):
                raise storefront_payments.DepositError("KoraPay did not confirm the request. Try again shortly.")
            return result
    except requests.RequestException as error:
        logger.warning("KoraPay %s failed (%s)", verb, type(error).__name__)
        raise storefront_payments.DepositError("KoraPay could not be reached. Try again shortly.") from error


def start_checkout(db, config, row, account, now):
    if (row["status"] != "web_payment_open" or row["web_pay_before"] <= now.timestamp()
            or not method(config, account, row["web_method"].get("rate"))):
        raise storefront_payments.DepositError("This KoraPay payment window is closed or unavailable.")
    if valid_checkout_url(row.get("korapay_checkout_url")):
        return
    ref_id = row["ref_id"]
    reference = "SMK-" + ref_id
    if invoice_id(reference) != ref_id:
        raise storefront_payments.DepositError("This KoraPay payment reference is unavailable.")
    if not account.get("_id"):
        raise storefront_payments.DepositError("Sign in to continue with KoraPay.")
    amount = Decimal(row["web_pay_amount"])
    if not amount.is_finite() or amount < Decimal("0.01"):
        raise storefront_payments.DepositError("The payment amount is too small for KoraPay.")
    expires = now + timedelta(seconds=45)
    rows = db.pending_payments
    claimed = rows.find_one_and_update({
        "_id": row["_id"], "method": METHOD, "status": "web_payment_open",
        "web_pay_before": {"$gt": now.timestamp()}, "korapay_checkout_url": None,
        "$or": [{"korapay_init_until": None}, {"korapay_init_until": {"$lte": now}}],
    }, {"$set": {"korapay_init_until": expires, "korapay_check_at": now + RETRY_AFTER},
        "$min": {"korapay_started_at": now}}, return_document=ReturnDocument.AFTER)
    if not claimed:
        return
    lock = {"_id": row["_id"], "korapay_init_until": claimed["korapay_init_until"]}
    try:
        base = config["SHOP_URL"].rstrip("/")
        response = provider_call(config, "POST", "/initialize", json={
            "amount": float(amount), "currency": "NGN", "reference": reference,
            "customer": {"email": account["_id"]}, "merchant_bears_cost": True,
            "redirect_url": base + RETURN_PATH, "notification_url": base + WEBHOOK_PATH,
        })
        url = valid_checkout_url(response.get("checkout_url"))
        if response.get("reference") != reference or not url:
            raise storefront_payments.DepositError("KoraPay returned invalid checkout details. Try again shortly.")
        rows.update_one(lock, {"$set": {"korapay_checkout_url": url}})
    finally:
        rows.update_one(lock, {"$unset": {"korapay_init_until": ""}})


def authentic_event(config, payload, signature):
    key = secret_key(config)
    data = payload.get("data") if isinstance(payload, dict) else None
    if not key or not isinstance(data, dict) or not re.fullmatch(r"[0-9a-f]{64}", signature):
        return False
    message = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    expected = hmac.new(key.encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def settle(db, shop, row, now):
    if row.get("pay_type") == storefront_guest.PAY_TYPE:
        return storefront_guest.settle_payment(db, row, now, shop=shop)
    return storefront_payments.settle_deposit(db, row, now)


def verify_payment(db, shop, config, row, now):
    """Apply at most one verified charge to the invoice that created it."""
    if not row or row.get("method") != METHOD or not row.get("korapay_started_at"):
        return False
    status = row["status"]
    if status in {"web_payment_verified", "completed"}:
        return settle(db, shop, row, now)
    if status not in UNPAID:
        return False
    reference = "SMK-" + row["ref_id"]
    if invoice_id(reference) != row["ref_id"]:
        return False
    result = provider_call(config, "GET", "/" + reference)
    if not result or result.get("status") != "success":
        return False
    try:
        expected = Decimal(row["web_pay_amount"])
        amount = Decimal(str(result["amount"]))
        paid = Decimal(str(result["amount_paid"]))
        accepted = Decimal(str(result.get("amount_accepted", paid)))
        matched = (result.get("reference") == reference and result.get("currency") == "NGN"
                   and result.get("transaction_status", "success") == "success"
                   and expected.is_finite() and expected > 0 and amount == paid == accepted == expected)
    except (InvalidOperation, TypeError, ValueError, KeyError):
        matched = False
    match = {**invoice_filter(row["ref_id"]), "status": {"$in": UNPAID}}
    rows = db.pending_payments
    if not matched:
        if rows.update_one({**match, "korapay_needs_review": {"$ne": True}},
                           {"$set": {"korapay_needs_review": True}}).modified_count:
            logger.warning("KoraPay amount, currency, or reference requires review for %s", row["ref_id"])
        raise storefront_payments.DepositError("The KoraPay payment details do not match this invoice. Contact support with your reference.")
    verified = rows.find_one_and_update(match, {"$set": {
        "status": "web_payment_verified", "confirmed_at": now, "payment_verification_source": METHOD,
        "korapay_verified_reference": reference,
    }, "$unset": {"korapay_needs_review": ""}}, return_document=ReturnDocument.AFTER)
    if not verified:
        verified = rows.find_one(invoice_filter(row["ref_id"]))
    return settle(db, shop, verified, now) if verified else False


def wake_payment(db, reference, now):
    ref_id = invoice_id(reference)
    if ref_id:
        db.pending_payments.update_one({**invoice_filter(ref_id), "status": {"$in": UNPAID}},
                                       {"$min": {"korapay_check_at": now}})


def retry_due(db, shop, config, now):
    rows = db.pending_payments
    for row in rows.find({"method": METHOD, "status": "web_payment_verified", "pay_type": "wallet"}).limit(10):
        settle(db, shop, row, now)
    if not secret_key(config):
        return
    for _ in range(3):
        row = rows.find_one_and_update({
            "method": METHOD, "status": {"$in": UNPAID}, "korapay_check_at": {"$lte": now},
            "korapay_started_at": {"$gte": now - timedelta(days=7)},
        }, {"$set": {"korapay_check_at": now + RETRY_AFTER}},
            sort=[("korapay_check_at", 1)], return_document=ReturnDocument.AFTER)
        if not row:
            return
        try:
            verify_payment(db, shop, config, row, now)
        except storefront_payments.DepositError:
            continue

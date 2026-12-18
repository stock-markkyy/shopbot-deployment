"""Website deposits and shared-wallet settlement."""
import asyncio
import logging
import re
import secrets
from decimal import Decimal, InvalidOperation, ROUND_UP

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure

from utils.wallet_audit import change_wallet, event_id

logger = logging.getLogger(__name__)
METHODS_KEY = "storefront_payment_methods"
REVIEW = "web_payment_submitted"
MANUAL_GUEST_HOLD_MINUTES = 30
HASH_GRACE_SECONDS = 3600
VERIFY_TIMEOUT_SECONDS = 14
CHECK_BUFFER_SECONDS = VERIFY_TIMEOUT_SECONDS + 16
MINOR = Decimal("0.01")
MICRO = Decimal("0.000001")
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
TX_HASH = re.compile(r"0x[0-9a-fA-F]{64}")
REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:+@-]{3,127}")
FORM_ID = re.compile(r"[a-f0-9]{32}")
CUSTOM_ID = re.compile(r"[a-f0-9]{16}")


class DepositError(ValueError):
    pass


def ensure_deposit_indexes(db):
    rows = db.pending_payments
    for name in ("web_open_amount", "web_proof_key"):
        rows.create_index(name, unique=True, sparse=True)
    rows.create_index("web_pay_before", partialFilterExpression={"web_open_amount": {"$exists": True}})
    try:
        # Same indexes used by the Telegram bot, so both surfaces claim the same transaction.
        existing = rows.index_information()
        for field, name in (("usdt_transaction_hash", "uniq_usdt_transaction_hash_nonempty"),
                            ("usdt_txn_hash_key", "uniq_usdt_txn_hash_key_nonempty")):
            condition = {field: {"$type": "string", "$gt": ""}}
            index = existing.get(name, {})
            if index.get("key") != [(field, 1)] or not index.get("unique") or index.get("partialFilterExpression") != condition:
                rows.create_index(field, unique=True, name=name, partialFilterExpression=condition)
    except OperationFailure:
        logger.warning("Website crypto deposits disabled until the shared USDT transaction index is available")
        return False
    return True


def parse_manual_methods(form):
    fields = [form.getlist(f"web_method_{field}[]") for field in ("id", "label", "unit", "rate", "instructions")]
    if len({len(values) for values in fields}) != 1:
        raise DepositError("Reload Payment Settings and enter the website methods again.")
    methods = {}
    for key, label, unit, rate, instructions in zip(*fields):
        label, unit, rate, instructions = (label.strip(), unit.strip().upper(), rate.strip(), instructions.strip())
        if not any((label, unit, rate, instructions)):
            continue
        if not label or len(label) > 60 or not re.fullmatch(r"[A-Z][A-Z0-9]{1,9}", unit) or not 1 <= len(instructions) <= 2000:
            raise DepositError("Each website method needs a name, currency or token code, and payment instructions.")
        if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6})?", rate) or Decimal(rate) <= 0:
            raise DepositError(f"Enter a positive rate for {label}.")
        key = key if CUSTOM_ID.fullmatch(key) else secrets.token_hex(8)
        if key in methods:
            raise DepositError("Remove the duplicate website payment method and save again.")
        methods[key] = {"id": key, "label": label, "unit": unit, "rate": rate, "instructions": instructions}
    return list(methods.values())


def deposit_methods(settings, manual, *, crypto_ready):
    methods = {}
    for key, label in (("bep20", "BNB Smart Chain (BEP20)"), ("polygon", "Polygon PoS")):
        config = settings.get("usdt_" + key, {})
        address = str(config.get("wallet_address") or "").strip()
        if crypto_ready and config.get("enabled") and ADDRESS.fullmatch(address) and int(address, 16) > 0:
            methods[key] = {"id": key, "label": "USDT · " + label, "kind": "crypto", "network": key,
                            "network_label": label, "destination": address, "unit": "USDT"}
    config = settings.get("binance", {})
    if config.get("enabled") and config.get("binance_pay_id"):
        methods["binance"] = {"id": "binance", "label": "Binance Pay", "kind": "manual", "unit": "USDT",
                              "rate": "1", "destination": config["binance_pay_id"],
                              "instructions": "Send USDT through Binance Pay to the Pay ID below. Then enter your Binance Pay transaction ID."}
    for method in manual if isinstance(manual, list) else []:
        methods[method["id"]] = dict(method, kind="manual")
    return methods


def deposit_minimum(settings):
    try:
        minimum = Decimal(str(settings.get("wallet_limits", {}).get("min_usdt", "1")))
        if minimum.is_finite() and minimum > 0:
            return minimum.quantize(MINOR, rounding=ROUND_UP)
    except (InvalidOperation, TypeError, ValueError):
        pass
    return Decimal("1.00")


def find_deposit(db, ref_id, user_id):
    return db.pending_payments.find_one({"_id": ref_id, "user_id": user_id, "web_deposit": True, "pay_type": "wallet"})


def create_deposit(db, *, form_id, user_id, method, amount_text, minimum, now, timeout_minutes):
    if not FORM_ID.fullmatch(form_id):
        raise DepositError("Reload the deposit form and try again.")
    ref_id = "WEB-" + form_id.upper()
    existing = find_deposit(db, ref_id, user_id)
    if existing:
        return existing
    if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?", amount_text):
        raise DepositError("Enter a USDT amount with up to two decimal places.")
    amount = Decimal(amount_text).quantize(MINOR)
    if amount < minimum:
        raise DepositError(f"The minimum deposit is {minimum:.2f} USDT.")
    row = {"_id": ref_id, "ref_id": ref_id, "user_id": user_id, "pay_type": "wallet",
           "load_amount": float(amount)}
    return create_payment_quote(db, row, method, amount, now, timeout_minutes,
                                owner={"user_id": user_id, "pay_type": "wallet"})


def create_payment_quote(db, row, method, amount, now, timeout_minutes, *, owner):
    start = int(now.timestamp())
    # Expired quotes no longer occupy an amount. The old invoice can still be checked
    # using the transaction timestamp and its original payment window.
    crypto = method["kind"] == "crypto"
    unique_amount = crypto or method["id"] == "binance"
    if unique_amount:
        db.pending_payments.update_many(
            {"web_pay_before": {"$lte": start}, "web_open_amount": {"$exists": True}},
            {"$unset": {"web_open_amount": ""}},
        )
    row.update(web_deposit=True, method=method["id"], web_method=method, status="web_payment_open",
               currency="usdt", expected_usdt=float(amount), created_at=start,
               web_pay_before=start + timeout_minutes * 60)
    for _ in range(12 if unique_amount else 1):
        if unique_amount:
            # Leave the bot's 3-decimal transfer amounts in their own range.
            millistep, microstep = divmod(secrets.randbelow(10 * 999), 999)
            suffix = millistep * 1000 + microstep + 1
            total = amount.quantize(MINOR, rounding=ROUND_UP) + suffix * MICRO
            scope = method["network"] if crypto else "binance"
            row.update(web_open_amount=f"{scope}:{total:.6f}", web_pay_amount=f"{total:.6f}")
            if crypto:
                row["usdt_network"] = scope
        else:
            total = (amount * Decimal(method["rate"])).quantize(MINOR, rounding=ROUND_UP)
            row["web_pay_amount"] = f"{total:.2f}"
        try:
            db.pending_payments.insert_one(row)
            return row
        except DuplicateKeyError:
            existing = db.pending_payments.find_one({"_id": row["_id"], "web_deposit": True, **owner})
            if existing:
                return existing
    raise DepositError("A payment reference couldn’t be reserved. Reload and try again.")


def settle_deposit(db, row, now):
    if not row or row.get("pay_type") != "wallet":
        return False
    if row["status"] == "completed":
        return True
    if row["status"] != "web_payment_verified":
        return False
    ref_id, uid, delta = row["ref_id"], row["user_id"], row["load_amount"]
    reference = "topup-" + ref_id
    if not change_wallet(db, uid, "usdt", delta, reference=reference, source="storefront_topup"):
        return False
    db.pending_payments.update_one(
        {"_id": row["_id"], "status": "web_payment_verified"},
        {"$set": {"status": "completed", "wallet_credited_at": now,
                  "wallet_event_id": event_id(uid, "usdt", reference), "wallet_event_delta": delta},
         "$unset": {"web_open_amount": ""}},
    )
    return True


def proof_query(row):
    statuses = ["web_payment_open"]
    if (row.get("guest_stock_held") or row.get("bulk_shortage") or row.get("manual_minutes") or row.get("manual_hours")) and row.get("pay_type") == "guest_order":
        statuses.append("web_payment_expired")
    return {"_id": row["_id"], "status": {"$in": statuses}}


def submit_manual(db, row, reference, now):
    if not REFERENCE.fullmatch(reference):
        raise DepositError("Enter the transaction reference shown by your payment provider.")
    db.pending_payments.update_one(
        proof_query(row),
        {"$set": {"status": REVIEW, "web_reference": reference, "web_submitted_at": now}},
    )


def manual_settlement_fields(db, row, reference):
    """Claim the independently verified provider reference when the review commits."""
    if not REFERENCE.fullmatch(reference):
        raise DepositError("Enter the transaction ID shown in the receiving account.")
    key = reference.casefold()
    legacy_ref = {"$regex": f"^{re.escape(reference)}$", "$options": "i"}
    rows = db.pending_payments
    try:
        rows.create_index("manual_verified_reference", unique=True, sparse=True)
    except OperationFailure as error:
        raise DepositError("Manual payment reference checks are unavailable.") from error
    if rows.find_one({"_id": {"$ne": row["_id"]}, "status": {"$in": ["approved", "completed", "web_payment_verified"]},
                      "$or": [{"upi_txn_id": legacy_ref},
                              {"web_reference": legacy_ref, "web_method.kind": "manual", "method": {"$ne": "binance"}}]},
                     {"_id": 1}):
        raise DepositError("That transaction is already assigned to another payment.")
    return {"manual_verified_reference": key, "payment_verification_source": "provider_statement"}


def binance_settlement_fields(db, row, reference, *, settings, deadline):
    from utils.binance_pay import check_binance_pay_received_detailed

    if not REFERENCE.fullmatch(reference):
        raise DepositError("Enter the Binance Pay transaction ID shown in the receiving account.")
    try:
        created = float(row["created_at"])
    except (KeyError, TypeError, ValueError) as error:
        raise DepositError("The payment creation time could not be verified.") from error
    expected = row.get("web_pay_amount") or (row.get("payment_details") or {}).get("binance_unique_usdt") or row.get("unique_usdt") or row.get("expected_usdt")

    async def fetch():
        return await asyncio.wait_for(check_binance_pay_received_detailed(
            expected, created, transaction_id=reference, expires_at=deadline, settings=settings,
        ), timeout=20)

    try:
        result = asyncio.run(fetch())
    except TimeoutError as error:
        raise DepositError("Binance Pay verification timed out. Try again in a moment.") from error
    if not result.found:
        raise DepositError("No matching incoming payment was verified in Binance Pay. Check the transaction ID and API setup.")
    tx_id = result.transaction["transactionId"].casefold()
    rows = db.pending_payments
    try:
        rows.create_index("binance_transaction_id", unique=True, sparse=True)
    except OperationFailure as error:
        raise DepositError("Binance Pay transaction uniqueness could not be verified.") from error
    if rows.find_one({"_id": {"$ne": row["_id"]},
                      "binance_transaction_id": {"$regex": f"^{re.escape(tx_id)}$", "$options": "i"}}, {"_id": 1}):
        raise DepositError("That Binance Pay transaction is already assigned to another payment.")
    return {"binance_transaction_id": tx_id, "binance_auto_verified": True,
            "payment_verification_source": "binance_pay_history"}


def review_deposit(db, row, *, approve, reviewer, now, settle=settle_deposit,
                   verified_reference="", provider_checked=False, binance_settings=None):
    if approve and row["status"] in {"web_payment_verified", "completed"}:
        return settle(db, row, now)
    fields = {"status": "web_payment_verified" if approve else "rejected",
              "reviewed_at": now, "reviewed_by": reviewer}
    update = {"$set": fields}
    if row["status"] != REVIEW:
        return False
    if approve:
        if verified_reference.casefold() != str(row.get("web_reference") or "").casefold():
            raise DepositError("The receiving account transaction ID must match the reference on this payment.")
        if row["method"] == "binance":
            fields.update(binance_settlement_fields(db, row, verified_reference,
                                                   settings=binance_settings, deadline=row["web_pay_before"]))
        else:
            if not provider_checked:
                raise DepositError("Confirm the incoming payment in the receiving account before approving.")
            fields.update(manual_settlement_fields(db, row, verified_reference))
    update["$unset"] = {"web_proof_key": "", "web_open_amount": ""}
    try:
        reviewed = db.pending_payments.find_one_and_update(
            {"_id": row["_id"], "status": REVIEW}, update, return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError as error:
        raise DepositError("That transaction is already assigned to another payment.") from error
    if not reviewed:
        return False
    if not approve and reviewed.get("guest_stock_held"):
        from utils.stock_reservations import release_stock
        release_stock(db, reviewed["ref_id"], reviewed["guest_product_name"])
    return settle(db, reviewed, now) if approve else True


def verify_transfer(row, txn_hash):
    from utils.bscscan import verify_usdt_tx_hash_detailed

    async def check():
        return await asyncio.wait_for(
            verify_usdt_tx_hash_detailed(txn_hash, row["web_pay_amount"],
                wallet_address=row["web_method"]["destination"], network=row["usdt_network"],
                min_timestamp=row["created_at"], amount_tolerance=0),
            timeout=VERIFY_TIMEOUT_SECONDS,
        )

    try:
        return asyncio.run(check())
    except TimeoutError as error:
        raise DepositError("The network check took too long. Try checking this transfer again in a moment.") from error


def verify_crypto(db, row, txn_hash, *, find_used_hash, now, settle=settle_deposit):
    if row["status"] in {"web_payment_verified", "completed"}:
        return settle(db, row, now)
    if row["status"] not in {"web_payment_open", "web_payment_expired"}:
        return False
    txn_hash = txn_hash.lower()
    if not TX_HASH.fullmatch(txn_hash):
        raise DepositError("Enter the complete transaction hash starting with 0x.")
    if find_used_hash(db, txn_hash, exclude_ref_id=row["ref_id"]):
        raise DepositError("That transfer has already been used.")
    # Late proof is valid only for a transfer inside the original window.
    eligible = proof_query(row)
    update = {"$set": {"web_last_hash": txn_hash}}
    if (row.get("guest_stock_held") or row.get("bulk_shortage") or row.get("manual_minutes") or row.get("manual_hours")) and row["status"] == "web_payment_open":
        # Guard an in-flight check across the cleanup deadline. A retry can
        # never hold inventory beyond one extra buffer or widen the pay window.
        deadline = row["web_pay_before"] + HASH_GRACE_SECONDS
        if now.timestamp() < deadline:
            update["$max"] = {"web_check_until": now.timestamp() + CHECK_BUFFER_SECONDS}
    db.pending_payments.update_one(eligible, update)
    result = verify_transfer(row, txn_hash)
    if not result.found or (result.tx or {}).get("finalized") is not True:
        raise DepositError("A confirmed transfer didn’t match yet. Check the network and exact amount, or try again after it confirms.")
    tx = result.tx or {}
    try:
        match = (str(tx.get("hash")).lower() == txn_hash
                 and Decimal(tx.get("value_usdt", "")) == Decimal(row["web_pay_amount"])
                 and row["created_at"] <= int(tx.get("timeStamp", "")) < row["web_pay_before"])
    except (InvalidOperation, TypeError, ValueError):
        match = False
    if not match:
        raise DepositError("The transfer amount or time doesn’t match this payment. Contact support with your payment reference.")
    try:
        verified = db.pending_payments.find_one_and_update(
            eligible,
            {"$set": {"status": "web_payment_verified", "confirmed_at": now, "usdt_auto_verified": True,
                      "usdt_transaction_hash": txn_hash, "usdt_finalized": True,
                      "usdt_transaction_amount": row["web_pay_amount"], "usdt_expected_amount": row["web_pay_amount"],
                      "usdt_match_type": "exact"}},
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError as error:
        raise DepositError("That transfer has already been used.") from error
    return settle(db, verified or db.pending_payments.find_one({"_id": row["_id"]}), now)

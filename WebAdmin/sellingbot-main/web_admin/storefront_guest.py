"""Accountless checkout settlement and stock delivery."""
import logging
import re
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from utils.stock_reservations import release_stock

logger = logging.getLogger(__name__)
PAY_TYPE = "guest_order"
REF = re.compile(r"GS-[A-F0-9]{32}")


def find_payment(db, ref_id):
    if REF.fullmatch(ref_id):
        return db.pending_payments.find_one({"_id": ref_id, "pay_type": PAY_TYPE})
    return None


def settle_payment(db, row, now, *, shop):
    """Keep capture and fulfillment separate so a paid purchase can recover."""
    if not row or row.get("pay_type") != PAY_TYPE or row["status"] not in {"web_payment_verified", "completed"}:
        return False
    ref = row["ref_id"]
    product = db.products.find_one({"_id": row["guest_product_key"]}, {"name": 1})
    order = {
        "order_id": ref, "guest_order": True, "user_id": 0, "order_source": "storefront_guest",
        "guest_email": row["guest_email"], "status": "guest_paid", "currency": "usdt",
        "amount_usdt": row["expected_usdt"], "quantity": row["guest_quantity"],
        "product_name": product["name"] if product else row["guest_product_name"], "method": row["method"],
        "payment_method": row["method"], "created_at": now, "paid_at": now,
        "stock_reservation_enabled": True,
    }
    if row.get("manual_minutes") or row.get("manual_hours"):
        order.update(status="manual_paid", manual_delivery=True, manual_minutes=row.get("manual_minutes") or row["manual_hours"] * 60,
                     stock_reservation_enabled=False, payment_verified_at=now)
    try:
        db.orders.update_one({"_id": ref, "guest_order": True}, {"$setOnInsert": order}, upsert=True)
    except DuplicateKeyError:
        if not db.orders.find_one({"_id": ref, "guest_order": True}, {"_id": 1}):
            raise
    db.pending_payments.update_one(
        {"_id": row["_id"], "status": "web_payment_verified"},
        {"$set": {"status": "completed", "guest_paid_at": now}},
    )
    if not order.get("manual_delivery"):
        deliver_paid_order(db, shop, ref)
    return True


def deliver_paid_order(db, shop, ref):
    order = shop.claim_order_delivery(db, ref, guest=True)
    if not order:
        return False
    token, name, quantity = order["delivery_lock_token"], order["product_name"], order["quantity"]
    try:
        db.orders.update_one({"_id": order["_id"], "delivery_lock_token": token},
                             {"$set": {"guest_retry_after": shop.utcnow() + timedelta(minutes=1)}})
        fulfillment = shop.fulfill_product_items(db, name, quantity, order_id=ref, reserve_pending=True)
        items = fulfillment.get("items") or []
        if fulfillment.get("uncertain"):
            db.orders.update_one(
                {"_id": order["_id"], "delivery_lock_token": token},
                {"$set": {"status": "guest_review", "supplier_outcome_uncertain": True}},
            )
            return False
        if len(items) != quantity:
            # Keep any units already held for this paid order.
            return False
        if not shop.update_order_status(db, ref, "delivered", items, delivery_token=token):
            return False
        release_stock(db, ref, name, discard=True)
        shop.attach_order_supplier_info(db, ref, fulfillment)
        return True
    except Exception as error:
        logger.warning("Guest delivery needs attention for %s (%s)", ref, type(error).__name__)
        return False
    finally:
        shop.clear_order_delivery_lock(db, ref, delivery_token=token)


def retry_pending_orders(db, shop):
    now = shop.utcnow()
    captured = db.pending_payments.find_one({"pay_type": PAY_TYPE, "status": "web_payment_verified"})
    if captured:
        settle_payment(db, captured, now, shop=shop)
        return
    order = db.orders.find_one(
        {"status": "guest_paid", "guest_order": True,
         "$or": [{"guest_retry_after": {"$exists": False}}, {"guest_retry_after": {"$lte": now}}]},
        {"order_id": 1}, sort=[("guest_retry_after", 1), ("created_at", 1)],
    )
    if order:
        deliver_paid_order(db, shop, order["order_id"])

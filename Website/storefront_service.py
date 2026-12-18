"""Public Website service. WebAdmin and the bot use their own entry points."""

import os
import threading
import time

from utils.data_guard import GuardedDatabase, work_guard
from web_admin import app as shop
from web_admin import storefront_korapay as korapay
from web_admin.buyer_api import ensure_api_indexes
from web_admin.storefront import SHOP_PATH, create_storefront_app, log_email_setup, redirect_storefront_path
from web_admin.storefront_auth import TELEGRAM_CALLBACK_PATH
from web_admin.storefront_guest import retry_pending_orders


def retry_guest_orders(storefront):
    while True:
        try:
            with storefront.app_context(), work_guard(storefront.db):
                retry_pending_orders(storefront.db, shop)
        except Exception as error:
            storefront.logger.error("Website order retries unavailable (%s)", type(error).__name__)
        time.sleep(10)


def retry_korapay(storefront):
    while True:
        try:
            with storefront.app_context(), work_guard(storefront.db):
                korapay.retry_due(storefront.db, shop, storefront.config, shop.utcnow())
        except Exception as error:
            storefront.logger.warning("KoraPay recovery will retry (%s)", type(error).__name__)
        time.sleep(15)


def create_app(*, start_worker=True):
    db = GuardedDatabase(shop._connect_db())
    ensure_api_indexes(db)
    storefront = create_storefront_app(
        db, shop, mount="", telegram_callback_path=SHOP_PATH + TELEGRAM_CALLBACK_PATH,
        next_frontend=os.getenv("STOREFRONT_NEXT_FRONTEND") == "1",
    )
    log_email_setup(storefront)

    @storefront.get("/healthz")
    def healthcheck():
        return {"status": "ok"}

    @storefront.get(SHOP_PATH, defaults={"path": ""}, strict_slashes=False)
    @storefront.get(f"{SHOP_PATH}/<path:path>")
    def legacy_shop(path):
        return redirect_storefront_path("", path)

    if start_worker:
        if korapay.secret_key(storefront.config):
            threading.Thread(target=retry_korapay, args=(storefront,), daemon=True,
                             name="korapay-payments").start()
        from web_admin.shop_features import worker, order_mail_worker
        threading.Thread(target=order_mail_worker, args=(storefront, shop), daemon=True,
                         name="order-email").start()
        threading.Thread(target=worker, args=(storefront,shop), daemon=True, name="website-alerts").start()
        threading.Thread(target=retry_guest_orders, args=(storefront,), daemon=True,
                         name="website-order-retries").start()
    return storefront

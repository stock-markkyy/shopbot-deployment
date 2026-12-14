"""Public Website service. WebAdmin and the bot use their own entry points."""

import threading
import time

from flask import Flask, redirect
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from utils.data_guard import GuardedDatabase, work_guard
from web_admin import app as shop
from web_admin.buyer_api import ensure_api_indexes
from web_admin.storefront import SHOP_PATH, create_storefront_app, log_email_setup
from web_admin.storefront_guest import retry_pending_orders


def retry_guest_orders(storefront):
    while True:
        try:
            with storefront.app_context(), work_guard(storefront.db):
                retry_pending_orders(storefront.db, shop)
        except Exception as error:
            storefront.logger.error("Website order retries unavailable (%s)", type(error).__name__)
        time.sleep(10)


def create_app(*, start_worker=True):
    db = GuardedDatabase(shop._connect_db())
    ensure_api_indexes(db)
    storefront = create_storefront_app(db, shop)
    log_email_setup(storefront)

    public = Flask(__name__, static_folder=None)

    @public.get("/")
    def index():
        return redirect(f"{SHOP_PATH}/")

    @public.get("/healthz")
    def healthcheck():
        return {"status": "ok"}

    public.wsgi_app = DispatcherMiddleware(public.wsgi_app, {SHOP_PATH: storefront})
    if start_worker:
        threading.Thread(target=retry_guest_orders, args=(storefront,), daemon=True,
                         name="website-order-retries").start()
    return public

"""Run with pytest and mongomock from sellingbot-main. No network or live data."""
import os
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

import mongomock
import pytest
from bson import ObjectId

# config reads settings on import. Supply only offline fixtures.
settings = mongomock.MongoClient()
settings.shopbot.runtime_config.insert_one({"key": "telegram_bot_token", "value": "test-only"})
with patch.dict(os.environ, MONGO_URI="mongodb://localhost", DB_NAME="shopbot"), \
        patch("pymongo.MongoClient", return_value=settings):
    from utils import bscscan as chain
from utils import binance_pay
from utils.data_guard import GuardedDatabase
from utils.stock_reservations import sweep_reservations
from web_admin import app as shop, buyer_api, storefront as sf, storefront_auth as auth
from web_admin import storefront_guest as guest, storefront_payments as pay

EMAIL = "buyer@example.test"
PASSWORD = secrets.token_hex(16)
TX = "0x" + "a" * 64
real_send_email = auth.send_email


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    global db, app, client, pid, checkout, mail
    for key, value in dict(STOREFRONT_SECRET_KEY=secrets.token_hex(32), STOREFRONT_URL="https://shop.example.test",
                           STOREFRONT_SMTP_HOST="example.test", STOREFRONT_FROM_EMAIL="shop@example.test").items():
        monkeypatch.setenv(key, value)
    methods = {"usdt_"+n: dict(enabled=True, wallet_address="0x"+"1"*40) for n in ["bep20", "polygon"]}
    methods["binance"] = dict(enabled=True, binance_pay_id="example")
    monkeypatch.setattr(shop, "get_payment_settings", lambda db: methods)
    mail = []
    for module in (auth, sf):
        monkeypatch.setattr(module, "send_email", lambda *args, **kwargs: mail.append(args[-1]))
    db = GuardedDatabase(mongomock.MongoClient(tz_aware=True).db)
    buyer_api.ensure_api_indexes(db)
    app = sf.create_storefront_app(db, shop, mount="", next_frontend=True)
    app.config.update(TESTING=True)
    client = app.test_client()
    product = dict(_id=ObjectId(), name="Sample plan 1 month", price_usdt=1.8, price_inr=150,
                   stock=["A", "B", "C"], enabled=True, api_enabled=True,
                   description="Sample", min_order_quantity=1, max_order_quantity=3)
    db.products.insert_one(product)
    pid = shop.public_api_product_id(product)
    checkout = "/checkout/" + pid


def get(url, c=None):
    c = c or client
    r = c.get(url, headers={"X-Storefront-View": "next"}, follow_redirects=True)
    assert r.status_code == 200, (url, r.status_code)
    c.csrf = r.json["context"]["csrf_token"]
    return r.json["data"]


def post(url, c=None, **data):
    c = c or client
    r = c.post(url, data=dict(csrf=c.csrf, **data))
    assert r.status_code == 302, (url, r.status_code)
    return r.location


def code():
    return re.search(r"\b\d{6}\b", mail[-1]).group()


def register(wallet=True):
    get("/signup")
    post("/login/send", mode="signup", email=EMAIL, password=PASSWORD, confirm_password=PASSWORD,
         country="NG", name="Test Buyer")
    post("/login/verify", code=code())
    get("/dashboard")
    if wallet:
        assert post("/wallet/email") == "/deposit"
        get("/wallet")


def payment(url):
    return db.pending_payments.find_one({"_id": url.split("/")[-1]})


def stock():
    return db.products.find_one()["stock"]


def balance():
    return db.users.find_one()["wallet_usdt"]


def direct(n=1, method="polygon", email="guest@example.test", c=None, ticket=None):
    ticket = ticket or get(checkout, c)["guest_ticket"]
    return post(checkout+"/guest", c, guest_ticket=ticket, guest_email=email, quantity=n, method=method)


def deposit(method="bep20"):
    data = get("/deposit")
    return post("/deposit", form_id=data["form_id"], method=method, amount="10")


def transfer(url, case="ok", ref=TX, c=None):
    row = payment(url)
    cfg = chain.NETWORKS[row["method"]]
    amount = Decimal(row["web_pay_amount"]) + Decimal({"less": "-0.000001", "more": "0.000001"}.get(case, "0"))
    ts = {"old": row["created_at"]-1, "late": row["web_pay_before"]}.get(case, row["created_at"]+1)

    block_hash = "0x" + "b" * 64

    async def rpc(provider, method, params):
        if method == "eth_chainId":
            return hex(1 if case == "wrong_chain" else int(cfg.chainid))
        if method == "eth_blockNumber":
            return hex(100 if case == "pending" else 160)
        if method == "eth_getBlockByNumber":
            if params[0] == "finalized":
                return dict(number=hex(99 if case == "not_final" else 100), hash=block_hash)
            return dict(number=hex(100), hash=("0x" + "c"*64 if case == "wrong_block" else block_hash),
                        timestamp=hex(ts))
        assert method == "eth_getTransactionReceipt"
        if case == "unavailable":
            return None
        log = dict(topics=[chain.TRANSFER_TOPIC, "0x"+"0"*64, chain._address_to_topic(row["web_method"]["destination"])],
                   address=("0x" + "3"*40 if case == "wrong_token" else cfg.contract),
                   data=hex(int(amount*10**cfg.decimals)))
        receipt = dict(transactionHash="0x" + "d"*64 if case == "wrong_hash" else ref,
                       blockNumber=hex(100), blockHash=block_hash, logs=[log])
        if case != "missing_status":
            receipt["status"] = "0x0" if case == "failed" else "0x1"
        return receipt
    with patch.object(chain, "_rpc_call", rpc):
        assert post(url, c, reference=ref) == url
    return payment(url)["status"]


@pytest.mark.parametrize("method", ["bep20", "polygon"])
@pytest.mark.parametrize("case", ["ok", "pending", "failed", "less", "more", "old", "late", "unavailable",
                                  "missing_status", "not_final", "wrong_chain", "wrong_block", "wrong_token", "wrong_hash"])
def test_wallet_deposits(method, case):
    register()
    url = deposit(method)
    assert client.get(url+"/qr").mimetype == "image/png"
    if case != "ok":
        assert transfer(url, case) == "web_payment_open" and balance() == 0
    assert transfer(url) == transfer(url) == "completed"
    assert balance() == 10 and db.wallet_ledger.count_documents({}) == 1


def review_bins(row, *, approve=True, provider_amount=None, provider_reference="Example0001"):
    async def history(start, end, *, settings):
        amount = row["web_pay_amount"] if provider_amount is None else provider_amount
        return binance_pay.BinancePayHistoryResult([dict(
            transactionId=provider_reference, currency="USDT", amount=amount, orderType="C2C",
            transactionTime=row["created_at"] * 1000,
        )])

    with patch.object(binance_pay, "fetch_binance_pay_history", history):
        return pay.review_deposit(
            db, row, approve=approve, reviewer="qa", now=shop.utcnow(), verified_reference="Example0001",
            binance_settings={}, settle=lambda db, row, now: guest.settle_payment(db, row, now, shop=shop),
        )


def test_binance_review_needs_verified_incoming_payment():
    url = direct(method="binance")
    post(url, reference="Example0001")
    row = payment(url)
    for amount, reference in (("-1.80", "Example0001"), ("1.79", "Example0001"), (row["web_pay_amount"], "Different01")):
        with pytest.raises(pay.DepositError):
            review_bins(row, provider_amount=amount, provider_reference=reference)
        assert payment(url)["status"] == pay.REVIEW
        assert not db.orders.find_one()
    assert review_bins(row)
    other = direct(method="binance")
    assert payment(other)["web_pay_amount"] != row["web_pay_amount"]
    # Legacy Binance invoices could share the same quoted amount.
    db.pending_payments.update_one({"_id": payment(other)["_id"]}, {"$set": {"web_pay_amount": row["web_pay_amount"]}})
    post(other, reference="Example0001")
    with pytest.raises(pay.DepositError, match="already assigned"):
        review_bins(payment(other))
    assert db.orders.count_documents({}) == 1


def test_manual_reference_requires_provider_confirmation_and_is_claimed_once():
    register()
    method = {"id": "custom", "kind": "manual", "rate": "1", "unit": "USDT"}
    uid = db.users.find_one()["user_id"]
    for index in range(2):
        now = shop.utcnow()
        row = pay.create_deposit(db, form_id=f"{index:032x}", user_id=uid, method=method,
                                 amount_text="10", minimum=Decimal("1.00"), now=now, timeout_minutes=30)
        pay.submit_manual(db, row, "Statement01", now)
        row = db.pending_payments.find_one({"_id": row["_id"]})
        with pytest.raises(pay.DepositError):
            pay.review_deposit(db, row, approve=True, reviewer="qa", now=now, verified_reference="Statement01")
        approval = dict(approve=True, reviewer="qa", now=now, verified_reference="statement01", provider_checked=True)
        if index:
            with pytest.raises(pay.DepositError):
                pay.review_deposit(db, row, **approval)
        else:
            assert pay.review_deposit(db, row, **approval)
    assert balance() == 10


def test_quantity_and_funding():
    get("/catalogue")
    target = post("/cart/"+pid, action="checkout", quantity=2)
    assert get(target)["initial_quantity"] == 2 and not get("/cart")["cart_items"]
    get("/login?product="+pid+"&quantity=2")
    register()
    assert get(checkout)["initial_quantity"] == 2
    get("/deposit?product="+pid+"&quantity=3")
    assert transfer(deposit()) == "completed"
    assert get(checkout)["initial_quantity"] == 3
    data = get(checkout+"?quantity=2")
    url = post(checkout, ticket=data["ticket"], quantity=2)
    assert get(url)["items"] == ["A", "B"] and balance() == pytest.approx(6.4)
    assert post(checkout, ticket=data["ticket"], quantity=2) == url and balance() == pytest.approx(6.4)


@pytest.mark.parametrize("wallet", [True, False])
@pytest.mark.parametrize("method", ["bep20", "polygon", "binance"])
def test_history_and_recovery(wallet, method):
    register(wallet)
    url = direct(2, method, EMAIL)
    row = payment(url)
    assert row["expected_usdt"] == 3.6 and stock() == ["C"]
    assert not get("/orders")["orders"]
    assert not get(url)["items"]
    if method == "binance":
        post(url, reference="Example0001")
        submitted = payment(url)["web_submitted_at"]
        release_at = submitted + timedelta(minutes=pay.MANUAL_GUEST_HOLD_MINUTES)
        guest.sweep_invoices(db, release_at - timedelta(seconds=1))
        assert stock() == ["C"] and payment(url)["status"] == pay.REVIEW
        guest.sweep_invoices(db, release_at)
        guest.sweep_invoices(db, release_at)
        assert stock() == ["A", "B", "C"] and payment(url)["status"] == pay.REVIEW
        assert review_bins(payment(url))
    else:
        assert transfer(url) == "completed"
    assert get(url)["items"] == ["A", "B"] and stock() == ["C"]
    fresh = app.test_client()
    get("/login", fresh)
    post("/login", fresh, email=EMAIL, password=PASSWORD)
    assert get("/dashboard", fresh)["recent_orders"][0]["order_id"] == row["ref_id"]
    assert get("/orders?status=delivered&q=Sample", fresh)["orders"][0]["order_id"] == row["ref_id"]
    assert not get("/orders?status=closed", fresh)["orders"]
    assert get("/orders/"+row["ref_id"], fresh)["items"] == ["A", "B"]
    other = app.test_client()
    guest_url = "/guest/orders/"+row["ref_id"]
    assert "items" not in get(guest_url, other)
    # Signup and receipt used this address's two sends in the current minute.
    with patch("web_admin.api_security.time") as clock:
        clock.time.return_value = shop.utcnow().timestamp() + 61
        post("/guest/orders/"+row["ref_id"]+"/access", other, email=EMAIL)
    post("/guest/orders/"+row["ref_id"]+"/access", other, code=code())
    assert get(guest_url, other)["items"] == ["A", "B"]


@pytest.mark.parametrize("guest_first", [True, False])
def test_email_text_is_not_ownership(guest_first):
    if not guest_first:
        register()
    url = direct(email=EMAIL if guest_first else "someone@example.test")
    assert transfer(url) == "completed"
    if not guest_first:
        assert url.startswith("/orders/") and payment(url)["guest_email"] == EMAIL
        assert get(url)["account_order"] and get("/orders?q=Sample")["orders"]
        return
    register()
    assert not get("/orders?q=Sample")["orders"] and not get("/dashboard")["recent_orders"]
    assert client.get("/orders/"+payment(url)["ref_id"], headers={"X-Storefront-View": "next"}).status_code == 404


@pytest.mark.parametrize("wallet_buyer", [True, False])
def test_last_item_race(wallet_buyer):
    if wallet_buyer:
        register()
        assert transfer(deposit()) == "completed"
    db.products.update_one({}, {"$set": {"stock": ["Last"]}})
    other = app.test_client()
    d1, d2 = get(checkout), get(checkout, other)
    gate = Barrier(2)

    def buy(c, data, wallet):
        gate.wait(timeout=5)
        if wallet:
            return post(checkout, c, ticket=data["ticket"], quantity=1)
        return direct(c=c, ticket=data["guest_ticket"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        one = pool.submit(buy, client, d1, wallet_buyer)
        two = pool.submit(buy, other, d2, False)
        one.result()
        two.result()
    opened = db.pending_payments.count_documents({"status": "web_payment_open"})
    delivered = db.orders.count_documents({"status": "delivered"})
    assert opened + delivered == 1 and stock() == []
    assert not get(checkout)["product"]["available"] and not get(checkout, other)["guest_ticket"]
    if wallet_buyer:
        assert balance() == pytest.approx(10 - 1.8*delivered)


def test_expiry_and_late_verification():
    url = direct(3)
    future = shop.utcnow()+timedelta(days=1)
    sweep_reservations(db)
    assert stock() == []
    guest.sweep_invoices(db, future)
    guest.sweep_invoices(db, future)
    assert stock() == ["A", "B", "C"] and payment(url)["status"] == "web_payment_expired"
    assert transfer(url, "late") == "web_payment_expired"
    assert transfer(url) == "completed" and get(url)["items"] == ["A", "B", "C"]


def test_pending_proof_grace_and_duplicate():
    url = direct(2)
    assert transfer(url, "pending") == "web_payment_open"
    guest.sweep_invoices(db, shop.utcnow()+timedelta(minutes=45))
    assert stock() == ["C"]
    assert transfer(url) == transfer(url) == "completed"
    assert stock() == ["C"] and get(url)["items"] == ["A", "B"]


def test_rejection():
    url = direct(2, "binance")
    post(url, reference="Example0001")
    assert pay.review_deposit(db, payment(url), approve=False, reviewer="qa", now=shop.utcnow())
    assert stock() == ["A", "B", "C"] and not db.orders.find_one()


@pytest.mark.parametrize("cancel,edit", [(True, False), (False, False), (False, True)])
def test_cart_recovery(cancel, edit):
    get("/catalogue")
    post("/cart/"+pid, action="add", quantity=3)
    data = get(checkout)
    assert data["initial_quantity"] == 3
    with patch.object(sf, "send_email", side_effect=OSError("test outage")):
        url = direct(2, ticket=data["guest_ticket"])
    assert not get(url)["row"]["web_method"].get("destination")
    assert direct(2, ticket=data["guest_ticket"]) == url
    line = get("/cart")["cart_items"][0]
    assert line["quantity"] == 3 and line["resume"] == payment(url)["ref_id"]
    if cancel:
        post(url, cancel="1")
        assert stock() == ["A", "B", "C"] and get("/cart")["cart_items"][0]["quantity"] == 3
        return
    if edit:
        post("/cart/"+pid, action="update", quantity=1)
    assert post(url) == url
    assert get(url)["row"]["guest_receipt_sent"] and get("/cart")["cart_items"][0]["quantity"] == 1
    assert direct(2, ticket=data["guest_ticket"]) == url
    assert get("/cart")["cart_items"][0]["quantity"] == 1
    assert len(mail) == db.pending_payments.count_documents({}) == 1


def test_price_change():
    register()
    transfer(deposit())
    data = get(checkout)
    db.products.update_one({}, {"$set": {"price_usdt": 2.2}})
    assert post(checkout, ticket=data["ticket"], quantity=1) == checkout
    assert direct(ticket=data["guest_ticket"]) == checkout
    assert balance() == 10 and len(stock()) == 3 and not db.orders.find_one()


def test_stale_wallet_ticket_and_fresh_worker():
    register()
    transfer(deposit())
    second = sf.create_storefront_app(db, shop, mount="", next_frontend=True).test_client()
    get("/catalogue", second)
    page = get(checkout)
    get(checkout, second)
    url = direct(3, c=second)
    post(checkout, ticket=page["ticket"], quantity=1)
    assert balance() == 10 and not get(checkout)["product"]["available"]
    guest.sweep_invoices(db, shop.utcnow()+timedelta(days=1))
    assert get(checkout, second)["product"]["available"]
    assert payment(url)["status"] == "web_payment_expired"


def test_wallet_wins_over_stale_direct_quote():
    register()
    transfer(deposit())
    page = get(checkout)
    url = post(checkout, ticket=page["ticket"], quantity=3)
    assert get(url)["items"] == ["A", "B", "C"]
    assert not get(checkout)["product"]["available"]
    assert direct(ticket=page["guest_ticket"]) == checkout
    assert not db.pending_payments.find_one({"pay_type": "guest_order"})


def test_wallet_rollback():
    register()
    transfer(deposit())
    data = get(checkout)
    with patch.object(shop, "fulfill_product_items", return_value={"items": [], "source": "none"}):
        post(checkout, ticket=data["ticket"], quantity=2)
    assert balance() == 10 and stock() == ["A", "B", "C"]


def test_duplicate_transfer():
    url = direct()
    assert transfer(url) == "completed"
    other = direct()
    assert transfer(other) == "web_payment_open"
    assert db.orders.count_documents({}) == 1


def test_quote_failure_restores_inventory():
    with patch.object(pay, "create_payment_quote", side_effect=pay.DepositError("test")):
        assert direct(3) == checkout
    assert stock() == ["A", "B", "C"]


def test_held_stock_survives_inventory_change():
    url = direct(2)
    db.products.update_one({}, {"$set": {"stock": []}})
    assert transfer(url) == "completed"
    assert get(url)["items"] == ["A", "B"] and stock() == []


def test_supplier_capacity_shared():
    register()
    transfer(deposit())
    db.products.update_one({}, {"$set": {"stock": [], "external_supplier_fallback_enabled": True,
        "supplier_fallbacks": [{"supplier_id": "test", "supplier_product_id": "plan"}]}})
    with patch.object(shop, "get_external_supplier_available_stock", return_value=1):
        page = get(checkout)
        assert page["product"]["available"]
        assert direct().startswith("/orders/")
        assert not get(checkout)["product"]["available"]
        post(checkout, ticket=page["ticket"], quantity=1)
        assert balance() == 10
        assert direct(ticket=page["guest_ticket"]) == checkout
        assert db.pending_payments.count_documents({"pay_type": "guest_order"}) == 1


def test_payment_verified_before_worker():
    url = direct(3)
    db.pending_payments.update_one({"_id": payment(url)["_id"]}, {"$set": {"status": "web_payment_verified"}})
    guest.sweep_invoices(db, shop.utcnow()+timedelta(days=1))
    assert stock() == []
    guest.retry_pending_orders(db, shop)
    assert get(url)["items"] == ["A", "B", "C"]
    guest.retry_pending_orders(db, shop)
    assert stock() == [] and db.orders.count_documents({}) == 1


def test_expiry_confirmed_later_after_resale():
    url = direct(3)
    guest.sweep_invoices(db, shop.utcnow()+timedelta(days=1))
    second = direct(3)
    assert transfer(url) == "completed" and not get(url)["items"]
    assert transfer(second, ref="0x"+"b"*64) == "completed"
    assert get(second)["items"] == ["A", "B", "C"]
    db.products.update_one({}, {"$set": {"stock": ["D", "E", "F"]}})
    db.orders.update_one({"_id": payment(url)["_id"]}, {"$unset": {"guest_retry_after": ""}})
    guest.retry_pending_orders(db, shop)
    assert get(url)["items"] == ["D", "E", "F"] and not stock()


def test_duplicate_ticket_and_repeated_resend():
    page = get(checkout)
    url = direct(ticket=page["guest_ticket"])
    assert direct(2, ticket=page["guest_ticket"]) == url
    assert len(mail) == 1 and stock() == ["B", "C"]
    assert transfer(url) == "completed"
    assert direct(2, ticket=page["guest_ticket"]) == url
    assert len(mail) == 1 and stock() == ["B", "C"]


def test_earlier_backorders_keep_priority():
    db.orders.insert_one({"product_name": "Sample plan 1 month", "status": "pending_stock", "quantity": 2})
    page = get(checkout)
    assert page["product"]["available"]
    url = direct()
    assert transfer(url) == "completed"
    assert get(url)["items"] == ["C"] and stock() == ["A", "B"]


def test_cart_refreshes_after_other_buyer_reserves():
    get("/catalogue")
    post("/cart/"+pid, action="add", quantity=2)
    assert get("/cart")["cart_items"][0]["available"]
    other = app.test_client()
    direct(3, c=other)
    assert not get("/cart")["cart_items"][0]["available"]
    guest.sweep_invoices(db, shop.utcnow()+timedelta(days=1))
    assert get("/cart")["cart_items"][0]["available"]


def test_cleanup_does_not_release_during_last_confirmation_check():
    url = direct(3)
    assert transfer(url, "pending") == "web_payment_open"
    deadline = payment(url)["web_pay_before"] + 3600
    just_before = datetime.fromtimestamp(deadline - 1, tz=timezone.utc)
    verify = pay.verify_transfer

    def check(row, txn_hash):
        # Network response crosses the cleanup deadline while the customer waits.
        guest.sweep_invoices(db, just_before + timedelta(seconds=2))
        assert stock() == []
        return verify(row, txn_hash)

    with patch.object(shop, "utcnow", return_value=just_before), patch.object(pay, "verify_transfer", check):
        assert transfer(url) == "completed"
    assert get(url)["items"] == ["A", "B", "C"]


def test_pending_hash_cannot_extend_window_indefinitely():
    url = direct(3)
    original = payment(url)["web_pay_before"]
    deadline = datetime.fromtimestamp(original + pay.HASH_GRACE_SECONDS, tz=timezone.utc)
    with patch.object(shop, "utcnow", return_value=deadline-timedelta(seconds=1)):
        assert transfer(url, "pending") == "web_payment_open"
    with patch.object(shop, "utcnow", return_value=deadline+timedelta(seconds=20)):
        assert transfer(url, "late") == "web_payment_open"
    assert payment(url)["web_pay_before"] == original
    guest.sweep_invoices(db, deadline + timedelta(seconds=pay.CHECK_BUFFER_SECONDS))
    assert stock() == ["A", "B", "C"] and payment(url)["status"] == "web_payment_expired"
    assert not db.orders.find_one()


def test_product_and_cart_with_custom_public_id():
    db.products.update_one({}, {"$set": {"api_product_id": "sample-month"}})
    page = get("/product/sample-month")
    assert page["product"]["available"]
    post("/cart/sample-month", action="add", quantity=2)
    assert get("/cart")["cart_items"][0]["available"]
    db.products.update_one({}, {"$set": {"stock": []}})
    assert not get("/product/sample-month")["product"]["available"]
    assert not get("/cart")["cart_items"][0]["available"]
    post("/cart/sample-month", action="update", quantity=1)
    assert get("/cart")["cart_items"][0]["quantity"] == 2


def test_cart_and_product_supplier_hold():
    db.products.update_one({}, {"$set": {"stock": ["A"], "external_supplier_fallback_enabled": True,
        "supplier_fallbacks": [{"supplier_id": "test", "supplier_product_id": "plan"}]}})
    with patch.object(shop, "get_external_supplier_available_stock", return_value=2):
        page = get("/product/"+pid)
        assert page["product"]["available"]
        post("/cart/"+pid, action="add", quantity=2)
        direct(2, c=app.test_client())
        assert get("/cart")["cart_items"][0]["product"]["available"]
        assert get("/product/"+pid)["product"]["available"] and get(checkout)["product"]["available"]


def test_public_preview_artwork_respects_exclusions():
    product = get("/product/" + pid)["product"]
    url = product["preview_image"]
    response = client.get(url)
    assert response.status_code == 200 and response.mimetype == "image/webp"
    assert response.data.startswith(b"RIFF") and "Set-Cookie" not in response.headers
    assert client.get(url, headers={"If-None-Match": response.headers["ETag"]}).status_code == 304
    key = db.products.find_one()["_id"]
    db.storefront_listings.insert_one({"_id":key, "seo_hidden":True})
    assert client.get(url).status_code == 404
    db.storefront_listings.update_one({"_id":key}, {"$set":{"hidden":True, "seo_hidden":False}})
    assert client.get(url).status_code == 404


def test_catalogue_change_is_visible_across_worker_caches():
    get("/catalogue")
    extra = dict(_id=ObjectId(), name="New plan 6m", price_usdt=3.125, stock=[],
                 enabled=True, min_order_quantity=1, max_order_quantity=5)
    db.products.insert_one(extra)
    shop.set_setting(db, "storefront_catalogue_revision", "added")
    path = "/product/" + shop.public_api_product_id(extra)
    data = get(path)
    assert data["product"]["seo_title"] == "New plan 6 months"
    assert not data["product"]["available"]
    assert data["product"]["public_path"] in client.get("/sitemap.xml").text
    db.website_copy.insert_one({"_id":extra["_id"],"copy":"Owner text","faq":[["Term?", "Six months"]]})
    db.storefront_listings.insert_one({"_id":extra["_id"],"seo_title":"Owner title"})
    data = get(path)
    assert data["faq"] == [["Term?", "Six months"]]
    assert data["product"]["description"] == "Owner text"
    assert data["product"]["seo_title"] == "Owner title"
    db.products.update_one({"_id":extra["_id"]}, {"$set":{"description_en":"Unsafe /api/auth/session"}})
    shop.set_setting(db, "storefront_catalogue_revision", "edited")
    data = get(path)
    assert data["product"]["safety_notice"]
    assert "Never share" in data["faq"][0][1]
    assert "/api/auth/session" not in str(data) and "Owner text" not in str(data)


def test_public_availability_omits_inventory():
    db.products.update_one({}, {"$set": {"max_order_quantity": 2}})
    for product in (get("/catalogue")["products"][0], get("/product/" + pid)["product"]):
        assert "available_count" not in product and product["available"]
        assert "stock" not in product and product["max"] == 2
    db.products.update_one({}, {"$set": {"stock": []}})
    product = get("/product/" + pid)["product"]
    assert "available_count" not in product and not product["available"]


def test_cache_only_shared_store_assets():
    for path, age in (("/assets/shop.css?v=37", 3600), ("/assets/shop.js?v=18", 3600),
                      ("/assets/shop-sans.woff", 604800)):
        response = client.get(path)
        assert response.status_code == 200 and response.cache_control.public
        assert response.cache_control.max_age == age
    for path in ("/", "/blog", "/catalogue", checkout):
        assert client.get(path, headers={"X-Storefront-View": "next"}).cache_control.no_store


def test_automatic_guides_and_editorial_overrides():
    key = db.products.find_one()["_id"]
    db.products.update_one({}, {"$set": {"description": "Do not repeat source text"}})
    data = get("/product/" + pid)
    path = data["guide_path"]
    slug = path.split("/")[-1]
    assert slug in get("/blog")["guides"]
    assert path in client.get("/sitemap.xml").text
    guide = get(path)["guides"][slug]
    assert guide["product_path"] == data["product"]["public_path"]
    assert "Do not repeat" not in str(guide) and "1 month" in str(guide)
    db.website_articles.insert_one(dict(_id=slug, title="Edited", intro="Intro", sections=[["Check", "Stock"]], published=True))
    edited = get(path)["guides"][slug]
    assert edited["title"] == "Edited" and edited["product_path"] == guide["product_path"]
    db.storefront_listings.insert_one({"_id": key, "seo_hidden": True})
    assert path not in client.get("/sitemap.xml").text
    assert client.get(path, headers={"X-Storefront-View": "next"}).status_code == 404
    db.storefront_listings.delete_one({"_id": key})
    db.website_articles.update_one({"_id": slug}, {"$set": {"published": False}})
    assert slug not in get("/blog")["guides"]
    assert not get("/product/" + pid).get("guide_path")
    assert path not in client.get("/sitemap.xml").text


def test_safety_wording_is_selectable_but_never_raw():
    key = db.products.find_one()["_id"]
    db.products.update_one({}, {"$set": {"description": "Unsafe /api/auth/session"}})
    db.website_copy.insert_one(dict(_id=key, safety_question="activation", safety_answer="short"))
    data = get("/product/" + pid)
    assert data["faq"][0][0].startswith("What if activation")
    assert data["faq"][0][1].startswith("Keep session data private")
    assert not data.get("guide_path") and "/blog/plan-" not in client.get("/sitemap.xml").text
    db.website_copy.update_one({}, {"$set": {"safety_answer": "unexpected input"}})
    assert get("/product/" + pid)["faq"][0][1].startswith("Never share your session data")


def test_grouped_stock_is_split_out_by_plan():
    key = db.products.find_one()["_id"]
    other = db.products.insert_one(dict(name="Sample plan 3 months", price_usdt=5, stock=["D", "E"],
                                        max_order_quantity=1, enabled=True, api_enabled=True)).inserted_id
    for product, variant in ((key, "Monthly"), (other, "Quarterly")):
        db.storefront_listings.insert_one({"_id": product, "family": "Sample", "variant": variant})
    group, = get("/catalogue")["products"]
    assert "available_count" not in group and group["choices"] == 2
    page = get("/product/" + pid)
    assert "available_count" not in page["product"]
    assert len(page["variants"]) == 2 and all("stock" not in v and v["available"] for v in page["variants"])


def test_nested_subgroup_browsing_and_old_chatgpt_category():
    key = db.products.find_one()["_id"]
    db.storefront_listings.insert_one(dict(_id=key, website_category="ChatGPT"))
    db.products.insert_one(dict(name="Lovable 1m", price_usdt=1, enabled=True, stock=["x"]))
    catalogue = get("/catalogue?group=AI+Tools")
    assert catalogue["subgroups"] == ["ChatGPT", "Lovable"]
    assert len(catalogue["products"]) == 2
    child = get("/catalogue?group=AI+Tools&subgroup=ChatGPT")
    assert [p["id"] for p in child["products"]] == [pid]
    path = "/category/ai-tools/chatgpt"
    assert child["products"][0]["subgroup_path"] == path
    assert get(path)["kind"] == "subgroup"
    assert client.get("/category/chatgpt").status_code == 301
    assert path in client.get("/sitemap.xml").text
    assert len(get("/category/ai-tools")["products"]) == 2
    db.storefront_listings.update_one({"_id": key}, {"$set": dict(website_category="AI Tools", website_subgroup="Writing")})
    assert get("/catalogue?q=writing")["products"][0]["subgroup"] == "Writing"
    db.storefront_listings.update_one({"_id": key}, {"$set": dict(website_subgroup="")})
    assert get("/product/" + pid)["product"]["subgroup"] == ""


def test_supplier_description_and_manual_override():
    key = db.products.find_one()["_id"]
    db.products.update_one({}, {"$set": {"description": "1M - ACTIVATION LINK • 2 DEVICES • NO RENEW"}})
    product = get("/product/" + pid)["product"]
    assert product["description"] == "Access lasts 1 month.\nUse the activation link to set up your plan.\nUse the plan on 2 devices.\nThis plan does not renew."
    db.website_copy.insert_one({"_id": key, "copy": "Specific owner wording"})
    assert get("/product/" + pid)["product"]["description"] == "Specific owner wording"


def test_public_title_and_art_do_not_rename_inventory():
    key = db.products.find_one()["_id"]
    original = get("/product/" + pid)["product"]["public_path"]
    db.storefront_listings.insert_one(dict(_id=key, website_name="Telegram Premium · 3 Months",
                                          card_brand="telegram", website_category="Telegram", website_subgroup="Premium"))
    page = get("/product/" + pid)
    p = page["product"]
    assert p["name"] == "Telegram Premium · 3 Months" and p["brand_name"] == "Telegram"
    assert p["term"] == "3 months" and p["id"] == pid
    assert get("/checkout/" + pid)["product"]["name"] == p["name"]
    assert get("/catalogue")["products"][0]["name"] == p["name"]
    assert client.get(original).status_code == 301
    assert client.get(p["preview_image"]).data.startswith(b"RIFF")
    assert db.products.find_one()["name"] == "Sample plan 1 month"


def manual_listing(minutes=12):
    db.products.update_one({}, {"$set": {"stock": []}})
    db.storefront_listings.update_one({"_id": db.products.find_one()["_id"]},
                                      {"$set": {"manual_minutes": minutes}}, upsert=True)


def test_manual_wallet_requires_consent_and_preserves_stock():
    register()
    db.users.update_one({}, {"$set": {"wallet_usdt": 10}})
    manual_listing()
    assert get("/product/"+pid)["product"]["delivery_minutes"] == 12
    args = dict(ticket=get(checkout)["ticket"], quantity=2)
    post(checkout, **args)
    assert balance() == 10 and not db.orders.find_one()
    args["delivery_minutes"] = "12"
    manual_listing(3)
    post(checkout, **args)
    assert balance() == 10 and not db.orders.find_one()
    manual_listing()
    url = post(checkout, **args)
    assert db.orders.find_one()["status"] == "manual_paid"
    assert get(url)["order"]["delivery_minutes"] == 12
    db.products.update_one({}, {"$set": {"stock": ["A", "B"]}})
    assert post(checkout, **args) == url
    assert balance() == 6.4 and stock() == ["A", "B"]
    assert get(checkout)["product"]["delivery_minutes"] == 0


def test_manual_guest_verified_only_and_replay():
    manual_listing(0)
    assert not get(checkout)["guest_ticket"]
    manual_listing()
    args = dict(guest_ticket=get(checkout)["guest_ticket"], guest_email=EMAIL, quantity=1, method="polygon")
    assert post(checkout+"/guest", **args) == checkout
    args["delivery_minutes"] = "12"
    url = post(checkout+"/guest", **args)
    assert payment(url)["guest_stock_held"] is False
    assert transfer(url, "late") == "web_payment_open" and not db.orders.find_one()
    manual_listing(0)
    db.products.update_one({}, {"$set": {"stock": ["X"]}})
    assert transfer(url) == transfer(url) == "completed"
    assert get(url)["order"]["status"] == "paid"
    assert not guest.deliver_paid_order(db, shop, payment(url)["ref_id"])
    assert stock() == ["X"] and db.orders.count_documents({}) == 1
    db.orders.update_one({}, {"$set": {"status": "delivered", "items": ["Y"]}})
    guest.settle_payment(db, payment(url), shop.utcnow(), shop=shop)
    assert get(url)["items"] == ["Y"] and stock() == ["X"]


def test_manual_guest_stale_and_expired():
    manual_listing()
    args = dict(guest_ticket=get(checkout)["guest_ticket"], guest_email=EMAIL, quantity=1, method="polygon", delivery_minutes="12")
    db.products.update_one({}, {"$set": {"stock": ["X"]}})
    assert post(checkout+"/guest", **args) == checkout
    manual_listing()
    url = post(checkout+"/guest", **args)
    guest.sweep_invoices(db, shop.utcnow()+timedelta(days=1))
    assert payment(url)["status"] == "web_payment_expired" and not db.orders.find_one()
    assert transfer(url, "late") == "web_payment_expired"
    assert transfer(url) == "completed" and get(url)["order"]["status"] == "paid"


@pytest.mark.parametrize("approve", [True, False])
def test_manual_payment_review(approve):
    register(False)
    manual_listing()
    url = post(checkout+"/guest", guest_ticket=get(checkout)["guest_ticket"], guest_email=EMAIL,
               quantity=1, method="binance", delivery_minutes="12")
    get(url)
    post(url, reference="Example0001")
    assert payment(url)["status"] == pay.REVIEW and not db.orders.find_one()
    assert review_bins(payment(url), approve=approve)
    if approve:
        assert get("/orders")["orders"][0]["status"] == "paid"
    else:
        assert not db.orders.find_one()


def test_legacy_delivery_estimate_keeps_original_duration():
    db.products.update_one({}, {"$set": {"stock": []}})
    db.storefront_listings.insert_one({"_id": db.products.find_one()["_id"], "manual_hours": 2})
    assert get(checkout)["product"]["delivery_minutes"] == 120
    manual_listing(1)
    assert get(checkout)["product"]["delivery_minutes"] == 1


def test_estimated_delivery_cart_and_signed_in_direct_checkout():
    register()
    manual_listing(15)
    page = get("/product/"+pid)
    assert page["product"]["available"] and "manual_minutes" not in page["product"]
    post("/cart/"+pid, action="add", quantity=2)
    assert get("/cart")["cart_items"][0]["available"]
    data = get(checkout)
    url = post(checkout+"/direct", guest_ticket=data["guest_ticket"], method="polygon",
               quantity=2, delivery_minutes=15)
    assert url.startswith("/orders/") and payment(url)["guest_email"] == EMAIL
    assert get(url)["account_order"] and not get("/cart")["cart_items"]
    other = app.test_client()
    denied = other.get(url, headers={"X-Storefront-View": "next"})
    assert denied.status_code == 302 and denied.location == "/login"
    assert transfer(url) == "completed"
    assert get(url)["order"]["status"] == "paid"
    assert get("/orders")["orders"][0]["order_id"] == payment(url)["ref_id"]
    assert db.orders.find_one()["status"] == "manual_paid" and stock() == []


def test_direct_payment_does_not_fall_back_to_guest_on_expired_sign_in():
    register(False)
    data = get(checkout)
    db.storefront_accounts.update_one({}, {"$set": {"auth_version": "expired"}})
    assert post(checkout+"/direct", guest_ticket=data["guest_ticket"], guest_email=EMAIL,
                quantity=1, method="polygon") == checkout
    assert not db.pending_payments.find_one() and len(stock()) == 3


def test_owner_action_digest_only_once_and_no_sensitive_contents():
    db.orders.insert_many([dict(order_id=k, status=k, items=["private"]) for k in
                           ["manual_paid", "guest_review", "pending_stock", "pending", "delivered"]])
    db.orders.insert_one(dict(order_id="R01", refund_status="refund_requested"))
    db.replacement_reports.insert_one(dict(report_id="REP001", status="pending", issue="private"))
    db.website_cases.insert_one(dict(_id="CASE1", state="Submitted", email=EMAIL))
    db.stock_manager_payment_requests.insert_one(dict(request_id="PO1", status="pending"))
    db.pending_payments.insert_one(dict(ref_id="PAY1", status="web_payment_submitted"))
    with patch.object(sf.tools, "send_email", return_value="accepted-id") as send:
        sf.tools.send_order_notifications(app, shop)
        sf.tools.send_order_notifications(app, shop)
        send.assert_called_once()
        _, recipient, subject, body = send.call_args.args
        assert recipient == "support@stockmarkky.com" and "8 pending" in subject
        for ref in ["manual_paid", "guest_review", "pending_stock", "R01", "REP001", "CASE1", "PO1", "PAY1"]:
            assert ref in body
        assert not any(x in body.splitlines() for x in ("pending", "delivered"))
        assert EMAIL not in body and "private" not in body


def test_owner_preferences_and_retry():
    db.website_mail.insert_one(dict(_id="owner", email="owner@example.test", topics=["manual"], enabled=False))
    db.orders.insert_many([dict(order_id=status, status=status) for status in ["manual_paid", "pending_stock"]])
    with patch.object(sf.tools, "send_email", side_effect=OSError()) as send:
        sf.tools.send_order_notifications(app, shop)
        assert not send.called
        db.website_mail.update_one({"_id":"owner"}, {"$set":{"enabled":True}})
        sf.tools.send_order_notifications(app, shop)
        sf.tools.send_order_notifications(app, shop)
        assert send.call_count == 1
    with patch.object(sf.tools, "send_email", return_value="accepted-id") as send:
        sf.tools.send_owner_alerts(app, shop.utcnow()+timedelta(minutes=6))
        assert send.call_args.args[1] == "owner@example.test"
        assert "pending_stock" not in send.call_args.args[-1]


@pytest.mark.parametrize("wallet", [False, True])
def test_delivery_ready_link_only_once(wallet):
    register(wallet)
    sf.tools.send_order_notifications(app, shop)
    manual_listing(10)
    page = get(checkout)
    if wallet:
        db.users.update_one({}, {"$set": {"wallet_usdt": 10}})
        url = post(checkout, ticket=page["ticket"], quantity=1, delivery_minutes=10)
    else:
        url = post(checkout+"/direct", guest_ticket=page["guest_ticket"], method="polygon",
                   quantity=1, delivery_minutes=10)
        assert transfer(url) == "completed"
    with patch.object(sf.tools, "send_email", return_value="accepted-id") as send:
        sf.tools.send_order_notifications(app, shop)
        assert send.call_count == 1 and send.call_args.args[1] == "support@stockmarkky.com"
        db.orders.update_one({}, {"$set":{"status":"delivered","delivered_at":shop.utcnow(),"items":["SECRET-CODE"]}})
        sf.tools.send_order_notifications(app, shop)
        sf.tools.send_order_notifications(app, shop)
        assert send.call_count == 2 and send.call_args.args[1] == EMAIL
        body = send.call_args.args[-1]
        assert "SECRET-CODE" not in body and "https://shop.example.test/" in body
        assert get(body.split("\n\n")[1].replace("https://shop.example.test",""))["items"] == ["SECRET-CODE"]


def test_delivery_email_skips_history_revoked_and_unlinked():
    old = shop.utcnow()-timedelta(days=2)
    now = shop.utcnow()
    db.users.insert_many([dict(user_id=1),dict(user_id=2)])
    db.storefront_accounts.insert_one(dict(_id=EMAIL, telegram_user_id=1, linked_at=old))
    for ref in ["OLD", "REVOKED", "UNLINKED", "NEW"]:
        db.orders.insert_one(dict(order_id=ref, status="delivered", created_at=now, items=["code"],
                                  user_id=2 if ref=="UNLINKED" else 1, delivery_revoked=ref=="REVOKED",
                                  delivered_at=old if ref=="OLD" else now))
    with patch.object(sf.tools, "send_email", return_value="accepted-id") as send:
        sf.tools.send_delivery_alerts(app, now, now-timedelta(minutes=1))
        send.assert_called_once()
        assert "/orders/NEW" in send.call_args.args[-1]


def test_test_message_does_not_delay_pending_alerts():
    db.website_mail.insert_one(dict(_id="owner", email="owner@example.test", topics=["manual"],
                                    enabled=True, updated=shop.utcnow(), test_requested=True))
    db.orders.insert_one(dict(order_id="READY", status="manual_paid"))
    with patch.object(sf.tools, "send_email", return_value="accepted-id") as send:
        sf.tools.send_order_notifications(app, shop)
        sf.tools.send_order_notifications(app, shop)
        assert send.call_count == 2
        assert "email test" in send.call_args_list[0].args[2]
        assert "READY" in send.call_args_list[1].args[3]
        assert not db.website_mail.find_one({"_id":"owner"})["test_requested"]


def test_owner_alert_workers_share_claims():
    db.orders.insert_one(dict(order_id="READY", status="manual_paid"))
    gate = Barrier(2)
    def check():
        gate.wait(timeout=5)
        sf.tools.send_owner_alerts(app, shop.utcnow())
    with patch.object(sf.tools, "send_email", return_value="accepted-id") as send, ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(check) for _ in range(2)]
        for job in jobs:
            job.result()
        send.assert_called_once()


def test_website_rate_limits_use_validated_proxy_client_ips(monkeypatch):
    identities = []
    monkeypatch.setattr(sf, "rate_limit", lambda db, identity, limit: identities.append(identity) or 0)
    get("/login")
    for peer, client_ip in (("127.0.0.1", "192.0.2.1"), ("127.0.0.1", "2001:db8::1"),
                            ("192.0.2.5", "192.0.2.7"), ("127.0.0.1", "invalid")):
        response = client.post("/login", data={"csrf": client.csrf, "email": EMAIL, "password": PASSWORD},
                               headers={"X-Storefront-Client-IP": client_ip}, environ_overrides={"REMOTE_ADDR": peer})
        assert response.status_code == 302
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
    assert [key for key in identities if key.startswith("shop-password-ip:")] == [
        "shop-password-ip:192.0.2.1", "shop-password-ip:2001:db8::1",
        "shop-password-ip:192.0.2.5", "shop-password-ip:127.0.0.1",
    ]


def test_restock_alert_retries_same_message_and_records_acceptance(monkeypatch):
    register(False)
    db.products.update_one({}, {"$set": {"stock": []}})
    get("/product/" + pid)
    first = post("/alerts/stock/" + pid)
    assert first.startswith("/products/")
    post("/alerts/stock/" + pid)
    pending = db.website_alerts.find_one()
    assert pending["state"] == "waiting" and db.website_alerts.count_documents({}) == 1

    clock = shop.utcnow() + timedelta(seconds=1)
    monkeypatch.setattr(shop, "utcnow", lambda: clock)
    calls = []
    def send(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise OSError("test provider interruption")
        return "accepted-1"
    monkeypatch.setattr(sf.tools, "send_email", send)
    sf.tools.send_due(app, shop)
    assert not calls
    db.products.update_one({}, {"$set": {"stock": ["A"]}})
    clock += sf.tools.RECHECK_STOCK_AFTER
    sf.tools.send_due(app, shop)
    pending = db.website_alerts.find_one()
    assert pending["state"] == "waiting" and pending["last_failure_at"] == clock.replace(microsecond=clock.microsecond // 1000 * 1000)
    clock += sf.tools.RETRY_MAIL_AFTER
    sf.tools.send_due(app, shop)
    sf.tools.send_due(app, shop)
    assert len(calls) == 2 and calls[0] == calls[1]
    assert calls[0]["kind"] == "stock"
    accepted = db.website_alerts.find_one()
    assert accepted["state"] == "accepted" and accepted["provider_id"] == "accepted-1"
    assert accepted["accepted_record_expires_at"] > clock
    assert not get("/saved")["alerts"]


def test_legacy_alert_claim_recovers_after_worker_restart(monkeypatch):
    now = shop.utcnow()
    db.website_alerts.insert_one(dict(_id="legacy", state="sending", kind="expiry", date="2027-01-01",
                                     name="Subscription", email=EMAIL, due=now - timedelta(days=1),
                                     claimed=now - timedelta(minutes=10)))
    with patch.object(sf.tools, "send_email", return_value="accepted-legacy") as send:
        sf.tools.send_due(app, shop)
        sf.tools.send_due(app, shop)
    send.assert_called_once()
    assert db.website_alerts.find_one({"_id": "legacy"})["provider_id"] == "accepted-legacy"


def test_resend_reports_rejection_without_logging_address_or_body(caplog):
    config = {"SHOP_RESEND_API_KEY": "fixture-only", "SHOP_EMAIL_FROM": "shop@example.test"}
    with patch.object(auth.requests, "post") as post_mail:
        response = post_mail.return_value.__enter__.return_value
        response.status_code = 403
        with pytest.raises(OSError):
            real_send_email(config, EMAIL, "Private subject", "Private payload", kind="password_reset")
    assert "kind=password_reset provider=resend status=403" in caplog.text
    assert EMAIL not in caplog.text and "Private payload" not in caplog.text


def test_public_brand_links_follow_catalogue_and_search_visibility():
    key = db.products.find_one()["_id"]
    db.storefront_listings.insert_one(dict(_id=key, seo_brand="ChatGPT"))
    brand = {"name": "ChatGPT", "path": "/brand/chatgpt"}
    for route in ("/", "/blog/choosing-a-chatgpt-plan"):
        assert get(route)["brands"] == [brand]
    assert brand["path"] in client.get("/sitemap.xml").text
    db.website_copy.insert_one(dict(_id=key, copy="Unsafe /api/auth/session"))
    data = get(brand["path"])
    assert data["products"][0]["safety_notice"] and "/api/auth/session" not in str(data)
    db.storefront_listings.update_one({}, {"$set": {"seo_hidden": True}})
    assert not get("/")["brands"] and not get("/blog/choosing-a-chatgpt-plan")["brands"]
    assert brand["path"] not in client.get("/sitemap.xml").text


def set_up_korapay():
    app.config.update(SHOP_KORAPAY_ENABLED=True, SHOP_KORAPAY_SECRET="sk_live_fixture")
    shop.set_setting(db, "website_naira", {"enabled": True, "rate": 1500})


def test_manual_ngn_method_requires_nigerian_account():
    shop.set_setting(db, pay.METHODS_KEY, [
        dict(id="local", label="Local transfer", unit="NGN", rate="1500", instructions="Test")
    ])
    guest = get(checkout)
    assert "local" not in {m["id"] for m in guest["guest_methods"]}
    assert direct(method="local", ticket=guest["guest_ticket"]) == checkout
    assert not db.pending_payments.find_one({"method": "local"})
    register()
    assert "local" in {m["id"] for m in get("/deposit")["methods"]}
    db.storefront_accounts.update_one({"_id": EMAIL}, {"$set": {"country": "US"}})
    assert "local" not in {m["id"] for m in get("/deposit")["methods"]}


def test_korapay_requires_a_nigeria_account_for_payment_selection():
    set_up_korapay()
    anonymous = app.test_client()
    anonymous_checkout = get(checkout, anonymous)
    assert "korapay" not in {m["id"] for m in anonymous_checkout["guest_methods"]}
    assert direct(method="korapay", c=anonymous, ticket=anonymous_checkout["guest_ticket"]) == checkout
    assert not db.pending_payments.find_one({"method": "korapay"})

    register()
    assert "korapay" in {m["id"] for m in get(checkout)["guest_methods"]}
    assert "korapay" in {m["id"] for m in get("/deposit")["methods"]}

    db.storefront_accounts.update_one({"_id": EMAIL}, {"$set": {"country": "GH"}})
    non_nigerian = get(checkout)
    assert "korapay" not in {m["id"] for m in non_nigerian["guest_methods"]}
    assert direct(method="korapay", ticket=non_nigerian["guest_ticket"]) == checkout
    assert "korapay" not in {m["id"] for m in get("/deposit")["methods"]}
    assert deposit("korapay") == "/deposit"
    assert not db.pending_payments.find_one({"method": "korapay"})


def test_korapay_direct_order_verifies_checkout_amount_before_delivery(monkeypatch):
    set_up_korapay()
    register(False)
    url = direct(2, "korapay")
    row = payment(url)
    ref = "SMK-" + row["ref_id"]
    checkout_url = "https://checkout.korapay.com/" + ref + "/pay"
    result = {"reference": ref, "currency": "NGN", "status": "success", "amount": "5400", "amount_paid": "5390"}
    calls = []

    def provider(config, verb, path, **kwargs):
        calls.append((verb, path))
        if verb == "POST":
            assert kwargs["json"]["amount"] == 5400
            assert kwargs["json"]["customer"] == {"email": EMAIL}
            return {"reference": ref, "checkout_url": checkout_url}
        assert path == "/" + ref
        return result

    monkeypatch.setattr(sf.korapay, "provider_call", provider)
    assert stock() == ["C"]
    assert get(url)["korapay_ready"]
    post(url, korapay_action="start")
    post(url, korapay_action="start")
    assert get(url)["korapay_checkout_url"] == checkout_url
    assert calls == [("POST", "/initialize")]
    assert client.get("/payments/korapay/return", query_string={"reference": ref}).location == url
    post(url)
    assert not db.orders.find_one() and payment(url)["korapay_needs_review"]
    result["amount_paid"] = "5400"
    post(url)
    post(url)
    assert payment(url)["korapay_verified_reference"] == ref
    assert get(url)["items"] == ["A", "B"]
    assert db.orders.count_documents({}) == 1 and stock() == ["C"]


def test_korapay_wallet_recovers_from_signed_provider_notification(monkeypatch):
    import hashlib
    import hmac
    import json

    set_up_korapay()
    register()
    url = deposit("korapay")
    ref = "SMK-" + payment(url)["ref_id"]

    def provider(config, verb, path, **kwargs):
        if verb == "POST":
            return {"reference": ref, "checkout_url": "https://checkout.korapay.com/" + ref + "/pay"}
        return {"reference": ref, "currency": "NGN", "status": "success", "amount": "15000.00", "amount_paid": "15000.00"}

    monkeypatch.setattr(sf.korapay, "provider_call", provider)
    get(url)
    post(url, korapay_action="start")
    data = {"reference": ref, "status": "success", "currency": "NGN", "amount": 15000}
    signature = hmac.new(b"sk_live_fixture", json.dumps(data, separators=(",", ":")).encode(), hashlib.sha256).hexdigest()
    payload = {"event": "charge.success", "data": data}
    notification = app.test_client()
    assert notification.post("/payments/korapay/webhook", data=json.dumps(payload), content_type="application/json",
                             headers={"x-korapay-signature": signature}).status_code == 204
    assert balance() == 0
    sf.korapay.retry_due(db, shop, app.config, shop.utcnow())
    post(url)
    assert balance() == 10 and payment(url)["status"] == "completed"
    assert db.wallet_ledger.count_documents({"source": "storefront_topup"}) == 1


def bulk_listing(limit=0):
    db.products.update_one({}, {"$set": {"stock": ["A", "B"]}})
    db.storefront_listings.update_one({"_id": db.products.find_one()["_id"]},
        {"$set": {"allow_bulk": True, "bulk_limit": limit}}, upsert=True)


@pytest.mark.parametrize("wallet", [False, True])
def test_bulk_private_fulfillment_and_owner_alert(wallet):
    bulk_listing()
    if wallet:
        register()
        db.users.update_one({}, {"$set": {"wallet_usdt": 50}})
    page = get(checkout + "?quantity=20")
    assert page["initial_quantity"] == 20
    assert not {"bulk", "stock", "available_count", "bulk_shortage"} & page["product"].keys()
    if wallet:
        args = dict(ticket=page["ticket"], quantity=20)
        url = post(checkout, **args)
        assert post(checkout, **args) == url and balance() == 14
    else:
        url = direct(20)
        assert payment(url)["guest_stock_held"] is False
        assert transfer(url, "less") == "web_payment_open" and not db.orders.find_one()
        assert transfer(url) == transfer(url) == "completed"
    order = db.orders.find_one()
    assert order["status"] == "manual_paid" and order["bulk_shortage"] == 18
    assert db.orders.count_documents({}) == 1 and stock() == ["A", "B"]
    data = get(url)
    assert data["order"]["status"] == "paid" and "bulk_shortage" not in str(data)
    with patch.object(sf.tools, "send_email") as send:
        send.return_value = "sent"
        for _ in range(2):
            sf.tools.send_owner_alerts(app, shop.utcnow())
        send.assert_called_once()
        body = send.call_args.args[-1]
        assert order["order_id"] in body and "all 20" in body and "Short by 18" in body


def test_bulk_limits_stale_tickets_and_normal_delivery():
    bulk_listing()
    register()
    db.users.update_one({}, {"$set": {"wallet_usdt": 50}})
    page = get(checkout)
    for update in ({"bulk_limit": 5}, {"allow_bulk": False}):
        db.storefront_listings.update_one({}, {"$set": update})
        post(checkout, ticket=page["ticket"], quantity=20)
        direct(20, ticket=page["guest_ticket"])
        assert not db.pending_payments.find_one() and not db.orders.find_one() and balance() == 50
    bulk_listing()
    url = post(checkout, ticket=get(checkout)["ticket"], quantity=2)
    assert get(url)["order"]["status"] == "delivered" and not stock()
    assert not get(checkout)["guest_ticket"]


@pytest.mark.parametrize("settings,limit", [
    ({}, 2), ({"allow_bulk": False, "bulk_limit": 50}, 2), ({"allow_bulk": "false"}, 2),
    ({"allow_bulk": True, "bulk_limit": 6}, 6), ({"allow_bulk": True}, 99999),
])
def test_quantity_inputs_follow_saved_listing(settings, limit):
    db.products.update_one({}, {"$set": {"stock": ["A", "B"], "max_order_quantity": 100}})
    db.storefront_listings.insert_one({"_id": db.products.find_one()["_id"], **settings})
    product = get("/product/" + pid)["product"]
    assert product["max"] == limit and "stock" not in product
    page = get(checkout + "?quantity=17")
    assert page["product"]["max"] == limit and page["initial_quantity"] == min(limit, 17)
    post("/cart/" + pid, action="add", quantity=1)
    assert get("/cart")["cart_items"][0]["product"]["max"] == limit
    db.storefront_listings.update_one({}, {"$set": {"allow_bulk": False}})
    assert get("/product/" + pid)["product"]["max"] == 2
    assert get(checkout)["product"]["max"] == 2


def test_private_profile_photo_handle_and_removal():
    from PIL import Image
    from io import BytesIO
    register(False)
    photo = BytesIO()
    Image.frombytes("RGB", (400, 400), os.urandom(480000)).save(photo, "PNG")
    photo.seek(0)
    post("/profile", name="Alex", username="@Alex_1", photo=(photo, "photo.png"))
    account = client.get("/profile", headers={"X-Storefront-View":"next"}).json["context"]["account"]
    assert account["username"] == "alex_1" and account["email"] == EMAIL
    url = account["photo"]
    response = client.get(url)
    assert response.mimetype == "image/webp" and "no-store" in response.headers["Cache-Control"]
    assert max(Image.open(BytesIO(response.data)).size) <= 256
    assert app.test_client().get(url).status_code == 404
    db.storefront_accounts.insert_one({"_id":"another@example.test", "shop_handle":"taken"})
    for handle in ("TaKen", "admin", "xy", "weird!"):
        post("/profile", name="Invalid", username=handle)
        assert db.storefront_accounts.find_one({"_id":EMAIL})["name"] == "Alex"
    post("/profile", name="Invalid", photo=(BytesIO(b"not a photo"), "test.png"))
    assert client.get(url).status_code == 200
    post("/profile", name="Alex", username="", remove_photo="1")
    assert client.get(url).status_code == 404
    assert "shop_handle" not in db.storefront_accounts.find_one({"_id":EMAIL})


def test_restock_guide_is_published():
    slug = "where-restock-emails-go"
    assert slug in get("/blog")["guides"]
    assert len(get("/blog/"+slug)["guides"][slug]["sections"]) == 4
    assert "/blog/"+slug in client.get("/sitemap.xml").text


def test_store_identity_uses_public_contact_only():
    for email in ("orders@example.org", ""):
        shop.set_setting(db, "storefront_support", {"email": email})
        for path in ("/", "/about", "/help"):
            data = get(path)
            assert data["support_email"] == email
            if path != "/":
                assert data["email_url"] == ("mailto:" + email if email else "")


def test_public_directory_respects_search_visibility():
    key = db.products.find_one()["_id"]
    db.storefront_listings.insert_one(dict(_id=key, seo_brand="ChatGPT"))
    response = client.get("/llms.txt")
    assert response.mimetype == "text/plain"
    assert "https://stockmarkky.com/brand/chatgpt" in response.text
    db.storefront_listings.update_one({}, {"$set": {"seo_hidden": True}})
    assert "/brand/chatgpt" not in client.get("/llms.txt").text


def test_naira_prices_only_for_nigerian_accounts():
    set_up_korapay()
    key = db.products.find_one()["_id"]
    db.storefront_listings.insert_one(dict(_id=key, seo_brand="Telegram"))
    row = get("/nigeria")["products"][0]
    assert row["ngn"] is None and row["price"] == 1.8
    assert get(row["public_path"])["product"]["ngn"] is None
    assert get("/plan-finder")["estimate_rate"] is None
    assert get("/nigeria/telegram")["brand"] == "Telegram"
    assert "/nigeria/telegram" in client.get("/sitemap.xml").text
    assert "korapay" not in {m["id"] for m in get(checkout)["guest_methods"]}
    register()
    db.storefront_accounts.update_one({"_id": EMAIL}, {"$set": {"country": "GH"}})
    assert get(row["public_path"])["product"]["ngn"] is None
    assert get("/nigeria")["estimate_rate"] is None
    assert get("/plan-finder")["estimate_rate"] is None
    assert "korapay" not in {m["id"] for m in get(checkout)["guest_methods"]}


def test_nigeria_index_covers_new_products_and_removes_hidden_brands():
    key = db.products.find_one()["_id"]
    db.storefront_listings.insert_one(dict(_id=key, seo_brand="ChatGPT"))
    assert not get("/nigeria/chatgpt")["estimate_rate"]
    db.website_copy.insert_one(dict(_id=key, copy="Unsafe /api/auth/session"))
    assert get("/nigeria/chatgpt")["products"][0]["safety_notice"]
    db.storefront_listings.update_one({}, {"$set": {"seo_hidden": True}})
    assert get("/nigeria")["products"] == []
    assert client.get("/nigeria/chatgpt", headers={"X-Storefront-View":"next"}).status_code == 404
    assert "/nigeria/chatgpt" not in client.get("/sitemap.xml").text
    db.products.insert_one(dict(name="Telegram Premium 3m", price_usdt=11, enabled=True, stock=["x"]))
    shop.set_setting(db, "storefront_catalogue_revision", "updated")
    assert get("/nigeria/telegram")["products"][0]["term"] == "3 months"
    register()
    for rate in ("NaN", -1, None):
        shop.set_setting(db, "website_naira", {"enabled": True, "rate": rate})
        assert get("/nigeria")["estimate_rate"] is None


def test_daily_naira_fallback_is_cached_and_never_used_for_checkout():
    app.config.update(PUBLIC_REFERENCE_ENABLED=True, SHOP_KORAPAY_ENABLED=True, SHOP_KORAPAY_SECRET="sk_live_fixture")
    with patch.object(sf.requests, "get") as fetch:
        fetch.return_value.json.return_value = dict(result="success", base_code="USD",
            rates={"NGN":1400.50}, time_last_update_unix=int(sf.time.time()))
        assert get("/nigeria")["estimate_rate"] is None
        assert get("/")["products"][0]["ngn"] is None
        assert get("/plan-finder")["estimate_rate"] is None
        fetch.assert_not_called()
        register()
        assert get("/nigeria")["estimate_rate"] == 1400.50
        assert get("/")["products"][0]["ngn"] == 1400.50
        assert "korapay" not in {m["id"] for m in get(checkout)["guest_methods"]}
        assert get("/nigeria")["estimate_rate"] == 1400.50
        shop.set_setting(db, "website_naira", {"enabled": True, "rate": 1600})
        assert get("/nigeria")["estimate_rate"] == 1600
        assert fetch.call_count == 1


def test_stale_reference_is_not_shown():
    register()
    app.config["PUBLIC_REFERENCE_ENABLED"] = True
    with patch.object(sf.requests, "get") as fetch:
        fetch.return_value.json.return_value = dict(result="success", base_code="USD",
            rates={"NGN":1400}, time_last_update_unix=int(sf.time.time())-200000)
        assert get("/nigeria")["estimate_rate"] is None
        assert get("/")["products"][0]["ngn"] is None
        assert fetch.call_count == 1


@pytest.mark.parametrize("country", ["", "US", "GH"])
def test_naira_is_account_scoped_after_country_change(country):
    set_up_korapay()
    register()
    row = get("/")["products"][0]
    assert row["ngn"] == get(row["public_path"])["product"]["ngn"] == 1500
    assert get("/plan-finder")["estimate_rate"] == 1500
    post("/plan-finder", amount="15000", currency="NGN")
    db.storefront_accounts.update_one({"_id": EMAIL}, {"$set": {"country": country}})
    for url in ["/", "/catalogue", "/nigeria", "/plan-finder"]:
        assert all(p["ngn"] is None for p in get(url)["products"])
    assert get("/plan-finder")["budget"] is None
    post("/plan-finder", amount="12", currency="USD")
    post("/plan-finder", amount="900", currency="NGN")
    assert get("/plan-finder")["budget"] == {"currency":"USD", "amount":"12"}


def test_plan_finder_privacy_minimum_order_and_safety():
    set_up_korapay()
    key = db.products.find_one()["_id"]
    db.products.update_one({"_id":key},{"$set":{"min_order_quantity":2}})
    db.products.insert_one(dict(name="Sold out", enabled=True, price_usdt=1, stock=[]))
    db.products.insert_one(dict(name="Unsafe", description="/api/auth/session", enabled=True, price_usdt=1, stock=["x"]))
    data = get("/plan-finder")
    assert [p["min"] for p in data["products"]] == [2]
    assert "/plan-finder" in client.get("/sitemap.xml").text
    assert "/sell" not in client.get("/sitemap.xml").text
    register(False)
    assert client.post("/plan-finder", data={"amount":"15"}).status_code == 403
    post("/plan-finder",amount="15000",currency="NGN")
    assert get("/plan-finder")["budget"] == {"amount":"15000","currency":"NGN"}
    assert get("/plan-finder",app.test_client())["budget"] is None
    post("/plan-finder",amount="nan",currency="USD")
    assert get("/plan-finder")["budget"]["amount"] == "15000"
    post("/plan-finder",amount="19",currency="USD",selected=pid)
    assert get("/plan-finder")["budget"]["plans"]==[pid]
    post("/plan-finder",amount="10",currency="USD",selected="unknown")
    assert get("/plan-finder")["budget"]["amount"]=="19"
    post("/plan-finder",clear="1")
    assert not get("/plan-finder")["budget"]


def test_supplier_requires_approval_and_never_publishes():
    assert get("/sell")["supplier"] is None
    assert client.post("/sell", data={"csrf":client.csrf,"action":"apply"}).status_code == 403
    register(False)
    post("/sell",action="apply",company="Example test",reference="RC123",country="NG",rights="1")
    assert get("/sell")["supplier"]["state"] == "Pending"
    offer=dict(action="offer",name="Example voucher",region="Nigeria",cost="3.10",terms="One voucher",rights="1")
    assert client.post("/sell",data=dict(offer,csrf=client.csrf)).status_code==403
    db.market_suppliers.update_one({},{"$set":{"state":"Approved"}})
    post("/sell",**offer)
    post("/sell",**offer)
    assert db.market_offers.count_documents({})==1
    assert not get("/sell",app.test_client())["offers"]
    ref=get("/sell")["offers"][0]["_id"]
    db.market_offers.update_one({},{"$set":{"supplier":"other"}})
    assert client.post("/sell",data={"csrf":client.csrf,"action":"withdraw","offer":ref}).status_code==404
    assert not get("/sell")["offers"]
    assert db.products.count_documents({})==1


def test_merchant_feed_approved_public_products_only():
    from xml.etree import ElementTree
    ns = {"g":"http://base.google.com/ns/1.0"}
    def feed():
        response = client.get("/google-products.xml")
        assert response.status_code == 200 and response.headers["X-Robots-Tag"] == "noindex"
        return ElementTree.fromstring(response.data).findall("channel/item")
    key = db.products.find_one()["_id"]
    db.storefront_listings.insert_one(dict(_id=key, seo_brand="Sample", image_version="a"*28,
                                           seo_description="One month & one device"))
    product = get("/")["products"][0]
    assert feed() == []
    app.config["GOOGLE_PRODUCTS"] = product["public_path"].split("/")[-1]
    item, = feed()
    assert item.findtext("g:price", namespaces=ns) == "1.80 USD"
    assert item.findtext("g:availability", namespaces=ns) == "in_stock"
    assert item.findtext("g:description", namespaces=ns) == "One month & one device"
    assert item.findtext("g:link", namespaces=ns) == "https://stockmarkky.com"+product["public_path"]
    assert item.findtext("g:excluded_destination", namespaces=ns) == "Shopping_ads"
    db.products.update_one({}, {"$set":{"stock":[], "price_usdt":4}})
    shop.set_setting(db,"storefront_catalogue_revision","new")
    item, = feed()
    assert item.findtext("g:price", namespaces=ns) == "4.00 USD"
    assert item.findtext("g:availability", namespaces=ns) == "out_of_stock"
    db.website_copy.insert_one(dict(_id=key, copy="/api/auth/session"))
    assert feed() == []
    db.website_copy.delete_many({})
    db.storefront_listings.update_one({}, {"$set":{"seo_hidden":True}})
    assert feed() == []

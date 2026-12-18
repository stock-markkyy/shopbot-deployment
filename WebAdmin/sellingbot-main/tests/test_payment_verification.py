"""Offline regression tests for provider settlement and duplicate claims."""
import asyncio
import os
import time
from dataclasses import replace
from decimal import Decimal
from unittest.mock import patch

import mongomock
import pytest

settings = mongomock.MongoClient()
settings.shopbot.runtime_config.insert_one({"key": "telegram_bot_token", "value": "test-only"})
with patch.dict(os.environ, MONGO_URI="mongodb://localhost", DB_NAME="shopbot"), \
        patch("pymongo.MongoClient", return_value=settings):
    import database
    from utils import binance_pay, bscscan

TX_HASH = "0x" + "a" * 64
WALLET = "0x" + "1" * 40


def test_chain_discovery_verifies_candidate_receipt(monkeypatch):
    calls = []

    async def explorer(cfg, expected, lookback, wallet):
        return {"hash": TX_HASH, "source": "explorer"}, None

    async def verify(tx_hash, expected, **criteria):
        calls.append((tx_hash, criteria))
        return bscscan.UsdtCheckResult(True, "receipt", {"hash": tx_hash, "finalized": True})

    monkeypatch.setattr(bscscan, "_details_via_legacy_explorer", explorer)
    monkeypatch.setattr(bscscan, "verify_usdt_tx_hash_detailed", verify)
    now = int(time.time())
    result = asyncio.run(bscscan.check_usdt_received_detailed(
        "2.111", wallet_address=WALLET, min_timestamp=now-60, max_timestamp=now+60,
    ))
    assert result.found and result.tx["finalized"] is True
    assert calls == [(TX_HASH, dict(wallet_address=WALLET, network="bep20", amount_tolerance=0,
                                  min_timestamp=now-60, max_timestamp=now+60))]


def test_stalled_rpc_leaves_time_for_finalized_receipt_from_backup(monkeypatch):
    cfg = bscscan.NETWORKS["bep20"]
    urls = ["https://slow.example.test", "https://ready.example.test"]
    monkeypatch.setitem(bscscan.NETWORKS, "bep20", replace(cfg, rpc_urls=urls))
    monkeypatch.setattr(bscscan, "RECEIPT_PROVIDER_TIMEOUT_SECONDS", 0.02)
    block_hash = "0x" + "b" * 64
    now = int(time.time())
    block = {"number": "0x64", "hash": block_hash, "timestamp": hex(now)}
    receipt = {"status": "0x1", "transactionHash": TX_HASH, "blockNumber": "0x64",
               "blockHash": block_hash, "logs": [
                   {"address": cfg.contract, "topics": [bscscan.TRANSFER_TOPIC, "0x" + "0"*64,
                                                         bscscan._address_to_topic(WALLET)],
                    "data": hex(2 * 10 ** cfg.decimals)}
               ]}
    called = set()

    async def rpc(url, method, params):
        called.add(url)
        if url == urls[0]:
            await asyncio.sleep(2)
            pytest.fail("The slow provider exceeded its receipt verification budget")
        return {"eth_chainId": hex(int(cfg.chainid)), "eth_blockNumber": "0xc8",
                "eth_getTransactionReceipt": receipt, "eth_getBlockByNumber": block}[method]

    monkeypatch.setattr(bscscan, "_rpc_call", rpc)
    result = asyncio.run(bscscan.verify_usdt_tx_hash_detailed(
        TX_HASH, "2.000", network="bep20", wallet_address=WALLET, amount_tolerance=0,
        min_timestamp=now-1, max_timestamp=now+60,
    ))
    assert called == set(urls)
    assert result.found and result.tx["finalized"] is True
    assert any("TimeoutError" in reason for reason in result.errors)


@pytest.mark.parametrize("field", ["confirmations", "contractAddress"])
def test_explorer_ignores_incomplete_records(field):
    cfg = bscscan.NETWORKS["bep20"]
    row = dict(hash=TX_HASH, to=WALLET, contractAddress=cfg.contract,
               confirmations=cfg.required_confirmations, timeStamp=int(time.time()),
               value=str(2 * 10 ** cfg.decimals))
    assert bscscan._match_api_transfer(cfg, [row], Decimal("2"), 60, WALLET)
    del row[field]
    assert bscscan._match_api_transfer(cfg, [row], Decimal("2"), 60, WALLET) is None


def test_usdt_claim_requires_finality_and_is_unique(monkeypatch):
    class AsyncPayments:
        def __init__(self):
            self.rows = mongomock.MongoClient().shopbot.pending_payments
            self.rows.create_index("usdt_transaction_hash", unique=True,
                                   name="uniq_usdt_transaction_hash_nonempty",
                                   partialFilterExpression={"usdt_transaction_hash": {"$type": "string", "$gt": ""}})
            for ref in ("first", "second"):
                self.rows.insert_one(dict(ref_id=ref, status="waiting", method="usdt"))

        async def create_index(self, key, *, name, unique, partialFilterExpression):
            index = self.rows.index_information()[name]
            assert index["key"] == [(key, 1)] and index["unique"] == unique
            assert index["partialFilterExpression"] == partialFilterExpression
            return name

        async def find_one(self, *args, **kwargs):
            return self.rows.find_one(*args, **kwargs)

        async def find_one_and_update(self, *args, **kwargs):
            return self.rows.find_one_and_update(*args, **kwargs)

    class DB:
        pending_payments = AsyncPayments()

    monkeypatch.setattr(database, "get_db", lambda: DB)

    async def check():
        payment = dict(hash=TX_HASH, network="bep20", value_usdt="2.00")
        assert await database.confirm_pending_usdt_payment_if_waiting("first", payment) is None
        payment["finalized"] = True
        claimed = await database.confirm_pending_usdt_payment_if_waiting("first", payment)
        assert claimed["status"] == "confirmed" and claimed["usdt_transaction_hash"] == TX_HASH
        assert await database.confirm_pending_usdt_payment_if_waiting("second", payment) is None

    asyncio.run(check())


@pytest.mark.parametrize("field,value", [
    ("orderType", "C2C_HOLDING"), ("amount", "-2.0"), ("currency", "OTHER"),
    ("transactionTime", 0), ("status", "PENDING"), ("transactionId", "different"),
])
def test_binance_requires_incoming_invoice_matched_payment(field, value):
    now = int(time.time())
    row = dict(transactionId="test123", orderType="C2C", currency="USDT", amount="2.0",
               transactionTime=(now-1)*1000)
    criteria = dict(transaction_id="test123", expires_at=now+60)
    assert binance_pay.find_matching_binance_pay_transaction([row], "2.0", now-60, **criteria).found
    row[field] = value
    assert not binance_pay.find_matching_binance_pay_transaction([row], "2.0", now-60, **criteria).found

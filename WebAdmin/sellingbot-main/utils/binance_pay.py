"""Binance Pay history polling helpers.

This uses the regular Binance SAPI Pay Trade History endpoint:
GET /sapi/v1/pay/transactions

It is intentionally read-only. The bot matches positive incoming USDT Pay
transactions against the exact unique amount assigned to a pending order/wallet
load.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode

import aiohttp

from config import (
    BINANCE_API_BASE_URL,
    BINANCE_API_KEY,
    BINANCE_API_SECRET,
    BINANCE_PAY_HISTORY_LOOKBACK_SECONDS,
    BINANCE_RECV_WINDOW_MS,
)

logger = logging.getLogger(__name__)

USDT_QUANT = Decimal("0.001")
USDT_LEGACY_QUANT = Decimal("0.000001")
_SERVER_TIME_OFFSET_MS: int | None = None
_SERVER_TIME_OFFSET_EXPIRES_AT = 0.0


@dataclass(slots=True)
class BinancePayHistoryResult:
    transactions: list[dict[str, Any]]
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass(slots=True)
class BinancePayCheckResult:
    found: bool
    transaction: dict[str, Any] | None = None
    error: str | None = None

    def short_error_text(self) -> str:
        if self.found:
            tx_id = (self.transaction or {}).get("transactionId", "")
            return f"found tx {tx_id}" if tx_id else "found"
        return self.error or "not found"


@dataclass(slots=True)
class _RuntimeBinanceConfig:
    api_key: str
    api_secret: str
    base_url: str
    recv_window_ms: int
    lookback_seconds: int


def _amount_key(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _expected_amount_key(expected: Decimal) -> Decimal:
    """Use 3 decimals for new payments, but preserve old 6-decimal pending amounts."""
    if expected == expected.quantize(USDT_QUANT):
        return expected.quantize(USDT_QUANT)
    return expected.quantize(USDT_LEGACY_QUANT)


def _amount_match_details(actual: Decimal, expected: Decimal) -> dict | None:
    """Return match metadata only when the actual USDT amount exactly matches."""
    try:
        expected_q = _expected_amount_key(expected)
        # Do not round/truncate the actual Binance Pay transaction amount.
        if actual != expected_q:
            return None
        diff = abs(actual - expected_q).quantize(USDT_LEGACY_QUANT)
    except Exception:
        return None

    return {
        "actual": actual,
        "expected": expected_q,
        "difference": diff,
        "type": "exact",
    }


def _ms_from_created_at(created_at: Any) -> int:
    try:
        seconds = float(created_at)
    except (TypeError, ValueError):
        seconds = time.time()
    return max(0, int(seconds * 1000))


def _int_setting(value: Any, default: int, *, minimum: int | None = None) -> int:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        parsed = int(default)
    if minimum is not None:
        parsed = max(minimum, parsed)
    return parsed


async def _load_runtime_config(settings=None) -> _RuntimeBinanceConfig:
    """Load Binance API settings live from MongoDB, with config.py values as fallback.

    Earlier builds loaded these once at process startup. That meant saving or
    correcting Binance credentials in WebAdmin did not affect the running bot
    until a restart, and the background watcher could keep polling with empty or
    old credentials. Reloading here makes Check Payment and auto-polling use the
    latest WebAdmin secret settings.
    """
    api_key = (BINANCE_API_KEY or "").strip()
    api_secret = (BINANCE_API_SECRET or "").strip()
    base_url = (BINANCE_API_BASE_URL or "https://api.binance.com").strip() or "https://api.binance.com"
    recv_window_ms = _int_setting(BINANCE_RECV_WINDOW_MS, 5000, minimum=1000)
    lookback_seconds = _int_setting(BINANCE_PAY_HISTORY_LOOKBACK_SECONDS, 3600, minimum=60)

    if settings is None:
        try:
            import database as db

            settings = await db.get_setting("secret_settings", {})
        except Exception:
            logger.warning("Could not reload Binance settings from DB; using startup settings")
    if isinstance(settings, dict):
        api_key = str(settings.get("binance_api_key") or api_key).strip()
        api_secret = str(settings.get("binance_api_secret") or api_secret).strip()
        base_url = str(settings.get("binance_api_base_url") or base_url).strip()
        recv_window_ms = _int_setting(settings.get("binance_recv_window_ms", recv_window_ms), recv_window_ms, minimum=1000)
        lookback_seconds = _int_setting(settings.get("binance_pay_history_lookback_seconds", lookback_seconds), lookback_seconds, minimum=60)

    return _RuntimeBinanceConfig(
        api_key=api_key,
        api_secret=api_secret,
        base_url=base_url.rstrip("/"),
        recv_window_ms=recv_window_ms,
        lookback_seconds=lookback_seconds,
    )


def _signed_query(params: dict[str, Any], api_secret: str) -> str:
    query = urlencode(params)
    signature = hmac.new(
        api_secret.encode("utf-8"),
        query.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{query}&signature={signature}"


async def _get_server_time_offset_ms(base_url: str, *, force_refresh: bool = False) -> int:
    """Return Binance server-time offset to avoid -1021 timestamp errors."""
    global _SERVER_TIME_OFFSET_MS, _SERVER_TIME_OFFSET_EXPIRES_AT

    now = time.time()
    if not force_refresh and _SERVER_TIME_OFFSET_MS is not None and now < _SERVER_TIME_OFFSET_EXPIRES_AT:
        return _SERVER_TIME_OFFSET_MS

    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(f"{base_url}/api/v3/time") as response:
                payload = await response.json(content_type=None)
                server_time = int(payload.get("serverTime"))
                local_time = int(time.time() * 1000)
                _SERVER_TIME_OFFSET_MS = server_time - local_time
                _SERVER_TIME_OFFSET_EXPIRES_AT = now + 600
                return _SERVER_TIME_OFFSET_MS
    except Exception as exc:
        logger.warning("Could not sync Binance server time, using local clock: %s", exc)
        _SERVER_TIME_OFFSET_MS = 0
        _SERVER_TIME_OFFSET_EXPIRES_AT = now + 60
        return 0


async def fetch_binance_pay_history(
    start_time_ms: int,
    end_time_ms: int | None = None,
    *,
    limit: int = 100,
    settings=None,
) -> BinancePayHistoryResult:
    """Fetch Binance Pay history from the authenticated account.

    Binance returns both incoming and outgoing Pay activity. Positive amounts are
    income, so matching code below ignores negative amounts.
    """
    cfg = await _load_runtime_config(settings)
    if not cfg.api_key or not cfg.api_secret:
        return BinancePayHistoryResult([], "Binance API key/secret is not configured in WebAdmin Secret Settings")

    now_ms = int(time.time() * 1000)
    end_ms = int(end_time_ms or now_ms)
    lookback_ms = max(60, int(cfg.lookback_seconds or 3600)) * 1000

    requested_start_ms = int(start_time_ms or (end_ms - lookback_ms))
    # Do not scan older than the configured lookback window; this keeps the
    # high-weight Binance endpoint fast and avoids stale rows causing huge ranges.
    safe_start_ms = max(0, min(requested_start_ms, end_ms), end_ms - lookback_ms)

    # Keep a small safety lookback for clock skew / delayed row creation.
    safe_start_ms = max(0, safe_start_ms - 120_000)

    async def _request_once(*, force_time_sync: bool = False) -> tuple[int, Any]:
        offset_ms = await _get_server_time_offset_ms(cfg.base_url, force_refresh=force_time_sync)
        params = {
            "startTime": safe_start_ms,
            "endTime": end_ms,
            "limit": max(1, min(int(limit or 100), 100)),
            "recvWindow": max(1000, int(cfg.recv_window_ms or 5000)),
            "timestamp": int(time.time() * 1000) + offset_ms,
        }
        url = f"{cfg.base_url}/sapi/v1/pay/transactions?{_signed_query(params, cfg.api_secret)}"
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, headers={"X-MBX-APIKEY": cfg.api_key}) as response:
                payload = await response.json(content_type=None)
                return response.status, payload

    try:
        status, payload = await _request_once()
        code = str(payload.get("code") if isinstance(payload, dict) else "")
        # Binance returns -1021 when the local server clock differs too much.
        if status >= 400 and code == "-1021":
            status, payload = await _request_once(force_time_sync=True)
        if status >= 400:
            return BinancePayHistoryResult([], f"Binance API HTTP {status}: {payload}")
    except Exception as exc:
        logger.warning("Binance Pay history request failed: %s", type(exc).__name__)
        return BinancePayHistoryResult([], "Binance Pay history request failed")

    if not isinstance(payload, dict):
        return BinancePayHistoryResult([], "Binance API returned an unexpected response")

    success = payload.get("success")
    code = str(payload.get("code") or "")
    if success is False or (code and code != "000000"):
        return BinancePayHistoryResult([], f"Binance API error {code or 'unknown'}: {payload.get('message') or payload}")

    data = payload.get("data") or []
    if not isinstance(data, list):
        return BinancePayHistoryResult([], "Binance API response did not include a transaction list")

    return BinancePayHistoryResult([tx for tx in data if isinstance(tx, dict)])


def find_matching_binance_pay_transaction(
    transactions: list[dict[str, Any]],
    expected_usdt: Any,
    created_at: Any,
    *,
    used_transaction_ids: set[str] | None = None,
    transaction_id: str | None = None,
    expires_at: float | int | None = None,
) -> BinancePayCheckResult:
    expected = _amount_key(expected_usdt)
    if expected is None or expected <= 0:
        return BinancePayCheckResult(False, error="invalid expected Binance Pay amount")

    created_ms = _ms_from_created_at(created_at)
    used = {str(key).casefold() for key in (used_transaction_ids or ())}
    matches = []
    for tx in transactions:
        tx_id = str(tx.get("transactionId") or tx.get("tranId") or "").strip().casefold()
        if not tx_id or tx_id in used or (transaction_id and tx_id != transaction_id.casefold()):
            continue
        if str(tx.get("orderType") or "").upper().strip() not in {"C2C", "PAY"}:
            continue
        if str(tx.get("currency") or "").upper().strip() != "USDT":
            continue
        status = str(tx.get("status") or tx.get("transactionStatus") or "").upper().strip()
        if status and status not in {"SUCCESS", "COMPLETED", "PAID"}:
            continue
        actual = _amount_key(tx.get("amount"))
        if actual is None or actual <= 0:
            continue
        match = _amount_match_details(actual, expected)
        if match is None:
            continue
        try:
            tx_time = int(tx["transactionTime"])
        except (KeyError, TypeError, ValueError):
            continue
        if tx_time < created_ms or tx_time > int(time.time() * 1000):
            continue
        if expires_at is not None and tx_time >= int(expires_at * 1000):
            continue
        matches.append((tx_time, {**tx, "transactionId": tx_id,
                                  "match_actual_usdt": str(actual),
                                  "match_expected_usdt": str(expected),
                                  "match_difference_usdt": str(match["difference"]),
                                  "match_type": match["type"]}))
    if matches:
        return BinancePayCheckResult(True, transaction=min(matches, key=lambda match: match[0])[1])
    return BinancePayCheckResult(False, error="matching incoming USDT Binance Pay transaction not found")


async def check_binance_pay_received_detailed(
    expected_usdt: Any,
    created_at: Any,
    *,
    used_transaction_ids: set[str] | None = None,
    transaction_id: str | None = None,
    expires_at: float | int | None = None,
    settings=None,
) -> BinancePayCheckResult:
    start_ms = _ms_from_created_at(created_at)
    end_ms = min(int(expires_at * 1000), int(time.time() * 1000)) if expires_at is not None else None
    history = await fetch_binance_pay_history(start_ms, end_ms, settings=settings)
    if not history.ok:
        return BinancePayCheckResult(False, error=history.error)
    return find_matching_binance_pay_transaction(
        history.transactions,
        expected_usdt,
        created_at,
        used_transaction_ids=used_transaction_ids, transaction_id=transaction_id, expires_at=expires_at,
    )

"""
handlers/wallet.py — Wallet top-up and balance commands.

Commands:
  /wallet            — Show balance
  /loadwallet        — Start wallet top-up flow

Top-up flow:
  1. User picks method (INR via UPI / USDT via BEP20 / USDT via Binance Pay)
  2. User enters amount
  3. Payment flow is initiated (same as order payment)
  4. On confirmation, wallet is credited
"""

import uuid
from telegram import Update, InlineKeyboardMarkup
from telegram.ext import ContextTypes

import database as db
from utils.i18n import tr
from utils.crypto import UniqueUsdtAmountUnavailable, generate_unique_usdt_amount
from utils.menu_buttons import styled_button
from utils.messages import _compact_amount
from utils.wallet_history import (
    WALLET_HISTORY_PAGE_SIZE,
    format_wallet_history_text,
    wallet_history_keyboard,
)

# Track users in wallet top-up flow: { user_id: { step, currency, amount } }
_wallet_flow: dict[int, dict] = {}


def _payment_enabled(settings: dict, method: str) -> bool:
    return db.payment_method_enabled(settings, method)


def clear_wallet_flow(user_id: int | str | None) -> None:
    """Clears an active wallet top-up amount session for this user."""
    try:
        uid = int(user_id or 0)
    except (TypeError, ValueError):
        return
    _wallet_flow.pop(uid, None)


def _fmt_amount(value: float, currency: str) -> str:
    if currency == "inr":
        return f"₹{value:.2f}"
    return f"${value:.2f}"


def _wallet_min_amount(settings: dict, currency: str) -> float:
    limits = settings.get("wallet_limits") if isinstance(settings, dict) else {}
    if not isinstance(limits, dict):
        limits = {}
    if currency == "inr":
        return db.parse_positive_float(limits.get("min_inr"), 50, minimum=0.01)
    return db.parse_positive_float(limits.get("min_usdt"), 1, minimum=0.0001)


def wallet_balance_lines(user: dict | None, settings: dict, lang: str) -> list[str]:
    user = user or {}
    return [
        tr(lang, f"wallet_{currency}_balance", balance=_compact_amount(user.get(f"wallet_{currency}")))
        for currency in ("usdt", "inr")
        if _payment_enabled(settings, f"wallet_{currency}")
    ]


async def wallet_menu(user: dict | None, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    balances = wallet_balance_lines(user, await db.get_payment_settings(), lang)
    text = "\n\n".join((
        tr(lang, "wallet_title"),
        "\n".join(balances) if balances else tr(lang, "wallet_no_currency"),
    ))
    return text, InlineKeyboardMarkup([
        [styled_button(tr(lang, "btn_topup"), "nav:loadwallet", style="success")],
        [styled_button(tr(lang, "wallet_history_title"), "wallethistory:0")],
        [styled_button(tr(lang, "btn_main_menu"), "nav:back")],
    ])


async def wallet_topup_menu(lang: str) -> tuple[str, InlineKeyboardMarkup]:
    settings = await db.get_payment_settings()
    methods = (
        ("usdt", "usdt", "wallet_topup_usdt", "topup_guide_bep20"),
        ("polygon", "polygon_usdt", "wallet_topup_polygon", "topup_guide_polygon"),
        ("binance", "binance_usdt", "wallet_topup_binance", "topup_guide_binance"),
        ("upi", "inr", "wallet_topup_inr", "topup_guide_upi"),
    )
    rows = []
    notes = []
    for method, currency, label, note in methods:
        if _payment_enabled(settings, method):
            notes.append(tr(lang, note))
            rows.append([styled_button(tr(lang, label), f"wallet_currency:{currency}", style="success")])
    text = tr(lang, "load_wallet_none")
    if notes:
        text = "\n\n".join((tr(lang, "load_wallet_title"), "\n".join(notes), tr(lang, "topup_guide_next")))
    rows.extend([
        [
            styled_button(tr(lang, "btn_wallet"), "nav:wallet"),
            styled_button(tr(lang, "wallet_history_title"), "wallethistory:0"),
        ],
        [
            styled_button(tr(lang, "btn_support"), "nav:support"),
            styled_button(tr(lang, "btn_main_menu"), "nav:back"),
        ],
    ])
    return text, InlineKeyboardMarkup(rows)


async def cmd_wallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user = await db.get_user(user_id)
    lang = await db.get_user_language(user_id)
    if not user:
        await update.message.reply_text(tr(lang, "start_first"))
        return

    text, keyboard = await wallet_menu(user, lang)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)


async def cmd_load_wallet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user = await db.get_user(user_id)
    lang = await db.get_user_language(user_id)
    if not user:
        await update.message.reply_text(tr(lang, "start_first"))
        return
    text, keyboard = await wallet_topup_menu(lang)
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)




async def cmd_wallet_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show this user's wallet top-up history, 10 per page."""
    user = update.effective_user
    user_id = user.id
    await db.upsert_user(user_id, user.username or "")
    lang = await db.get_user_language(user_id)
    if await db.is_blocked(user_id):
        await update.message.reply_text(tr(lang, "blocked"))
        return

    total_count = await db.count_user_wallet_logs(user_id)
    logs = await db.get_user_wallet_logs(user_id, limit=WALLET_HISTORY_PAGE_SIZE, skip=0)
    await update.message.reply_text(
        format_wallet_history_text(logs, page=0, total_count=total_count, lang=lang),
        parse_mode="Markdown",
        reply_markup=wallet_history_keyboard(0, total_count, "wallethistory", back_callback="nav:wallet", load_again_callback="nav:loadwallet"),
    )


async def handle_wallet_history_page(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle Wallet History pagination for normal users."""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    await db.upsert_user(user_id, query.from_user.username or "")
    lang = await db.get_user_language(user_id)
    if await db.is_blocked(user_id):
        await query.edit_message_text(tr(lang, "blocked"))
        return

    try:
        page = int(query.data.split(":", 1)[1])
    except Exception:
        page = 0

    total_count = await db.count_user_wallet_logs(user_id)
    total_pages = max(1, (total_count + WALLET_HISTORY_PAGE_SIZE - 1) // WALLET_HISTORY_PAGE_SIZE) if total_count else 1
    page = max(0, min(page, total_pages - 1))
    logs = await db.get_user_wallet_logs(user_id, limit=WALLET_HISTORY_PAGE_SIZE, skip=page * WALLET_HISTORY_PAGE_SIZE)
    await query.edit_message_text(
        format_wallet_history_text(logs, page=page, total_count=total_count, lang=lang),
        parse_mode="Markdown",
        reply_markup=wallet_history_keyboard(page, total_count, "wallethistory", back_callback="nav:wallet", load_again_callback="nav:loadwallet"),
    )


async def handle_wallet_currency_select(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    lang = await db.get_user_language(user_id)
    currency = query.data.split(":", 1)[1]

    if currency not in {"inr", "usdt", "polygon_usdt", "binance_usdt"}:
        await query.edit_message_text(tr(lang, "invalid_topup"))
        return

    settings = await db.get_payment_settings()
    method_key = {"inr": "upi", "usdt": "usdt", "polygon_usdt": "polygon", "binance_usdt": "binance"}[currency]
    if not _payment_enabled(settings, method_key):
        await query.edit_message_text(tr(lang, "topup_unavailable"))
        return

    _wallet_flow[user_id] = {"step": "amount", "currency": currency}
    min_amount = _wallet_min_amount(settings, "inr" if currency == "inr" else "usdt")
    if currency == "inr":
        unit = "₹ (INR)"
        method_note = tr(lang, "method_upi")
        minimum = _fmt_amount(min_amount, "inr")
    elif currency == "binance_usdt":
        unit = "$ (USDT)"
        method_note = tr(lang, "method_binance_pay")
        minimum = _fmt_amount(min_amount, "usdt")
    elif currency == "polygon_usdt":
        unit = "$ (USDT)"
        method_note = tr(lang, "method_polygon_auto")
        minimum = _fmt_amount(min_amount, "usdt")
    else:
        unit = "$ (USDT)"
        method_note = tr(lang, "method_bep20_auto")
        minimum = _fmt_amount(min_amount, "usdt")

    await query.edit_message_text(
        tr(lang, "topup_prompt", unit=unit, method_note=method_note, minimum=minimum),
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[styled_button(tr(lang, "btn_back"), "nav:loadwallet")]])
    )

async def handle_wallet_amount_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Returns True if message was consumed as wallet amount input."""
    user_id = update.effective_user.id
    lang = await db.get_user_language(user_id)
    if user_id not in _wallet_flow or _wallet_flow[user_id].get("step") != "amount":
        return False

    state = _wallet_flow[user_id]
    try:
        amount = float(update.message.text.strip())
    except ValueError:
        await update.message.reply_text(tr(lang, "enter_valid_number"))
        return True

    currency = state["currency"]
    settings = await db.get_payment_settings()
    method_key = {"inr": "upi", "usdt": "usdt", "polygon_usdt": "polygon", "binance_usdt": "binance"}.get(currency, "")
    if not _payment_enabled(settings, method_key):
        _wallet_flow.pop(user_id, None)
        await update.message.reply_text(tr(lang, "topup_no_longer"))
        return True

    min_amount = _wallet_min_amount(settings, "inr" if currency == "inr" else "usdt")
    if amount < min_amount:
        await update.message.reply_text(
            tr(lang, "minimum_topup", amount=_fmt_amount(min_amount, 'inr' if currency == 'inr' else 'usdt'))
        )
        return True

    _wallet_flow.pop(user_id, None)

    ref_id = f"wallet_{uuid.uuid4().hex[:8].upper()}"

    if currency == "inr":
        amount_inr = round(amount, 2)
        await db.create_pending_payment(
            user_id=user_id, ref_id=ref_id, pay_type="wallet",
            method="upi", expected_inr=amount_inr, expected_usdt=0.0,
            unique_usdt=0.0, currency="inr", load_amount=amount_inr
        )
        from handlers.payment import initiate_upi_payment
        await initiate_upi_payment(
            update, context, user_id, ref_id, amount_inr,
            description=f"{tr(lang, 'wallet_topup_id')} `{ref_id}` | ₹{amount_inr:.2f}"
        )

    elif currency == "binance_usdt":
        amount_usdt = round(amount, 2)
        try:
            unique_usdt = await generate_unique_usdt_amount(amount_usdt)
        except UniqueUsdtAmountUnavailable:
            await update.message.reply_text(
                "⚠️ Too many active Binance Pay payments are using this exact amount right now. Please try again in a few minutes."
            )
            return True
        await db.create_pending_payment(
            user_id=user_id, ref_id=ref_id, pay_type="wallet",
            method="binance", expected_inr=0.0, expected_usdt=amount_usdt,
            unique_usdt=unique_usdt, currency="usdt", load_amount=amount_usdt
        )
        from handlers.payment import initiate_binance_payment
        await initiate_binance_payment(
            update, context, user_id, ref_id,
            amount_usdt=unique_usdt,
            description=f"{tr(lang, 'wallet_topup_id')} `{ref_id}` | ${amount_usdt:.2f} USDT"
        )

    else:  # usdt via BEP20 or Polygon
        amount_usdt = round(amount, 2)
        method = "polygon" if currency == "polygon_usdt" else "usdt"
        try:
            unique_usdt = await generate_unique_usdt_amount(amount_usdt)
        except UniqueUsdtAmountUnavailable:
            await update.message.reply_text(
                "⚠️ Too many active USDT payments are using this exact amount right now. Please try again in a few minutes."
            )
            return True
        await db.create_pending_payment(
            user_id=user_id, ref_id=ref_id, pay_type="wallet",
            method=method, expected_inr=0.0, expected_usdt=amount_usdt,
            unique_usdt=unique_usdt, currency="usdt", load_amount=amount_usdt
        )
        from handlers.payment import initiate_usdt_payment
        await initiate_usdt_payment(
            update, context, user_id, ref_id,
            amount_inr=0, unique_usdt=unique_usdt,
            description=f"{tr(lang, 'wallet_topup_id')} `{ref_id}` | ${amount_usdt:.2f} USDT",
            method=method
        )

    return True

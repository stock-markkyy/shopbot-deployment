"""Check current membership before interactive bot access; never cache a join forever."""

import asyncio
from types import SimpleNamespace
import logging
import time
import re

import database as db
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, RetryAfter, TelegramError
from telegram.ext import ApplicationHandlerStop
from utils.channel_gate_settings import (
    channel_gate_enabled, chat_member_is_joined, validate_channel_settings, validate_group_join_link,
)
from utils.group_notifications import settings as group_notification_settings
from utils.i18n import LANGUAGE_NAMES, normalize_lang, tr

logger = logging.getLogger(__name__)
CALLBACK_PREFIX = "channel_gate:"


async def _language(update, saved_user, enabled):
    value = saved_user.get("language") or saved_user.get("language_code") or update.effective_user.language_code
    lang = normalize_lang(str(value or "en").replace("_", "-").split("-", 1)[0])
    return lang if lang in enabled else "en"


def _keyboard(kind, join_url, lang, enabled, unavailable=False):
    rows = []
    if not unavailable:
        rows.append([InlineKeyboardButton(tr(lang, f"btn_join_{kind}"), url=join_url)])
    rows.append([InlineKeyboardButton(tr(lang, "btn_retry_channel_check" if unavailable else "btn_check_channel_join"), callback_data=CALLBACK_PREFIX + "check")])
    if len(enabled) > 1:
        rows.append([InlineKeyboardButton(LANGUAGE_NAMES[code], callback_data=CALLBACK_PREFIX + "language:" + code) for code in enabled])
    return InlineKeyboardMarkup(rows)


async def _show_prompt(update, context, text, markup=None):
    query = update.callback_query
    if query and query.message:
        try:
            await query.edit_message_text(text, reply_markup=markup, parse_mode=None)
            return
        except BadRequest as error:
            if "message is not modified" in str(error).lower():
                return
            # Old/deleted messages may no longer be editable. Send a fresh prompt.
    if update.effective_message:
        await update.effective_message.reply_text(text, reply_markup=markup, parse_mode=None)
    else:
        await context.bot.send_message(update.effective_user.id, text, reply_markup=markup, parse_mode=None)


def _ttl(settings):
    try:
        return min(60, max(0, int(settings.get('required_channel_cache_seconds', 30))))
    except (TypeError, ValueError):
        return 30


def _required_chats(settings):
    return [kind for kind in ("channel", "group") if channel_gate_enabled(settings.get(f"required_{kind}_enabled"))]


def _chat_reference(settings, kind):
    if kind == "group":
        return group_notification_settings(settings)["group_notifications_chat_id"]
    return str(settings.get("required_channel_id") or "").strip()


def _chat_to_check(settings, kind):
    chat_id = _chat_reference(settings, kind)
    if kind == "group":
        return chat_id, validate_group_join_link(True, chat_id, settings.get("required_group_join_url"))
    validated = validate_channel_settings(True, chat_id, settings.get("required_channel_join_url"))
    return chat_id, validated["required_channel_join_url"]


async def handle_membership_update(update, context):
    event = update.chat_member
    settings = await db.get_secret_settings()
    references = {_chat_reference(settings, "channel"), _chat_reference(settings, "group")}
    identifiers = {str(event.chat.id), '@' + str(event.chat.username or '').casefold()}
    uid = event.new_chat_member.user.id
    for reference in references:
        if reference.casefold() not in identifiers:
            continue
        key = (reference, uid)
        context.bot_data.setdefault('channel_membership_cache', {}).pop(key, None)
        # Do not let a check that started before this event cache old membership.
        if context.bot_data.get('channel_membership_inflight', {}).get(key):
            context.bot_data.setdefault('channel_membership_revisions', {})[key] = (
                time.monotonic_ns(), chat_member_is_joined(event.new_chat_member))


async def _check_membership(context, chat_id, user_id, ttl, *, force=False, refresh=False):
    cache = context.bot_data.setdefault('channel_membership_cache', {})
    key = (chat_id, user_id)
    cached = cache.get(key)
    if not force and ttl and cached and cached[0] > time.monotonic():
        return True
    if not refresh:
        cache.pop(key, None)
    if context.bot_data.get("channel_membership_retry_until", 0) > time.monotonic():
        return None
    inflight = context.bot_data.setdefault('channel_membership_inflight', {})
    revisions = context.bot_data.setdefault('channel_membership_revisions', {})
    revision = revisions.get(key)
    inflight[key] = inflight.get(key, 0) + 1
    try:
        member = await context.bot.get_chat_member(
            chat_id=int(chat_id) if chat_id.startswith("-") else chat_id, user_id=user_id,
            read_timeout=3, connect_timeout=3, write_timeout=3, pool_timeout=3,
        )
        joined = chat_member_is_joined(member)
        if revisions.get(key) != revision:
            # Trust the newer signed membership event, not the old RPC result.
            return bool(revisions.get(key, (None, False))[1])
        if not joined:
            cache.pop(key, None)
        if joined and ttl:
            if len(cache) >= 10000:
                cache.pop(next(iter(cache)), None)
            cache[key] = (time.monotonic() + ttl, True)
        return joined
    except RetryAfter as error:
        delay = error.retry_after
        seconds = delay.total_seconds() if hasattr(delay, "total_seconds") else float(delay)
        context.bot_data["channel_membership_retry_until"] = time.monotonic() + seconds + 1
        logger.warning("Membership checks temporarily rate limited by Telegram.")
    except TelegramError as error:
        logger.warning("Membership check failed (%s). Check the chat ID and bot admin access.", type(error).__name__)
    finally:
        inflight[key] -= 1
        if not inflight[key]:
            inflight.pop(key, None)
            revisions.pop(key, None)
    return None


async def refresh_recent_memberships(context):
    raw = await db.get_secret_settings()
    ttl = _ttl(raw)
    targets = _required_chats(raw)
    if not targets or not ttl:
        return
    chat_ids = set()
    for kind in targets:
        try:
            chat_id, _ = _chat_to_check(raw, kind)
            chat_ids.add(chat_id)
        except ValueError:
            continue
    cache = context.bot_data.setdefault('channel_membership_cache', {})
    recent = context.bot_data.setdefault('channel_membership_recent', {})
    current = time.monotonic()
    for key, last_seen in list(recent.items()):
        if last_seen < current - 300 or key[0] not in chat_ids:
            recent.pop(key, None)
            cache.pop(key, None)
    ahead = min(10, max(0.5, ttl / 3))
    due = sorted([(key, value) for key, value in cache.items() if key in recent and value[0] <= current + ahead],
                 key=lambda row: row[1][0])[:4]
    for key, _ in due:
        await _check_membership(context, key[0], key[1], ttl, force=True, refresh=True)
        if context.bot_data.get('channel_membership_retry_until', 0) > time.monotonic():
            break


async def start_membership_cache_refresh(application):
    task = application.bot_data.get('channel_membership_refresh_task')
    if task is not None and not task.done():
        return
    context = SimpleNamespace(bot=application.bot, bot_data=application.bot_data)
    async def worker():
        while True:
            try:
                await refresh_recent_memberships(context)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                logger.warning('Background membership refresh failed (%s).', type(error).__name__)
            await asyncio.sleep(1)
    application.bot_data['channel_membership_refresh_task'] = asyncio.create_task(worker())


async def require_channel_membership(update, context):
    user = update.effective_user
    if not user or user.is_bot:
        return
    raw_settings = await db.get_secret_settings()
    targets = _required_chats(raw_settings)
    if "group" in targets and getattr(update.effective_chat, 'type', None) != 'private':
        # Keep private invite links out of group conversations.
        raise ApplicationHandlerStop
    message = getattr(update, 'message', None)
    match = re.match(r'^/start(?:@\w+)?\s+product_([a-fA-F0-9]{24})\s*$', str(getattr(message, 'text', '') or ''))
    if match:
        context.user_data['pending_product_link'] = match.group(1).lower()
    poll_link = re.match(r'^/start(?:@\w+)?\s+poll_([A-F0-9]{12})\s*$', str(getattr(message, 'text', '') or ''))
    if poll_link:
        context.user_data['pending_poll_link'] = poll_link.group(1)
    if not targets:
        return
    saved_user = await db.upsert_user(user.id, user.username or "")
    enabled = await db.get_enabled_languages()
    lang = await _language(update, saved_user, enabled)
    query = update.callback_query
    data = str(query.data or "") if query else ""
    language_choice = None
    if data.startswith(CALLBACK_PREFIX + "language:"):
        language_choice = data[len(CALLBACK_PREFIX + "language:"):]
    elif data.startswith("lang:"):
        language_choice = data[len("lang:"):]
    if language_choice in enabled:
        lang = await db.set_user_language(user.id, language_choice)
    if saved_user.get("blocked"):
        if query:
            await query.answer(tr(lang, "blocked"), show_alert=True)
        await _show_prompt(update, context, tr(lang, "blocked"))
        raise ApplicationHandlerStop
    for kind in targets:
        try:
            chat_id, join_url = _chat_to_check(raw_settings, kind)
            joined = await _check_membership(
                context, chat_id, user.id, _ttl(raw_settings), force=data == CALLBACK_PREFIX + 'check',
            )
        except ValueError:
            logger.error("Required %s settings are invalid. Check WebAdmin Secret Settings.", kind)
            joined, join_url = None, ""
        if joined is not True:
            break
        recent = context.bot_data.setdefault('channel_membership_recent', {})
        key = (chat_id, user.id)
        if len(recent) >= 10000 and key not in recent:
            recent.pop(next(iter(recent)), None)
        recent[key] = time.monotonic()
    else:
        return
    if query:
        product_link = re.fullmatch(r'(?:product_id|favorite_buy_id|favorite_product_id):([a-fA-F0-9]{24})', data)
        if product_link:
            context.user_data['pending_product_link'] = product_link.group(1).lower()
    unavailable = joined is None
    key = f"{kind}_check_unavailable" if unavailable else f"{kind}_join_required"
    if query:
        alert_key = key if unavailable else f"{kind}_not_joined"
        await query.answer(tr(lang, alert_key), show_alert=True)
    await _show_prompt(update, context, tr(lang, key), _keyboard(kind, join_url, lang, enabled, unavailable))
    raise ApplicationHandlerStop


async def handle_channel_gate_action(update, context):
    """Runs only after the membership and maintenance guards have allowed access."""
    query = update.callback_query
    enabled = await db.get_enabled_languages()
    data = str(query.data or "")
    if data.startswith(CALLBACK_PREFIX + "language:"):
        code = data[len(CALLBACK_PREFIX + "language:"):]
        if code in enabled:
            await db.set_user_language(query.from_user.id, code)
    saved_user = await db.upsert_user(query.from_user.id, query.from_user.username or "")
    lang = await _language(update, saved_user, enabled)
    await query.answer(tr(lang, "channel_join_verified"))
    await _show_home(update, context)


async def _show_home(update, context):
    # Lazy import keeps the guard independent of the shop/payment modules.
    from handlers.user import show_start
    await show_start(update, context)

"""Show a quiet, temporary loading message for slower private bot interactions."""

import asyncio
import logging

from pymongo.errors import PyMongoError
from telegram.error import TelegramError

import database as db
from utils.i18n import tr

logger = logging.getLogger(__name__)
LOADING_DELAY_SECONDS = 0.8
LOADING_MIN_VISIBLE_SECONDS = 1.0
LOADING_MAX_VISIBLE_SECONDS = 3.0
REQUEST_TIMEOUTS = {
    "connect_timeout": 3.0,
    "read_timeout": 3.0,
    "write_timeout": 3.0,
    "pool_timeout": 1.0,
}


def start_callback_loading(application, update) -> asyncio.Event | None:
    query = getattr(update, "callback_query", None)
    chat = getattr(update, "effective_chat", None)
    if query is None or not isinstance(query.data, str) or getattr(chat, "type", None) != "private":
        return None

    finished = asyncio.Event()
    application.create_task(_show_loading(application.bot, chat.id, query, finished), update=update)
    return finished


async def _show_loading(bot, chat_id: int, query, finished: asyncio.Event) -> None:
    try:
        await asyncio.wait_for(finished.wait(), timeout=LOADING_DELAY_SECONDS)
        return
    except asyncio.TimeoutError:
        pass

    default_language = query.from_user.language_code or "en"
    try:
        lang = await asyncio.wait_for(db.get_user_language(query.from_user.id, default_language), timeout=0.35)
    except (asyncio.TimeoutError, PyMongoError):
        lang = default_language

    if finished.is_set():
        return

    message = None
    try:
        message = await bot.send_loading_message(
            chat_id=chat_id,
            text=tr(lang, "callback_loading"),
            message_thread_id=getattr(query.message, "message_thread_id", None),
            disable_notification=True,
            **REQUEST_TIMEOUTS,
        )
        await asyncio.sleep(LOADING_MIN_VISIBLE_SECONDS)
        try:
            await asyncio.wait_for(
                finished.wait(), timeout=LOADING_MAX_VISIBLE_SECONDS - LOADING_MIN_VISIBLE_SECONDS,
            )
        except asyncio.TimeoutError:
            pass
    except TelegramError as error:
        logger.debug("Could not show callback loading message (%s)", type(error).__name__)
    finally:
        if message is not None:
            try:
                await bot.delete_message(chat_id=chat_id, message_id=message.message_id, **REQUEST_TIMEOUTS)
            except TelegramError as error:
                logger.debug("Could not remove callback loading message (%s)", type(error).__name__)

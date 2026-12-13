"""Show a temporary hourglass for buttons and commands in private chats."""

import asyncio
import logging

from telegram.error import TelegramError
from telegram.ext import filters

logger = logging.getLogger(__name__)
BUTTON_LOADING_DELAY_SECONDS = 0.8
LOADING_MIN_VISIBLE_SECONDS = 1.0
LOADING_MAX_VISIBLE_SECONDS = 3.0
REQUEST_TIMEOUTS = {
    "connect_timeout": 3.0,
    "read_timeout": 3.0,
    "write_timeout": 3.0,
    "pool_timeout": 1.0,
}


def start_loading_indicator(application, update) -> asyncio.Event | None:
    chat = getattr(update, "effective_chat", None)
    if getattr(chat, "type", None) != "private":
        return None

    query = getattr(update, "callback_query", None)
    if query is not None and isinstance(query.data, str):
        source_message = query.message
        delay = BUTTON_LOADING_DELAY_SECONDS
    else:
        source_message = getattr(update, "message", None)
        if source_message is None or not filters.COMMAND.filter(source_message):
            return None
        delay = 0.0

    thread_id = getattr(source_message, "message_thread_id", None)
    finished = asyncio.Event()
    application.create_task(_show_loading(application.bot, chat.id, thread_id, finished, delay), update=update)
    return finished


async def _show_loading(bot, chat_id: int, thread_id: int | None, finished: asyncio.Event, delay: float) -> None:
    if delay:
        try:
            await asyncio.wait_for(finished.wait(), timeout=delay)
            return
        except asyncio.TimeoutError:
            pass
        if finished.is_set():
            return

    message = None
    try:
        message = await bot.send_loading_message(
            chat_id=chat_id,
            text="⏳",
            message_thread_id=thread_id,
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
        logger.debug("Could not show loading indicator (%s)", type(error).__name__)
    finally:
        if message is not None:
            try:
                await bot.delete_message(chat_id=chat_id, message_id=message.message_id, **REQUEST_TIMEOUTS)
            except TelegramError as error:
                logger.debug("Could not remove loading indicator (%s)", type(error).__name__)

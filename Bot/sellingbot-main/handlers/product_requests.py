"""Collect customer requests for the private WebAdmin inbox."""

import logging
from datetime import datetime, timezone

from pymongo.errors import PyMongoError
from telegram import InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

import database as db
from utils.i18n import tr
from utils.menu_buttons import styled_button

logger = logging.getLogger(__name__)
PENDING_REQUEST = "pending_product_request"
MAX_REQUEST_LENGTH = 240


def _back_to_shop(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[styled_button(tr(lang, "btn_back_shop"), "nav:shop")]])


def clear_product_request(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop(PENDING_REQUEST, None)


async def start_product_request(update: Update, context: ContextTypes.DEFAULT_TYPE, lang: str) -> None:
    if getattr(update.effective_chat, "type", None) != "private":
        return

    query = update.callback_query
    prompt = tr(lang, "product_request_prompt")
    try:
        await query.edit_message_text(prompt, reply_markup=_back_to_shop(lang))
    except BadRequest as error:
        if "message is not modified" not in str(error).lower():
            raise
    context.user_data[PENDING_REQUEST] = True


async def handle_product_request_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if not context.user_data.get(PENDING_REQUEST) or getattr(update.effective_chat, "type", None) != "private":
        return False

    message = update.message
    if not message or not message.text or message.text.lstrip().startswith("/"):
        return False

    user = update.effective_user
    lang = await db.get_user_language(user.id)
    product = " ".join(message.text.split())
    if not product or len(product) > MAX_REQUEST_LENGTH:
        await message.reply_text(tr(lang, "product_request_length", limit=MAX_REQUEST_LENGTH))
        return True

    try:
        await db.get_db().product_requests.update_one(
            {"_id": f"{update.effective_chat.id}:{message.message_id}"},
            {"$setOnInsert": {
                "user_id": user.id,
                "username": user.username or "",
                "product": product,
                "status": "new",
                "created_at": datetime.now(timezone.utc),
            }},
            upsert=True,
        )
    except PyMongoError as error:
        logger.warning("Could not save product request (%s)", type(error).__name__)
        await message.reply_text(tr(lang, "product_request_retry"))
        return True

    clear_product_request(context)
    await message.reply_text(tr(lang, "product_request_saved"), reply_markup=_back_to_shop(lang))
    return True

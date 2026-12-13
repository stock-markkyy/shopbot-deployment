"""Telegram inline button styles for the bot's customer menus."""

from telegram import InlineKeyboardButton


def styled_button(text: str, callback_data: str | None = None, *, url: str | None = None,
                  style: str = "primary") -> InlineKeyboardButton:
    # The deployed Telegram client library forwards new Bot API fields here.
    return InlineKeyboardButton(text, callback_data=callback_data, url=url, api_kwargs={"style": style})

"""Validation shared by the Telegram membership gate and WebAdmin settings."""

import re
from urllib.parse import urlsplit


def channel_gate_enabled(value) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _validate_destination(enabled, chat_id, join_url, *, kind):
    chat_id = str(chat_id or "").strip()
    join_url = str(join_url or "").strip()
    numeric_pattern = r"-100[0-9]{1,13}" if kind == "channel" else r"-[1-9][0-9]{0,15}"
    if chat_id and not (
        re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{4,31}", chat_id)
        or (re.fullmatch(numeric_pattern, chat_id) and abs(int(chat_id)) < 2**52)
    ):
        raise ValueError(f"Required {kind} must be an @username or a valid numeric {kind} ID.")
    if enabled and not chat_id:
        raise ValueError(f"Enter the required {kind} before enabling {kind} membership.")
    if not join_url and chat_id.startswith("@"):
        join_url = "https://t.me/" + chat_id[1:]
    if join_url:
        parsed = urlsplit(join_url)
        if not (
            parsed.scheme == "https"
            and parsed.netloc.lower() in {"t.me", "telegram.me"}
            and not parsed.query and not parsed.fragment
            and re.fullmatch(r"/(?:[A-Za-z][A-Za-z0-9_]{4,31}|\+[A-Za-z0-9_-]+|joinchat/[A-Za-z0-9_-]+)", parsed.path)
        ):
            raise ValueError(f"{kind.title()} join link must be an HTTPS Telegram {kind} or invite link.")
        if chat_id.startswith("@") and parsed.path.lower() != "/" + chat_id[1:].lower():
            if not parsed.path.startswith(("/+", "/joinchat/")):
                raise ValueError(f"The public join link must match the required {kind} username.")
        join_url = "https://t.me" + parsed.path
    if enabled and not join_url:
        raise ValueError(f"A private {kind} requires a Telegram invite link.")
    return chat_id, join_url


def validate_channel_settings(enabled, channel_id, join_url) -> dict:
    enabled = channel_gate_enabled(enabled)
    channel_id, join_url = _validate_destination(enabled, channel_id, join_url, kind="channel")
    return {
        "required_channel_enabled": "1" if enabled else "0",
        "required_channel_id": channel_id,
        "required_channel_join_url": join_url,
    }


def validate_group_join_link(enabled, group_id, join_url) -> str:
    _, join_url = _validate_destination(channel_gate_enabled(enabled), group_id, join_url, kind="group")
    return join_url


def chat_member_is_joined(member) -> bool:
    return member.status in {"member", "administrator", "creator"} or (
        member.status == "restricted" and bool(getattr(member, "is_member", False))
    )

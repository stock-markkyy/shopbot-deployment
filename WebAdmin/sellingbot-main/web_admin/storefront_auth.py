"""Email verification and Telegram identity linking for the storefront."""

import base64
import hashlib
import hmac
import json
import re
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlencode

import jwt
import requests
from pymongo import ReturnDocument
from flask import current_app

TELEGRAM_ISSUER = "https://oauth.telegram.org"
RESEND_EMAIL_API = "https://api.resend.com/emails"
EMAIL_RE = re.compile(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+")
CODE_RE = re.compile(r"[0-9]{6}")


def email_ready(config) -> bool:
    transport = config.get("SHOP_RESEND_API_KEY") or config.get("SHOP_SMTP_HOST")
    return bool(config.get("SHOP_SECRET_CONFIGURED") and transport and config.get("SHOP_EMAIL_FROM"))


def normalize_email(value: str) -> str | None:
    cleaned = value.strip().lower()
    return cleaned if len(cleaned) <= 254 and EMAIL_RE.fullmatch(cleaned) else None


def _code_digest(secret: str, challenge: str, code: str) -> str:
    return hmac.new(secret.encode(), f"{challenge}:{code}".encode(), hashlib.sha256).hexdigest()


def send_signin_code(config, recipient: str, code: str) -> None:
    subject = f'{config["SHOP_NAME"]} sign-in code'
    body = f"Your sign-in code is {code}. It expires in 10 minutes."
    send_email(config, recipient, subject, body)


def send_email(config, recipient: str, subject: str, body: str) -> None:
    api_key = config.get("SHOP_RESEND_API_KEY")
    if api_key:
        try:
            with requests.post(
                RESEND_EMAIL_API,
                headers={"Authorization": f"Bearer {api_key}"},
                json={"from": config["SHOP_EMAIL_FROM"], "to": [recipient], "subject": subject, "text": body},
                timeout=(4, 8), allow_redirects=False,
            ) as response:
                if not 200 <= response.status_code < 300:
                    raise OSError(f"Email provider returned HTTP {response.status_code}.")
                result = response.json()
                if not isinstance(result, dict) or not isinstance(result.get("id"), str) or not result["id"]:
                    raise OSError("Email provider did not acknowledge delivery.")
        except requests.RequestException as error:
            raise OSError("Email provider could not be reached.") from error
        return

    message = EmailMessage()
    message["From"] = config["SHOP_EMAIL_FROM"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    tls = ssl.create_default_context()
    host, port = config["SHOP_SMTP_HOST"], config["SHOP_SMTP_PORT"]
    client = smtplib.SMTP_SSL(host, port, timeout=8, context=tls) if port == 465 else smtplib.SMTP(host, port, timeout=8)
    with client as smtp:
        if port != 465:
            smtp.starttls(context=tls)
        if config["SHOP_SMTP_USER"]:
            smtp.login(config["SHOP_SMTP_USER"], config["SHOP_SMTP_PASSWORD"])
        smtp.send_message(message)


def begin_email(db, config, *, email: str, previous: str | None, now, order_ref: str | None = None) -> str:
    collection = db.storefront_email_challenges
    if previous:
        collection.delete_one({"_id": previous})
    challenge = secrets.token_urlsafe(24)
    code = f"{secrets.randbelow(1_000_000):06d}"
    collection.insert_one({
        "_id": challenge, "email": email, "attempts": 0,
        "digest": _code_digest(config["SECRET_KEY"], challenge, code),
        "expires_at": now + timedelta(minutes=10),
    })
    try:
        if order_ref:
            send_email(config, email, f'{config["SHOP_NAME"]} order access code',
                       f"Your access code for order {order_ref} is {code}. It expires in 10 minutes.")
        else:
            send_signin_code(config, email, code)
    except (OSError, ValueError, smtplib.SMTPException):
        collection.delete_one({"_id": challenge})
        raise
    return challenge


def verify_email(db, config, *, challenge: str, code: str, now) -> str | None:
    if not CODE_RE.fullmatch(code):
        return None
    collection = db.storefront_email_challenges
    record = collection.find_one_and_update(
        {"_id": challenge, "expires_at": {"$gt": now}, "attempts": {"$lt": 5}},
        {"$inc": {"attempts": 1}}, return_document=ReturnDocument.AFTER,
    )
    digest = _code_digest(config["SECRET_KEY"], challenge, code)
    if not record or not hmac.compare_digest(record["digest"], digest):
        return None
    consumed = collection.delete_one({"_id": challenge, "digest": digest, "expires_at": {"$gt": now}})
    if not consumed.deleted_count:
        return None
    return record["email"]


def telegram_ready(config) -> bool:
    return bool(config.get("SHOP_URL") and config.get("SHOP_TELEGRAM_CLIENT_ID") and config.get("SHOP_TELEGRAM_SECRET"))


def telegram_link_request(config, *, now, email: str) -> tuple[str, dict]:
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    parameters = {
        "client_id": config["SHOP_TELEGRAM_CLIENT_ID"], "redirect_uri": config["SHOP_URL"] + "/auth/telegram/callback",
        "response_type": "code", "scope": "openid profile", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    return TELEGRAM_ISSUER + "/auth?" + urlencode(parameters), {
        "state": state, "verifier": verifier, "started_at": now.timestamp(), "email": email,
    }


class TelegramLinkError(ValueError):
    """A verification failure with a message safe for deployment logs."""


class TelegramSigningKeyClient(jwt.PyJWKClient):
    """Fetch Telegram's signing keys with HTTP compression support."""

    def fetch_data(self):
        try:
            with requests.get(
                self.uri,
                headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate"},
                timeout=self.timeout,
                allow_redirects=False,
            ) as response:
                if response.status_code != 200:
                    raise TelegramLinkError(f"Telegram signing keys endpoint returned HTTP {response.status_code}")
                data = json.loads(response.content)
        except requests.RequestException as error:
            raise TelegramLinkError(f"Telegram signing keys request failed ({type(error).__name__})") from error
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise TelegramLinkError("Telegram signing keys endpoint returned unreadable JSON") from error

        if not isinstance(data, dict):
            raise TelegramLinkError("Telegram signing keys endpoint returned an invalid key set")
        jwt.PyJWKSet.from_dict(data)
        if self.jwk_set_cache is not None:
            self.jwk_set_cache.put(data)
        return data


def telegram_user_id(config, code: str, verifier: str) -> int:
    client_id = config["SHOP_TELEGRAM_CLIENT_ID"]
    with requests.post(
        TELEGRAM_ISSUER + "/token",
        auth=(client_id, config["SHOP_TELEGRAM_SECRET"]),
        data={"grant_type": "authorization_code", "code": code, "client_id": client_id,
              "code_verifier": verifier, "redirect_uri": config["SHOP_URL"] + "/auth/telegram/callback"},
        timeout=(4, 8), allow_redirects=False,
    ) as response:
        try:
            data = response.json()
        except ValueError:
            data = None
        if response.status_code != 200:
            error = data.get("error") if isinstance(data, dict) else None
            known_errors = (
                "invalid_client", "invalid_grant", "invalid_request", "invalid_scope",
                "server_error", "temporarily_unavailable", "unauthorized_client",
                "unsupported_grant_type",
            )
            detail = f": {error}" if error in known_errors else ""
            raise TelegramLinkError(f"Telegram token exchange returned HTTP {response.status_code}{detail}")
        if not isinstance(data, dict):
            raise TelegramLinkError("Telegram token exchange returned an invalid JSON response")
        token = data.get("id_token")
    if not isinstance(token, str) or len(token) > 12000:
        raise TelegramLinkError("Telegram token exchange did not return a usable identity token")
    algorithm = jwt.get_unverified_header(token).get("alg")
    if algorithm not in {"RS256", "ES256"}:
        raise TelegramLinkError("Telegram identity token uses an unsupported signing algorithm")
    jwks = current_app.extensions["shop_telegram_jwks"]
    key = jwks.get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token, key, algorithms=[algorithm], audience=client_id, issuer=TELEGRAM_ISSUER,
        options={"require": ["iss", "aud", "sub", "exp", "iat", "id"]}, leeway=15,
    )
    audience = claims["aud"]
    if (claims.get("azp") and claims["azp"] != client_id) or (
        isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != client_id
    ):
        raise TelegramLinkError("Telegram identity token names a different authorized app")
    user_id = claims["id"]
    if isinstance(user_id, str) and re.fullmatch(r"[0-9]{1,19}", user_id):
        user_id = int(user_id)
    if type(user_id) is not int or not 0 < user_id < 2**63:
        raise TelegramLinkError("Telegram identity token did not contain a valid wallet user ID")
    return user_id

"""Refresh ltoken_v2 / cookie_token_v2 from a long-lived stoken.

Mirrors genshin.py fetch_cookie_with_stoken_v2 and torikushiii/hoyolab-auto:
POST account/ma-passport/token/getBySToken with dst_token_types 2 (ltoken)
and 4 (cookie_token).
"""

from __future__ import annotations

import hashlib
import logging
import random
import string
import time

from hoyo_auto.auth import _cookie_map, fill_cookie_aliases
from hoyo_auto.client import HOYOLAB_HEADERS, HoyoClient

logger = logging.getLogger(__name__)

REFRESH_URL = "https://sg-public-api.hoyoverse.com/account/ma-passport/token/getBySToken"
APP_ID = "c9oqaq3s3gu8"
# Public DS salt used by genshin.py for app_login / stoken refresh.
DS_SALT_APP_LOGIN = "IZPgfb0dRPtBeLuFkdDznSZ6f4wWt6y2"

TOKEN_TYPE_LTOKEN = 2
TOKEN_TYPE_COOKIE_TOKEN = 4


def _dynamic_secret() -> str:
    t = int(time.time())
    r = "".join(random.choices(string.ascii_letters, k=6))
    h = hashlib.md5(f"salt={DS_SALT_APP_LOGIN}&t={t}&r={r}".encode()).hexdigest()
    return f"{t},{r},{h}"


def extract_stoken(raw: str) -> str | None:
    cookies = _cookie_map(raw)
    return cookies.get("stoken") or cookies.get("stoken_v2") or None


def extract_mid(raw: str) -> str | None:
    cookies = _cookie_map(raw)
    return cookies.get("mid") or cookies.get("ltmid_v2") or cookies.get("account_mid_v2") or None


def has_stoken(raw: str) -> bool:
    return bool(extract_stoken(raw) and extract_mid(raw))


def upsert_cookie(raw: str, updates: dict[str, str]) -> str:
    cookies = _cookie_map(raw)
    for key, value in updates.items():
        if value:
            cookies[key] = value
    return "; ".join(f"{k}={v}" for k, v in cookies.items())


def refresh_tokens(client: HoyoClient, raw_cookie: str) -> str:
    """Return cookie string with refreshed ltoken_v2 and cookie_token_v2.

    If stoken/mid are missing or the API fails, the original cookie is returned.
    """
    stoken = extract_stoken(raw_cookie)
    mid = extract_mid(raw_cookie)
    if not stoken or not mid:
        logger.info(
            "No stoken+mid in cookie — skipping token refresh "
            "(browser cookies usually lack stoken)"
        )
        return raw_cookie

    cookies = fill_cookie_aliases(_cookie_map(raw_cookie))
    cookies["stoken"] = stoken
    cookies["mid"] = mid
    cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())
    ds = _dynamic_secret()
    try:
        # Match genshin.py: app DS + app_id, without HoYoLAB web client_type/Referer.
        response = client.post(
            REFRESH_URL,
            json={"dst_token_types": [TOKEN_TYPE_LTOKEN, TOKEN_TYPE_COOKIE_TOKEN]},
            hoyolab=False,
            headers={
                "Cookie": cookie_header,
                "DS": ds,
                "User-Agent": HOYOLAB_HEADERS["User-Agent"],
                "x-rpc-app_id": APP_ID,
                "x-rpc-client_type": "2",
                "Referer": "https://account.hoyoverse.com/",
                "Origin": "https://account.hoyoverse.com",
            },
        )
    except Exception as exc:
        logger.warning("stoken refresh request failed — using existing cookie: %s", exc)
        return raw_cookie

    if response.status_code != 200:
        logger.warning(
            "stoken refresh HTTP %s — using existing cookie",
            response.status_code,
        )
        return raw_cookie

    try:
        body = response.json()
    except ValueError:
        logger.warning("stoken refresh returned non-JSON — using existing cookie")
        return raw_cookie

    retcode = body.get("retcode", -1)
    if retcode != 0:
        logger.warning(
            "stoken refresh failed (retcode=%s, message=%s) — using existing cookie. "
            "Obtain a new stoken via get_stoken.py if this persists.",
            retcode,
            body.get("message"),
        )
        return raw_cookie

    updates: dict[str, str] = {}
    data = body.get("data") or {}
    for token in data.get("tokens") or []:
        token_type = token.get("token_type")
        value = token.get("token")
        if not value:
            continue
        if token_type == TOKEN_TYPE_LTOKEN:
            updates["ltoken_v2"] = value
        elif token_type == TOKEN_TYPE_COOKIE_TOKEN:
            updates["cookie_token_v2"] = value

    user_info = data.get("user_info") or {}
    aid = user_info.get("aid") or user_info.get("account_id")
    user_mid = user_info.get("mid")
    if aid:
        updates.setdefault("ltuid_v2", str(aid))
        updates.setdefault("account_id_v2", str(aid))
    if user_mid:
        updates.setdefault("ltmid_v2", str(user_mid))
        updates.setdefault("account_mid_v2", str(user_mid))
        updates.setdefault("mid", str(user_mid))

    if not updates:
        logger.warning("stoken refresh returned no tokens — using existing cookie")
        return raw_cookie

    refreshed = upsert_cookie(raw_cookie, updates)
    refreshed_map = fill_cookie_aliases(_cookie_map(refreshed))
    refreshed = "; ".join(f"{k}={v}" for k, v in refreshed_map.items())
    logger.info(
        "Refreshed %s via stoken",
        " and ".join(sorted(k for k in updates if k in ("ltoken_v2", "cookie_token_v2"))),
    )
    return refreshed

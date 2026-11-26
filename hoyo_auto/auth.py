"""Cookie parsing and account resolution."""

from __future__ import annotations

from dataclasses import dataclass

from hoyo_auto.client import HoyoClient
from hoyo_auto.errors import classify_retcode


CHECKIN_COOKIE_KEYS = ("ltoken_v2", "ltuid_v2", "ltmid_v2")
REDEEM_COOKIE_KEYS = (
    "cookie_token_v2",
    "account_mid_v2",
    "account_id_v2",
    "cookie_token",
    "account_id",
)

GAME_RECORD_URL = (
    "https://bbs-api-os.hoyolab.com/game_record/card/wapi/getGameRecordCard"
)


@dataclass(frozen=True)
class ParsedCookie:
    checkin_cookie: str
    redeem_enabled: bool


@dataclass(frozen=True)
class GameAccount:
    uid: str
    nickname: str
    region: str
    level: int
    cookie: str
    redeem_enabled: bool


def _cookie_map(raw: str) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for part in raw.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        key, value = part.split("=", 1)
        pairs[key.strip()] = value.strip()
    return pairs


def fill_cookie_aliases(cookies: dict[str, str]) -> dict[str, str]:
    """Copy legacy / genshin.py names onto the v2 keys check-in and redeem expect."""
    filled = dict(cookies)

    def first(*keys: str) -> str | None:
        for key in keys:
            value = filled.get(key)
            if value:
                return value
        return None

    mid = first("ltmid_v2", "mid", "account_mid_v2")
    uid = first("ltuid_v2", "ltuid", "account_id_v2", "account_id")
    ltoken = first("ltoken_v2", "ltoken")
    cookie_token = first("cookie_token_v2", "cookie_token")

    if mid:
        filled.setdefault("ltmid_v2", mid)
        filled.setdefault("mid", mid)
        filled.setdefault("account_mid_v2", mid)
    if uid:
        filled.setdefault("ltuid_v2", uid)
        filled.setdefault("account_id_v2", uid)
        filled.setdefault("ltuid", uid)
        filled.setdefault("account_id", uid)
    if ltoken:
        filled.setdefault("ltoken_v2", ltoken)
    if cookie_token:
        filled.setdefault("cookie_token_v2", cookie_token)
    return filled


def missing_checkin_fields(raw: str) -> list[str]:
    cookies = fill_cookie_aliases(_cookie_map(raw))
    return [k for k in CHECKIN_COOKIE_KEYS if not cookies.get(k)]


def parse_cookie(raw: str) -> ParsedCookie:
    cookies = fill_cookie_aliases(_cookie_map(raw))
    missing = [k for k in CHECKIN_COOKIE_KEYS if not cookies.get(k)]
    if missing:
        raise ValueError(
            f"Cookie missing required fields for check-in: {', '.join(missing)}"
        )

    redeem_keys = ("cookie_token_v2", "account_mid_v2", "account_id_v2")
    redeem_enabled = all(cookies.get(k) for k in redeem_keys)

    checkin_cookie = "; ".join(f"{k}={cookies[k]}" for k in CHECKIN_COOKIE_KEYS)
    if redeem_enabled:
        checkin_cookie += "; " + "; ".join(f"{k}={cookies[k]}" for k in redeem_keys)

    return ParsedCookie(checkin_cookie=checkin_cookie, redeem_enabled=redeem_enabled)


def filter_cookie(raw: str, whitelist: tuple[str, ...]) -> str:
    cookies = _cookie_map(raw)
    parts = [f"{k}={cookies[k]}" for k in whitelist if cookies.get(k)]
    return "; ".join(parts)


def extract_ltuid(raw: str) -> str:
    cookies = fill_cookie_aliases(_cookie_map(raw))
    uid = cookies.get("ltuid_v2") or cookies.get("ltuid") or cookies.get("account_id_v2")
    if not uid:
        raise ValueError("Could not find ltuid or ltuid_v2 in HOYOLAB_COOKIE")
    return uid


def resolve_game_account(
    client: HoyoClient,
    cookie: str,
    ltuid: str,
    game_id: int,
    redeem_enabled: bool,
    game_name: str,
) -> GameAccount:
    response = client.get(
        GAME_RECORD_URL,
        params={"uid": ltuid},
        headers={"Cookie": cookie},
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"{game_name}: game record lookup failed (HTTP {response.status_code})"
        )

    body = response.json()
    retcode = body.get("retcode")
    if retcode != 0:
        kind, message, _ = classify_retcode(retcode)
        raise RuntimeError(f"{game_name}: login failed — {message} (retcode={retcode}, kind={kind.value})")

    data = body.get("data") or {}
    accounts = data.get("list") or []
    match = next((a for a in accounts if a.get("game_id") == game_id), None)
    if not match:
        raise RuntimeError(
            f"{game_name}: no linked game account found for game_id={game_id}"
        )

    return GameAccount(
        uid=str(match["game_role_id"]),
        nickname=str(match.get("nickname", "Unknown")),
        region=str(match["region"]),
        level=int(match.get("level", 0)),
        cookie=cookie,
        redeem_enabled=redeem_enabled,
    )

"""Tests for stoken-based cookie refresh."""

import httpx

from hoyo_auto.client import HoyoClient
from hoyo_auto.stoken import (
    extract_mid,
    extract_stoken,
    has_stoken,
    refresh_tokens,
    upsert_cookie,
)
from tests.conftest import json_response

COOKIE_WITH_STOKEN = (
    "stoken=s-token; ltmid_v2=mid123; ltuid_v2=1; "
    "ltoken_v2=old-ltoken; cookie_token_v2=old-ctoken; "
    "account_mid_v2=mid123; account_id_v2=1"
)


def test_extract_stoken_and_mid():
    assert extract_stoken(COOKIE_WITH_STOKEN) == "s-token"
    assert extract_mid(COOKIE_WITH_STOKEN) == "mid123"
    assert has_stoken(COOKIE_WITH_STOKEN) is True
    assert has_stoken("ltoken_v2=a; ltuid_v2=b; ltmid_v2=c") is False


def test_extract_stoken_v2_alias():
    raw = "stoken_v2=v2_abc; account_mid_v2=mid"
    assert extract_stoken(raw) == "v2_abc"
    assert extract_mid(raw) == "mid"


def test_refresh_tokens_updates_ltoken_and_cookie_token():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/getBySToken")
        assert "stoken=s-token" in request.headers.get("Cookie", "")
        assert "mid=mid123" in request.headers.get("Cookie", "")
        assert request.headers.get("x-rpc-client_type") == "2"
        assert request.headers.get("x-rpc-app_id") == "c9oqaq3s3gu8"
        return json_response(
            {
                "retcode": 0,
                "data": {
                    "tokens": [
                        {"token_type": 2, "token": "new-ltoken"},
                        {"token_type": 4, "token": "new-ctoken"},
                    ]
                },
            }
        )

    client = HoyoClient()
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    refreshed = refresh_tokens(client, COOKIE_WITH_STOKEN)
    assert "ltoken_v2=new-ltoken" in refreshed
    assert "cookie_token_v2=new-ctoken" in refreshed
    assert "stoken=s-token" in refreshed


def test_refresh_tokens_makes_stoken_cookie_parseable():
    from hoyo_auto.auth import parse_cookie

    raw = "stoken=s-token; mid=mid123; ltuid_v2=1"

    def handler(request: httpx.Request) -> httpx.Response:
        return json_response(
            {
                "retcode": 0,
                "data": {
                    "tokens": [
                        {"token_type": 2, "token": "new-ltoken"},
                        {"token_type": 4, "token": "new-ctoken"},
                    ]
                },
            }
        )

    client = HoyoClient()
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    parsed = parse_cookie(refresh_tokens(client, raw))
    assert parsed.redeem_enabled is True
    assert "ltoken_v2=new-ltoken" in parsed.checkin_cookie
    assert "ltmid_v2=mid123" in parsed.checkin_cookie


def test_refresh_tokens_skips_without_stoken():
    original = "ltoken_v2=a; ltuid_v2=b; ltmid_v2=c"
    client = HoyoClient()
    client._client = httpx.Client(
        transport=httpx.MockTransport(lambda r: json_response({"retcode": 0}))
    )
    assert refresh_tokens(client, original) == original


def test_refresh_tokens_keeps_original_on_api_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return json_response({"retcode": -100, "message": "invalid"})

    client = HoyoClient()
    client._client = httpx.Client(transport=httpx.MockTransport(handler))
    assert refresh_tokens(client, COOKIE_WITH_STOKEN) == COOKIE_WITH_STOKEN


def test_upsert_cookie_replaces_values():
    merged = upsert_cookie("a=1; b=2", {"b": "9", "c": "3"})
    assert "a=1" in merged
    assert "b=9" in merged
    assert "c=3" in merged

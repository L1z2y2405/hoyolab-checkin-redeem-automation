"""Interactive HoYoverse login to print a cookie that includes stoken.

App login returns stoken + account ids, but check-in/redeem need ltoken_v2 and
cookie_token_v2. This script refreshes those immediately so GitHub Actions still
works if a later stoken refresh is blocked.

Run from a real terminal (not a heredoc) so you can type the email verification code:

    source .venv/bin/activate
    pip install genshin rsa
    python3 get_stoken.py
"""

from __future__ import annotations

import asyncio
import getpass

import genshin
from genshin.client.manager.cookie import fetch_cookie_with_stoken_v2

NEEDED_KEYS = (
    "stoken",
    "ltoken_v2",
    "ltuid_v2",
    "ltmid_v2",
    "cookie_token_v2",
    "account_id_v2",
    "account_mid_v2",
)


async def main() -> None:
    email = input("HoYoverse email: ").strip()
    password = getpass.getpass("HoYoverse password (hidden): ")
    print("A browser window may open for captcha.")
    print("If asked, type the email verification code in this terminal, then Enter.")
    client = genshin.Client()
    cookies = await client.login_with_app_password(email, password)
    cookie_map = cookies.to_dict()
    if cookie_map.get("ltmid_v2") and not cookie_map.get("mid"):
        cookie_map["mid"] = cookie_map["ltmid_v2"]

    try:
        extra = await fetch_cookie_with_stoken_v2(cookie_map, token_types=[2, 4])
        cookie_map.update(dict(extra))
    except Exception as exc:
        print(f"\nWarning: could not fetch ltoken_v2 / cookie_token_v2: {exc}")

    missing = [key for key in NEEDED_KEYS if not cookie_map.get(key)]
    print()
    if missing:
        print(f"Warning: cookie still missing {', '.join(missing)}")
    print("Paste this entire line into HOYOLAB_COOKIE and the GitHub Actions secret:")
    print("; ".join(f"{key}={value}" for key, value in cookie_map.items() if value))


if __name__ == "__main__":
    asyncio.run(main())

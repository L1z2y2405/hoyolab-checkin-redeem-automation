"""Interactive HoYoverse login to print a cookie that includes stoken.

Run from a real terminal (not a heredoc) so you can type the email verification code:

    source .venv/bin/activate
    pip install genshin rsa
    python3 get_stoken.py
"""

from __future__ import annotations

import asyncio
import getpass

import genshin


async def main() -> None:
    email = input("HoYoverse email: ").strip()
    password = getpass.getpass("HoYoverse password (hidden): ")
    print("A browser window may open for captcha.")
    print("If asked, type the email verification code in this terminal, then Enter.")
    client = genshin.Client()
    cookies = await client.login_with_app_password(email, password)
    print()
    print("Paste this entire line into HOYOLAB_COOKIE:")
    print(cookies.to_str())


if __name__ == "__main__":
    asyncio.run(main())

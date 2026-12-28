"""The login whitelist: only the username and password pairs listed in .env can open the chat."""

import hmac
import os

from dotenv import load_dotenv

load_dotenv(override=True)

# Each prefix needs <PREFIX>_USERNAME and <PREFIX>_PASSWORD in .env
ALLOWED_PREFIXES = ("CUSTOMER_1", "CUSTOMER_2", "CUSTOMER_3", "CUSTOMER_4", "GUEST")


def _load_users() -> dict[str, str]:
    users = {}
    for prefix in ALLOWED_PREFIXES:
        username = os.getenv(f"{prefix}_USERNAME")
        password = os.getenv(f"{prefix}_PASSWORD")
        if not username or not password:
            # stop at startup rather than run with a login that is missing or has an empty password
            raise RuntimeError(f"{prefix}_USERNAME or {prefix}_PASSWORD is not set in your .env file.")
        users[username] = password
    return users


USERS = _load_users()


def check_login(username: str, password: str) -> bool:
    """True only for a whitelisted username with its own password (both are case sensitive)."""
    expected = USERS.get(username)
    # compare_digest takes the same time however much of the password is right
    return expected is not None and hmac.compare_digest(password.encode(), expected.encode())

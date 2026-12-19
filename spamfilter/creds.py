"""Load api_id / api_hash. Values are never printed."""
import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
# api_id=... / api_hash=... from https://my.telegram.org, chmod 600, gitignored.
SECRETS_FILE = PROJECT / "secrets" / "telegram-api.txt"
# SPAMFILTER_SESSION overrides it (used only to test the logout alert with an empty session).
SESSION_STEM = os.environ.get("SPAMFILTER_SESSION") or str(PROJECT / "spamfilter")


def load_api_credentials():
    api_id = os.environ.get("TG_API_ID")
    api_hash = os.environ.get("TG_API_HASH")
    if not (api_id and api_hash) and SECRETS_FILE.exists():
        for line in SECRETS_FILE.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                k, v = k.strip().lower(), v.strip()
                if k == "api_id":
                    api_id = v
                elif k == "api_hash":
                    api_hash = v
    if not (api_id and api_hash):
        raise SystemExit(
            f"Missing Telegram API credentials. Put api_id=... and api_hash=... in {SECRETS_FILE} "
            "(or set TG_API_ID / TG_API_HASH)."
        )
    return int(api_id), api_hash


def secure_session_file():
    for p in PROJECT.glob("spamfilter.session*"):
        os.chmod(p, 0o600)

"""First login for the spam filter. Never prints secrets.

Interactive (real terminal):      ./login.sh
Two-step (no terminal / '!' prompt):
    ./login.sh +15551234567       -> Telegram sends you a code
    ./login.sh code 12345         -> finishes login
    ./login.sh password           -> only if you have 2-step verification (asks for it)
"""
import asyncio
import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from spamfilter.creds import PROJECT, SESSION_STEM, load_api_credentials, secure_session_file

STATE = PROJECT / ".login-state.json"


def save_state(d):
    STATE.write_text(json.dumps(d))
    os.chmod(STATE, 0o600)


async def main(argv):
    api_id, api_hash = load_api_credentials()
    client = TelegramClient(SESSION_STEM, api_id, api_hash)
    await client.connect()
    secure_session_file()
    try:
        if await client.is_user_authorized():
            me = await client.get_me()
            print(f"Already logged in as {me.first_name}. Nothing to do.")
            subprocess.run(["systemctl", "--user", "start", "telegram-spam-filter"])  # no-op if running
            STATE.unlink(missing_ok=True)
            return

        if not argv:
            if not sys.stdin.isatty():
                print("No terminal here. Use the two-step way:\n"
                      "  login.sh +1YOURNUMBER     (then)   login.sh code 12345")
                return
            await client.start(
                phone=lambda: input("Phone number (with +country code): "),
                code_callback=lambda: input("Login code from Telegram: "),
                password=lambda: getpass.getpass("2-step password: "),
            )
        elif argv[0] == "code":
            st = json.loads(STATE.read_text())
            try:
                await client.sign_in(st["phone"], argv[1], phone_code_hash=st["hash"])
            except SessionPasswordNeededError:
                print("Your account has a 2-step password. Run:  login.sh password")
                return
        elif argv[0] == "password":
            if len(argv) > 1:
                pw = argv[1]
            elif sys.stdin.isatty():
                pw = getpass.getpass("2-step password: ")
            else:
                pw = sys.stdin.readline().strip()
            await client.sign_in(password=pw)
        else:
            phone = argv[0]
            sent = await client.send_code_request(phone)
            save_state({"phone": phone, "hash": sent.phone_code_hash})
            print("Code sent to your Telegram app. Now run:  login.sh code 12345  (with your code)")
            return

        me = await client.get_me()
        print(f"Logged in as {me.first_name}. Session saved.")
        # Clear the logout-alert cooldown and (re)start the filter service.
        stamp = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") \
            / "telegram-spam-filter" / "alert-logout.stamp"
        stamp.unlink(missing_ok=True)
        r = subprocess.run(["systemctl", "--user", "restart", "telegram-spam-filter"])
        print("Spam filter restarted." if r.returncode == 0 else
              "Could not restart the filter; run: systemctl --user restart telegram-spam-filter")
        STATE.unlink(missing_ok=True)
    finally:
        secure_session_file()
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))

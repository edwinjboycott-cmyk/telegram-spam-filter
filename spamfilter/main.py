"""Telegram spam filter: watches new private messages from strangers and removes spam.

Run:  venv/bin/python -m spamfilter.main            (watch mode, used by the service)
      venv/bin/python -m spamfilter.main --scan-existing   (one-shot dry-run list)
"""
import argparse
import asyncio
import logging
import os
import socket
import sys
from pathlib import Path

from telethon import TelegramClient, events
from telethon import errors as tg_errors
from telethon.tl.functions.contacts import BlockRequest
from telethon.tl.functions.messages import DeleteHistoryRequest, ReportSpamRequest
from telethon.tl.types import User

from .creds import PROJECT, SESSION_STEM, load_api_credentials, secure_session_file
from .heuristics import load_config, score_message

LOG_DIR = PROJECT / "logs"
LOG_DIR.mkdir(exist_ok=True)

log = logging.getLogger("spamfilter")

# Errors that mean the session is gone (logged out in Settings > Devices, revoked, banned).
# Retrying won't help: alert once and stop until the owner logs in again.
LOGOUT_ERRORS = tuple(getattr(tg_errors, n) for n in (
    "AuthKeyUnregisteredError", "SessionRevokedError", "SessionExpiredError",
    "UserDeactivatedError", "UserDeactivatedBanError", "AuthKeyDuplicatedError",
    "AuthKeyInvalidError", "UnauthorizedError") if hasattr(tg_errors, n))
EXIT_LOGGED_OUT = 3   # the service unit treats 3 as "done, don't restart"
ALERT = PROJECT / "bin" / "alert.sh"
RELOGIN_CMD = f"{PROJECT}/login.sh"
actions = logging.getLogger("spamfilter.actions")


def setup_logging():
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    logging.basicConfig(level=logging.INFO, handlers=[console])
    fh = logging.FileHandler(LOG_DIR / "actions.log", encoding="utf-8")
    fh.setFormatter(fmt)
    actions.addHandler(fh)
    logging.getLogger("telethon").setLevel(logging.WARNING)


def display_name(u: User) -> str:
    return " ".join(x for x in (u.first_name, u.last_name) if x) or ""


async def chat_is_eligible(client, user):
    """Return (ok, why_not, message_count). Strict: anything uncertain = not eligible."""
    if not isinstance(user, User):
        return False, "not a user", 0
    if user.is_self:
        return False, "saved messages", 0
    if user.contact or user.mutual_contact:
        return False, "contact", 0
    if user.bot:
        return False, "bot", 0
    if user.verified or user.support or getattr(user, "official", False) or user.id == 777000:
        return False, "official/service account", 0
    # Has the account owner EVER sent anything in this chat? Then never touch it.
    async for _ in client.iter_messages(user, from_user="me", limit=1):
        return False, "you have written in this chat", 0
    msgs = await client.get_messages(user, limit=1)
    total = getattr(msgs, "total", len(msgs)) or 0
    return True, "", total


async def judge(client, user, text, config):
    ok, why, total = await chat_is_eligible(client, user)
    if not ok:
        return None, why
    if total > config.get("max_messages_in_chat", 3):
        return None, f"chat has {total} messages"
    v = score_message(
        display_name(user),
        text,
        has_username=bool(user.username or getattr(user, "usernames", None)),
        has_photo=user.photo is not None,
        is_first_message=total <= 1,
        config=config,
    )
    return v, ""


def describe(user, text, v):
    snippet = (text or "").replace("\n", " ")[:80]
    return f"id={user.id} name={display_name(user)!r} score={v.score} [{', '.join(v.reasons)}] text={snippet!r}"


async def remove_spam(client, user, dry_run):
    if dry_run:
        return "WOULD report+block+delete"
    peer = await client.get_input_entity(user)
    done = []
    for label, req in (
        ("reported", ReportSpamRequest(peer=peer)),
        ("blocked", BlockRequest(id=peer)),
        ("deleted", DeleteHistoryRequest(peer=peer, max_id=0, revoke=True)),
    ):
        try:
            await client(req)
            done.append(label)
        except LOGOUT_ERRORS:
            raise
        except Exception as e:  # keep going with the other steps
            done.append(f"{label}-FAILED({type(e).__name__})")
    return "+".join(done)


async def notify(client, text, config):
    """Tell the owner. notify: saved_messages (default) | none | a shell command reading stdin.
    Never lets a send failure stop the filter."""
    how = config.get("notify", "saved_messages")
    try:
        if not how or how == "none":
            return
        if how == "saved_messages":
            await client.send_message("me", text)
            return
        p = await asyncio.create_subprocess_shell(
            how, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        _, err = await asyncio.wait_for(p.communicate(text.encode()), timeout=30)
        if p.returncode:
            log.warning("notify command failed: %s", err.decode(errors="replace").strip())
    except LOGOUT_ERRORS:
        raise
    except Exception:
        log.exception("notify failed")


async def act_on(client, user, text, v, config, tag):
    """Remove (or log, in dry-run) one spam chat and text the owner."""
    result = await remove_spam(client, user, config.get("dry_run", True))
    actions.info(f"{tag} {result} {describe(user, text, v)}")
    if not config.get("dry_run", True):
        snippet = (text or "").replace("\n", " ")[:80]
        await notify(client, f"🧹 Spam removed: {display_name(user)} (score {v.score})\n"
                     f"\"{snippet}\"\n{result}", config)


async def chat_text(client, user, limit=5):
    """All incoming text in a small chat, oldest first (catches junk later edited into spam)."""
    parts = []
    async for msg in client.iter_messages(user, reverse=True, limit=limit):
        if not msg.out and msg.message:
            parts.append(msg.message)
    return " ".join(parts)


async def sweep(client, config, tag="SWEEP"):
    """Re-check recent chats from strangers. Uses the same safety checks as live messages
    (contacts, chats you wrote in, chats with more than max_messages_in_chat are never touched)."""
    found = 0
    async for dialog in client.iter_dialogs(limit=config.get("sweep_dialogs", 200)):
        if not dialog.is_user:
            continue
        user = dialog.entity
        try:
            text = await chat_text(client, user)
            v, why = await judge(client, user, text, config)
            if v is not None and v.is_spam:
                found += 1
                await act_on(client, user, text, v, config, tag)
        except LOGOUT_ERRORS:
            raise
        except Exception:
            log.exception("sweep error on %s", getattr(user, "id", "?"))
    log.info("%s done: %d spam chat(s)", tag, found)
    return found


async def sweep_loop(client, config_holder):
    """Sweep right away (catches anything sent while the filter was down), then every N minutes."""
    while True:
        config = config_holder["load"]()
        try:
            await sweep(client, config)
        except LOGOUT_ERRORS as e:
            config_holder["logged_out"] = e
            await client.disconnect()
            return
        except Exception:
            log.exception("sweep failed")
        await asyncio.sleep(60 * config.get("sweep_minutes", 30))


async def watch(client, config_holder):
    async def handle(event, tag):
        config = config_holder["load"]()
        try:
            user = await event.get_sender()
            # Judge the whole small chat, not just this message, so an edit or a 2nd line counts.
            text = await chat_text(client, user) or event.raw_text
            v, why = await judge(client, user, text, config)
            if v is None:
                return
            if v.is_spam:
                await act_on(client, user, text, v, config, tag)
            else:
                actions.info(f"ok   {describe(user, text, v)}")
        except LOGOUT_ERRORS as e:
            config_holder["logged_out"] = e
            await client.disconnect()
        except Exception:
            log.exception("handler error")

    @client.on(events.NewMessage(incoming=True, func=lambda e: e.is_private))
    async def on_new(event):
        await handle(event, "SPAM")

    # Spam bots send junk, then edit it into the real pitch.
    @client.on(events.MessageEdited(incoming=True, func=lambda e: e.is_private))
    async def on_edit(event):
        await handle(event, "SPAM-EDIT")

    log.info("Watching for new + edited private messages (dry_run=%s)", config_holder["load"]().get("dry_run", True))
    sweeper = asyncio.create_task(sweep_loop(client, config_holder))
    try:
        await client.run_until_disconnected()
    finally:
        sweeper.cancel()
    if config_holder.get("logged_out"):
        raise config_holder["logged_out"]
    # Telethon reconnects by itself; getting here means it gave up. Exit non-zero so
    # systemd restarts us (exit 0 would leave the filter off).
    raise SystemExit("Disconnected from Telegram; exiting so systemd restarts the filter.")


def alert(key, cooldown, text):
    """One Telegram text via bin/alert.sh (cooldown per key; ALERT_DRY_RUN=1 only prints)."""
    import subprocess
    try:
        r = subprocess.run([str(ALERT), key, str(cooldown), text],
                           capture_output=True, text=True, timeout=60)
        log.info("alert %s: %s", key, (r.stdout + r.stderr).strip())
    except Exception:
        log.exception("alert %s failed", key)


def logged_out(reason):
    """Session is gone: text the owner once (6 h cooldown), then exit without a restart."""
    log.error("LOGGED OUT of Telegram (%s). Not retrying. Re-login: %s", reason, RELOGIN_CMD)
    alert("logout", 6 * 3600,
          f"🔒 Telegram spam filter on {socket.gethostname()} got logged out of your Telegram account "
          f"({reason}), so spam is NOT being removed right now.\n"
          f"To fix, in a terminal on that machine run:\n{RELOGIN_CMD}\n"
          "It asks for your phone number and the login code, then restarts the filter by itself.")
    sys.exit(EXIT_LOGGED_OUT)


async def scan_existing(client, config):
    found = 0
    async for dialog in client.iter_dialogs():
        if not dialog.is_user:
            continue
        user = dialog.entity
        last = dialog.message.message if dialog.message else ""
        # Use the first incoming message as the text to judge.
        first = None
        async for m in client.iter_messages(user, reverse=True, limit=1):
            first = m
        text = (first.message if first else last) or ""
        v, why = await judge(client, user, text, {**config, "max_messages_in_chat": 10**9})
        if v is None or not v.is_spam:
            continue
        found += 1
        line = f"SCAN WOULD report+block+delete {describe(user, text, v)}"
        actions.info(line)
        print(line)
    print(f"Done. {found} chat(s) look like spam. Nothing was changed.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-existing", action="store_true", help="list existing spam chats (dry-run only)")
    ap.add_argument("--test-alert", action="store_true",
                    help="send one TEST logout alert via bin/alert.sh (touches nothing else)")
    args = ap.parse_args()
    setup_logging()
    if args.test_alert:
        alert("test", 60, f"[TEST, ignore] This is what the spam filter logout alert looks like.\n"
                          f"Re-login command: {RELOGIN_CMD}")
        return
    api_id, api_hash = load_api_credentials()
    async def run():
        client = TelegramClient(SESSION_STEM, api_id, api_hash)
        await client.connect()
        secure_session_file()
        if not await client.is_user_authorized():
            await asyncio.sleep(20)  # one second look, in case it was a hiccup
            if not await client.is_user_authorized():
                await client.disconnect()
                return "not authorized"
        try:
            if args.scan_existing:
                await scan_existing(client, load_config())
            else:
                await watch(client, {"load": load_config})
        except LOGOUT_ERRORS as e:
            return type(e).__name__
        finally:
            await client.disconnect()

    reason = asyncio.run(run())
    if reason:
        logged_out(reason)


if __name__ == "__main__":
    main()

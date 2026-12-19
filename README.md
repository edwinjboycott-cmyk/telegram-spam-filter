# 🧹 telegram-spam-filter

**"✨ Howdy, happy to see you!" — deleted before your phone even buzzes.**

A tiny self-hosted watcher for your *own* Telegram account. When a stranger opens with the usual
scam-bot line ("A quick message 😊 from me. Is this 🌈 a convenient time?", "Hi", "Are you Kevin?",
"You're 😍 not just 😍 good-looking"), it **reports them as spam, blocks them and deletes the chat for
both sides** — automatically, 24/7, with no bot and no cloud service.

```
SPAM reported+blocked+deleted id=... name='Qx7vTr Pz9Kw' score=9 [random name, phrase 'convenient time', emoji x2, no photo, first message]
ok   id=... name='Sam' score=1 [first message] text='Hey, I found your wallet at the gym, want me to drop it off?'
```

## Why you can trust it near your real chats
It is deliberately paranoid about what it will touch. It **never** acts on:
- groups or channels
- your contacts (or mutual contacts), bots, verified/official accounts, Saved Messages
- any chat where **you** have ever sent a message
- chats with more than 3 messages (`max_messages_in_chat`)

It also starts in **`dry_run: true`**: it only logs what it *would* do until you flip the switch.

## Quick start
```bash
git clone https://github.com/edwinjboycott-cmyk/telegram-spam-filter ~/telegram-spam-filter
cd ~/telegram-spam-filter
python3 -m venv venv && venv/bin/pip install -r requirements.txt

# 1. API keys from https://my.telegram.org -> "API development tools"
mkdir -m 700 secrets && cp telegram-api.example.txt secrets/telegram-api.txt   # then edit it

# 2. Log in once (phone number + code). Two-step version: ./login.sh +15551234567 ; ./login.sh code 12345
./login.sh

# 3. See which existing chats it would remove (changes nothing)
venv/bin/python -m spamfilter.main --scan-existing

# 4. Run it as a user service
mkdir -p ~/.config/systemd/user && cp telegram-spam-filter.service ~/.config/systemd/user/
systemctl --user enable --now telegram-spam-filter
tail -f logs/actions.log
```
Happy with the log? Set `dry_run: false` in `config.yaml`. Settings are re-read on every message, no restart needed.

## How it works
Every message from a stranger gets points (all weights live in `config.yaml`):

| Sign | Points |
|---|---|
| gibberish name like `Qx7vTr Pz9Kw` | 3 |
| greeting-only message ("Hello", "Hi!") | 3 |
| each generic opener phrase (≈250 of them: openers, romance-scam lines, crypto bait) | 2 (max 4) |
| "Are you Kevin?" wrong-number opener | 2 |
| name in 𝓯𝓪𝓷𝓬𝔂 script letters | 2 |
| emoji (max 2), emoji dropped mid-sentence (max 2) | 1 each |
| no @username, no profile photo, first message | 1 each |

**Score ≥ 5 = spam.** It listens for new *and edited* private messages (bots love sending junk and editing
it into the pitch later), and re-sweeps recent chats every 30 minutes and right after a restart, so anything
that arrived while it was down still gets caught.

Each removal sends you a note in your own **Saved Messages** (or any command you like, see `notify:` in
`config.yaml`).

## Built to stay up
- `bin/wait-for-network.sh` waits for Telegram at boot instead of crash-looping.
- systemd restarts it with backoff (15 s → 5 min, forever); `bin/on-stop.sh` alerts once if it crash-loops.
- If Telegram ends the session (you removed it under *Devices*), it alerts **once** and stops instead of hammering
  the API. Run `./login.sh` and it restarts itself.
- Alerts go through `bin/alert.sh` → set `SPAMFILTER_ALERT_CMD` (any command that reads text on stdin:
  your own bot script, `ntfy`, `notify-send`...).

## Tests
```bash
venv/bin/python -m pytest -q tests
```
Every real spam opener that ever slipped through became a test case (names changed).

## Ideas welcome
Got a spam opener that sneaks past it? **Open an issue** with the text (blur the sender) and it becomes a test.
PRs for new languages' phrase lists are very welcome.

MIT licensed.

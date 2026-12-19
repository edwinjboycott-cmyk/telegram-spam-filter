#!/usr/bin/env bash
# One alert to the owner, at most once per cooldown.
# Sends via $SPAMFILTER_ALERT_CMD (a command that reads the text on stdin, e.g. a script that
# posts to your own Telegram bot, ntfy, or `notify-send`). If unset, it only prints.
# Usage: alert.sh KEY COOLDOWN_SECONDS "text"
#   KEY       name of the alert (e.g. logout, crashloop); each key has its own cooldown
#   ALERT_DRY_RUN=1   print instead of sending (uses a separate cooldown stamp)
set -u
key=$1 cooldown=$2 text=$3
state=${XDG_STATE_HOME:-$HOME/.local/state}/telegram-spam-filter
mkdir -p "$state"
[ "${ALERT_DRY_RUN:-0}" = 1 ] && key="dryrun-$key"
stamp=$state/alert-$key.stamp
now=$(date +%s)
if [ -f "$stamp" ] && [ $(( now - $(cat "$stamp" 2>/dev/null || echo 0) )) -lt "$cooldown" ]; then
  echo "alert.sh: '$key' already sent within ${cooldown}s, skipping"
  exit 0
fi
echo "$now" > "$stamp"
if [ "${ALERT_DRY_RUN:-0}" = 1 ]; then
  echo "alert.sh DRY-RUN would send: $text"
  exit 0
fi
if [ -n "${SPAMFILTER_ALERT_CMD:-}" ]; then
  printf '%s\n' "$text" | sh -c "$SPAMFILTER_ALERT_CMD"
else
  echo "alert.sh (no SPAMFILTER_ALERT_CMD set): $text"
fi

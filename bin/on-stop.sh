#!/usr/bin/env bash
# ExecStopPost: count crashes. 5 crashes in 10 min = one Telegram alert (max once per 6 h).
# A logout exits with status 3, which the unit treats as success, so it is not counted here
# (main.py sends its own logout alert).
here=$(dirname "$(readlink -f "$0")")
[ "${SERVICE_RESULT:-success}" = success ] && exit 0
state=${XDG_STATE_HOME:-$HOME/.local/state}/telegram-spam-filter
mkdir -p "$state"
log=$state/crashes.log
now=$(date +%s)
echo "$now $SERVICE_RESULT ${EXIT_CODE:-} ${EXIT_STATUS:-}" >> "$log"
tail -n 50 "$log" > "$log.tmp" && mv "$log.tmp" "$log"
recent=$(awk -v t=$((now-600)) '$1>=t' "$log" | wc -l)
echo "crash recorded ($SERVICE_RESULT ${EXIT_STATUS:-}), $recent in last 10 min"
if [ "$recent" -ge 5 ]; then
  "$here/alert.sh" crashloop 21600 "⚠️ Telegram spam filter on $(hostname) keeps crashing ($recent times in 10 min, last: $SERVICE_RESULT ${EXIT_STATUS:-}). It keeps retrying (up to every 5 min). Log: journalctl --user -u telegram-spam-filter -n 50"
fi
exit 0

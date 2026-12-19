#!/usr/bin/env bash
# ExecStartPre: wait (up to 5 min) until Telegram is reachable, so a boot with
# no network yet doesn't count as a crash. network-online.target does nothing
# for user services, hence this loop. IPv4 lookup only: the AAAA lookup can stall
# ~10 s on some networks.
for i in $(seq 1 60); do
  if getent ahostsv4 api.telegram.org >/dev/null && timeout 5 bash -c '</dev/tcp/api.telegram.org/443' 2>/dev/null; then
    [ "$i" -gt 1 ] && echo "network up after $(( (i-1)*5 ))s"
    exit 0
  fi
  sleep 5
done
echo "no network to api.telegram.org after 5 min"
exit 1

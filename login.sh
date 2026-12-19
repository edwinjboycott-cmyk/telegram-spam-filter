#!/usr/bin/env bash
# First login. See README.md. Usage:
#   login.sh                 (interactive, in a real terminal)
#   login.sh +15551234567    then    login.sh code 12345    (two-step)
cd "$(dirname "$(readlink -f "$0")")" || exit 1
umask 077
exec ./venv/bin/python login.py "$@"

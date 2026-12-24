#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3.12 -m venv .venv; fi
if ! .venv/bin/python -c 'import flask,waitress,cryptography,numpy,tzdata' >/dev/null 2>&1; then
    .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python start.py

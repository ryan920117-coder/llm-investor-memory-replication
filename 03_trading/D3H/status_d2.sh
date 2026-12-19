#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec .venv_d2/bin/python -B status_d2.py

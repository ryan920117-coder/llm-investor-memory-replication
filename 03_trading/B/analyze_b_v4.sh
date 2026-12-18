#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec .venv_b_v4/bin/python -Bu reports_v4.py

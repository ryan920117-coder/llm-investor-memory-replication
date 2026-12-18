#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec nohup setsid .venv_b_v4/bin/python -Bu workflow.py >>logs/workflow.log 2>&1 </dev/null &

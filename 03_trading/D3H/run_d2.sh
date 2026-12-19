#!/bin/sh
set -eu
cd "$(dirname "$0")"
here=$(pwd -P)
for p in $(pgrep -f "[w]orkflow_d2.py" || true); do
  if [ "$(readlink /proc/$p/cwd 2>/dev/null || true)" = "$here" ]; then echo "workflow_d2 already running here: $p"; exit 0; fi
done
nohup setsid .venv_d2/bin/python -Bu workflow_d2.py >>logs/workflow.log 2>&1 </dev/null &
echo started $!

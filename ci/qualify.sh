#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
  echo "Usage: CONTROLLER_PYTHON=/path/to/python sh ci/qualify.sh NEW_OUTPUT_DIRECTORY" >&2
  exit 2
fi
cd "$(dirname "$0")/.."
exec "${CONTROLLER_PYTHON:-.venv-approvals/bin/python}" tools/qualify_release.py --output "$1"

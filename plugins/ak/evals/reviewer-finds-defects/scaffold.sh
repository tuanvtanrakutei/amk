#!/bin/sh
# Build this case's workspace in the current directory.
set -e
if python3 -c "" 2>/dev/null; then py=python3; else py=python; fi
exec "$py" "$(dirname "$0")/../fixture/make_workspace.py" --case reviewer-planted

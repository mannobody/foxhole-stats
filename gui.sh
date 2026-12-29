#!/bin/sh
# Use the Linux distribution's Tk build with desktop font rendering.
set -eu
cd "$(dirname "$0")"
export UV_PROJECT_ENVIRONMENT=.venv-gui
if [ "$#" -eq 0 ]; then
    exec uv run --locked --python /usr/bin/python3 -m foxhole_stats
fi
exec uv run --locked --python /usr/bin/python3 -m foxhole_stats.collect --gui "$@"

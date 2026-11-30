#!/bin/bash
# Finder launcher: double-click to start the API and open the UI.
# Works on a fresh clone — no path editing needed.
exec "$(cd "$(dirname "$0")" && pwd)/start.sh" "$@"

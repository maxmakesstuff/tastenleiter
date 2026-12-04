#!/bin/zsh
# Double-click to start Tastenleiter. Closing this window stops it.
cd "$(dirname "$0")"
exec uv run sheet app --share

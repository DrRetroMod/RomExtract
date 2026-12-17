#!/bin/bash
# Double-click to open ROM Extractor. Uses macOS's built-in Python, which
# ships with the decryption library and needs nothing installed.
cd "$(dirname "$0")"
if [ -x /usr/bin/python3 ] && /usr/bin/python3 -c "import cryptography" 2>/dev/null; then
  PY=/usr/bin/python3
else
  PY=$(command -v python3)
fi
exec "$PY" -m romextractor ui "$@"

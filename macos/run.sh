#!/bin/bash
# Started by RomExtract.app. Picks a Python 3 (macOS's own first, as it ships
# with the decryption library) and runs the app's bootstrap.
HERE="$(cd "$(dirname "$0")" && pwd)"
PY=""
if [ -x /usr/bin/python3 ] && /usr/bin/python3 -c "import cryptography" 2>/dev/null; then
  PY=/usr/bin/python3
else
  for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
    if [ -x "$c" ]; then PY="$c"; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "No such file: python3 (install Apple's Command Line Tools: xcode-select --install)"
  exit 127
fi
exec "$PY" "$HERE/bootstrap.py" ui "$@"

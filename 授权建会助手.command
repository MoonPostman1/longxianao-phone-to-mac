#!/bin/bash
set -eu
cd "$(dirname "$0")"
source scripts/env.sh
bash scripts/build-quick.sh
app="$PWD/data/龙虾脑建会助手.app"
if [ "${1:-}" = "--check" ]; then
PYTHONPATH=backend backend/.venv/bin/python - <<'PY'
import subprocess, time,tempfile
from app.creation import HELPER,DATA
from pathlib import Path
with tempfile.TemporaryDirectory(dir=DATA/'tmp') as tmp:
 file=Path(tmp)/'status'
 subprocess.run(['/usr/bin/open','-g','-n','--stdout',str(file),str(HELPER),'--args','status'],check=True)
 for t in range(65):
  if file.exists() and file.stat().st_size:break
  time.sleep(.05)
 print('建会助手',file.read_text().strip() if file.exists() else 'no result')
PY
exit 0
fi
/usr/bin/open -R "$app"
case "${1:-}" in
  --screen) /usr/bin/open -g -n "$app" --args screen
    /usr/bin/open "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture" ;;
  *) /usr/bin/open -g -n "$app" --args access
    /usr/bin/open "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility" ;;
esac

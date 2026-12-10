#!/bin/sh
set -e
cd "$(dirname "$0")"
.venv/bin/pyinstaller --noconfirm --onefile --name cnc-remote --hidden-import pystray._xorg --hidden-import pystray._appindicator --add-data "cnc_remote/static:cnc_remote/static" run.py
cp THIRD_PARTY_NOTICES.txt dist/

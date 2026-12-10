#!/bin/sh
set -e
cd "$(dirname "$0")"
.venv/bin/pyinstaller --noconfirm --onefile --name cnc-remote --add-data "cnc_remote/static:cnc_remote/static" run.py

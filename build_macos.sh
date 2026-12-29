#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "Building macOS GlassAgenda.app..."
python3 -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --onedir \
  --name GlassAgenda \
  --osx-bundle-identifier com.glassagenda.app \
  --add-data "MARKUP_GUIDE.md:." \
  --add-data "MARKUP_GUIDE_EN.md:." \
  --add-data "assets/fonts:assets/fonts" \
  --hidden-import PIL.Image \
  --hidden-import PIL.ImageFilter \
  --hidden-import PIL.ImageOps \
  --exclude-module PySide6.QtWebEngine \
  --exclude-module PySide6.QtWebEngineCore \
  --exclude-module PySide6.QtWebEngineWidgets \
  --exclude-module PySide6.Qt3DCore \
  --exclude-module PySide6.Qt3DRender \
  --exclude-module PySide6.QtMultimedia \
  --exclude-module PySide6.QtQml \
  --exclude-module PySide6.QtQuick \
  --exclude-module PySide6.QtSql \
  --exclude-module PySide6.QtPdf \
  --exclude-module pytest \
  run.py

PLIST="dist/GlassAgenda.app/Contents/Info.plist"
if [ -f "$PLIST" ]; then
  # LSUIElement=true keeps GlassAgenda cleanly in the macOS Menu Bar + Desktop without cluttering the Dock
  /usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Set :LSUIElement true" "$PLIST"
fi

echo "Done! App bundle created at: dist/GlassAgenda.app"

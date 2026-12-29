@echo off
cd /d "%~dp0"
set "PY_CMD=python"
if exist ".venv\Scripts\python.exe" set "PY_CMD=.venv\Scripts\python.exe"
echo Building standalone GlassAgenda.exe using %PY_CMD%...
"%PY_CMD%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --windowed ^
    --onedir ^
    --name GlassAgenda ^
    --icon assets\glass_agenda.ico ^
    --add-data "MARKUP_GUIDE.md;." ^
    --add-data "MARKUP_GUIDE_EN.md;." ^
    --add-data "assets\fonts;assets\fonts" ^
    --hidden-import PIL.Image ^
    --hidden-import PIL.ImageFilter ^
    --hidden-import PIL.ImageOps ^
    --exclude-module PySide6.QtWebEngine ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.Qt3DCore ^
    --exclude-module PySide6.Qt3DRender ^
    --exclude-module PySide6.QtMultimedia ^
    --exclude-module PySide6.QtQml ^
    --exclude-module PySide6.QtQuick ^
    --exclude-module PySide6.QtSql ^
    --exclude-module PySide6.QtPdf ^
    --exclude-module pytest ^
    GlassAgenda.pyw
echo Done! Executable is in dist\GlassAgenda\GlassAgenda.exe

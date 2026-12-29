@echo off
cd /d "%~dp0"
if exist "dist\GlassAgenda\GlassAgenda.exe" (
    start "" "dist\GlassAgenda\GlassAgenda.exe"
) else if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "GlassAgenda.pyw"
) else (
    start "" pythonw "GlassAgenda.pyw"
)

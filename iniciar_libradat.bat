@echo off
setlocal
cd /d "%~dp0"
python libradat_app.py
if errorlevel 1 (
  echo.
  echo No se pudo iniciar LIBRADAT. Revisa Python y las dependencias.
  pause
)
endlocal

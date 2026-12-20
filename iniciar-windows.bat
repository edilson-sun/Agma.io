@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Instala Python 3.11 o posterior y vuelve a ejecutar este archivo.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 goto error
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
echo.
echo Abre http://127.0.0.1:8080 en Chrome. No cierres esta ventana.
.venv\Scripts\python.exe server.py
pause
exit /b
:error
echo No se pudo preparar el servidor.
pause
exit /b 1

@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PYTHON_EXE=.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    set "PYTHON_EXE=python"
)

set "PYTHONW_EXE=.venv\Scripts\pythonw.exe"
if not exist "%PYTHONW_EXE%" (
    set "PYTHONW_EXE=%PYTHON_EXE%"
)

set "SILENT_SCRIPT=scripts\run_backend_silent.py"
set "FLUTTER_EXE=flutter_app\build\windows\x64\runner\Release\riven.exe"
set "FLUTTER_EXE_FALLBACK=flutter_app\build\windows\x64\runner\Release\gece_lena.exe"
set "HEALTH_URL=http://127.0.0.1:8787/healthz"

if /I "%~1"=="--console" (
    echo [Riven] FastAPI sunucusu konsol modunda baslatiliyor...
    "%PYTHON_EXE%" -m uvicorn backend.main:app --host 0.0.0.0 --port 8787
    goto :eof
)

echo [Riven] Arka plan sunucusu penceresiz baslatiliyor (0.0.0.0:8787)...
start "" "%PYTHONW_EXE%" "%SILENT_SCRIPT%"

if /I "%~1"=="--backend-only" (
    echo [Riven] Yalnizca arka plan sunucusu baslatildi.
    goto :eof
)

echo [Riven] Sunucu saglik kontrolu bekleniyor (en fazla 8 sn)...
set /a TRIES=0
:wait_loop
set /a TRIES+=1
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri '%HEALTH_URL%' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if %ERRORLEVEL%==0 goto backend_ready
if %TRIES% GEQ 8 goto backend_ready
timeout /t 1 /nobreak >nul
goto wait_loop

:backend_ready
tasklist /FI "IMAGENAME eq riven.exe" /NH 2>nul | find /I "riven.exe" >nul
if %ERRORLEVEL%==0 (
    echo [Riven] Masaustu uygulamasi zaten calisiyor.
    goto :eof
)
tasklist /FI "IMAGENAME eq gece_lena.exe" /NH 2>nul | find /I "gece_lena.exe" >nul
if %ERRORLEVEL%==0 (
    echo [Riven] Masaustu uygulamasi zaten calisiyor.
    goto :eof
)

if exist "%FLUTTER_EXE%" (
    echo [Riven] Native Flutter masaustu uygulamasi baslatiliyor...
    start "" /D "%~dp0flutter_app\build\windows\x64\runner\Release" "%~dp0%FLUTTER_EXE%"
) else if exist "%FLUTTER_EXE_FALLBACK%" (
    echo [Riven] Native Flutter masaustu uygulamasi fallback baslatiliyor...
    start "" /D "%~dp0flutter_app\build\windows\x64\runner\Release" "%~dp0%FLUTTER_EXE_FALLBACK%"
) else (
    echo [Riven] UYARI: Native Flutter uygulamasi bulunamadi: %FLUTTER_EXE%
    echo [Riven] Derlemek icin: cd flutter_app ^&^& flutter build windows --release
)

endlocal

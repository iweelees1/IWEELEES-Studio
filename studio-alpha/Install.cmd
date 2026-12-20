@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title IWEELEES STUDIO Setup
set "IW_FILE=%~dp0IWEELEES_Studio.py"
if not exist "%IW_FILE%" goto :missing
if not exist "%~dp0studio_logic.py" goto :missing
if not exist "%~dp0nova_panel.py" goto :missing
if not exist "%~dp0bandlink_core.py" goto :missing
if not exist "%~dp0bandlink_panel.py" goto :missing
if not exist "%~dp0studio_ui.py" goto :missing
for %%F in (command_deck.py mix_panel.py rack_core.py offline_voice.py fl_inventory.py studio_link.py vst_export.py live_panel.py ..\engine\build.py ..\vst\build_vst.py) do if not exist "%~dp0%%F" goto :missing
echo IWEELEES STUDIO   /   0.6.0   /   Windows x64
echo Для сборки из исходников нужны Git, CMake и MSVC x64 с Windows SDK.
echo.
set "IW_TRIED="
:locate
for %%V in (312 313 311 310) do (
    if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (
        "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" -I -c "import sys,struct,venv,ensurepip; sys.exit(not ((3,10) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P') == 8))" >nul 2>&1
        if not errorlevel 1 (
            "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" -I -X utf8 "%IW_FILE%"
            if errorlevel 1 goto :error
            exit /b 0
        )
    )
)
where.exe py.exe >nul 2>&1
if errorlevel 1 goto :checkpython
for %%V in (3.12 3.13 3.11 3.10) do (
    py.exe -%%V -I -c "import sys,struct,venv,ensurepip; sys.exit(struct.calcsize('P') != 8)" >nul 2>&1
    if not errorlevel 1 (
        py.exe -%%V -I -X utf8 "%IW_FILE%"
        if errorlevel 1 goto :error
        exit /b 0
    )
)
:checkpython
where.exe python.exe >nul 2>&1
if errorlevel 1 goto :offer
python.exe -I -c "import sys,struct,venv,ensurepip; sys.exit(not ((3,10) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P') == 8))" >nul 2>&1
if errorlevel 1 goto :offer
python.exe -I -X utf8 "%IW_FILE%"
if errorlevel 1 goto :error
exit /b 0
:offer
if defined IW_TRIED goto :manual
set "IW_TRIED=1"
where.exe winget.exe >nul 2>&1
if errorlevel 1 goto :manual
echo Для сборки нужен Python x64 с venv. Установка через WinGet изменит программы текущего пользователя.
choice.exe /C YN /N /M "Установить Python 3.12 x64 из каталога WinGet? [Y/N] "
if errorlevel 2 goto :manual
if not errorlevel 1 goto :manual
winget.exe install --id Python.Python.3.12 --exact --source winget --scope user --architecture x64
if errorlevel 1 goto :manual
goto :locate
:manual
echo Нужен Python 3.10–3.13 x64 с venv. Проверить установку можно на https://www.python.org/downloads/windows/
echo Если установка только что закончилась, повторно открой Install.cmd.
pause
exit /b 1
:missing
echo Распакуй ZIP целиком. Install.cmd и все файлы .py должны лежать рядом.
pause
exit /b 1
:error
echo Сборка остановлена. Подробности выше.
pause
exit /b 1

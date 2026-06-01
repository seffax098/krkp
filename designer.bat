@echo off
:: Запускает Qt Designer с файлом main_window.ui
:: Использование: designer.bat
::   или с аргументом: designer.bat app\ui\forms\main_window.ui

set DESIGNER=.venv\Lib\site-packages\qt6_applications\Qt\bin\designer.exe
set UI_FILE=app\ui\forms\main_window.ui

if not exist "%DESIGNER%" (
    echo Qt Designer не найден. Установите: pip install qt6-tools
    pause
    exit /b 1
)

if "%~1"=="" (
    start "" "%DESIGNER%" "%UI_FILE%"
) else (
    start "" "%DESIGNER%" "%~1"
)

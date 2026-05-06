@echo off
chcp 65001 >nul

echo ========================================
echo Запуск Alogics.py в окружении alogicsenv
echo ========================================
echo.

:: Проверка существования окружения
if not exist "alogicsenv\Scripts\activate.bat" (
    echo [ОШИБКА] Виртуальное окружение alogicsenv не найдено!
    echo Сначала запустите venv0.1.bat или venv0.3.bat.
    echo.
    pause
    exit /b 1
)

:: Проверка существования Alogics.py
if not exist "Alogics.py" (
    echo [ОШИБКА] Файл Alogics.py не найден в текущей папке!
    echo Убедитесь, что Alogics.py находится в одной папке с venv.bat
    echo.
    pause
    exit /b 1
)

echo [INFO] Активация виртуального окружения...
call alogicsenv\Scripts\activate.bat

echo [INFO] Запуск Alogics.py...
echo.
echo ========================================
echo.

python Alogics.py

set EXIT_CODE=%ERRORLEVEL%

echo.
echo ========================================
if %EXIT_CODE% equ 0 (
    echo [ГОТОВО] Alogics.py завершил работу успешно
) else (
    echo [ОШИБКА] Alogics.py завершился с ошибкой (код: %EXIT_CODE%)
)
echo ========================================
echo.

pause
exit /b %EXIT_CODE%
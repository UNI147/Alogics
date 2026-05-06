@echo off
chcp 65001 >nul

:: Проверка существования окружения
if not exist "alogicsenv\Scripts\activate.bat" (
    echo [ОШИБКА] Виртуальное окружение alogicsenv не найдено!
    echo Сначала запустите venv0.1.bat или venv0.3.bat
    pause
    exit /b 1
)

echo ========================================
echo Запуск окружения alogicsenv
echo ========================================

:: Активация окружения
call alogicsenv\Scripts\activate

echo [OK] Виртуальное окружение активировано
echo [OK] Python: 
python --version
echo.

pause
exit /b %EXIT_CODE%
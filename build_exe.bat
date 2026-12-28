@echo off
chcp 65001 >nul
echo ============================================
echo   Сборка CaptchaBot в один EXE
echo ============================================
echo.

if not exist "tesseract-portable\tesseract.exe" (
    echo [ОШИБКА] Не найден tesseract-portable\tesseract.exe
    echo Скачайте Tesseract, установите и скопируйте всё содержимое
    echo в папку tesseract-portable рядом с этим файлом.
    pause
    exit /b 1
)

if not exist "tesseract-portable\tessdata\rus.traineddata" (
    echo [ПРЕДУПРЕЖДЕНИЕ] Нет rus.traineddata в tesseract-portable\tessdata\
    echo Без него не будет работать распознавание русских слов.
    pause
)

echo [1/2] Установка зависимостей...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ОШИБКА] pip install завершился с ошибкой.
    pause
    exit /b 1
)

echo [2/2] Сборка через PyInstaller...
pyinstaller --clean --noconfirm captcha_bot.spec
if errorlevel 1 (
    echo [ОШИБКА] PyInstaller завершился с ошибкой.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   ГОТОВО: dist\CaptchaBot.exe
echo ============================================
pause
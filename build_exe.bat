@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo ====================================================
echo  [MDP - Mp3 Downloader Plus] 최적화 실행 파일 빌드
echo ====================================================
echo.
echo PyInstaller 빌드를 시작합니다...
python -m PyInstaller --noconfirm app.spec
if errorlevel 1 (
    echo.
    echo [오류] 빌드에 실패했습니다.
    pause
    exit /b 1
)

echo.
echo [완료] dist/MDP.exe 빌드가 완료되었습니다!
pause

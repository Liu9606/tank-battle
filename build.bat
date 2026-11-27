@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================
echo   坦克大战 - 打包脚本
echo ============================================
echo.

echo [1/3] 生成图标...
python make_icon.py
if errorlevel 1 echo   (图标生成失败，继续用默认图标)

echo [2/3] 清理旧构建...
if exist build rmdir /s /q build
if exist dist  rmdir /s /q dist

echo [3/3] PyInstaller 打包...
python -m PyInstaller --noconfirm --clean tank.spec
if errorlevel 1 goto :fail

echo.
echo ============================================
echo   完成:  dist\坦克大战.exe
echo ============================================
dir /b dist
goto :end

:fail
echo.
echo [失败] 打包出错，请检查上面的输出。
exit /b 1

:end
endlocal
pause

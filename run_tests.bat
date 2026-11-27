@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
echo [1/3] validate_levels
python validate_levels.py
if errorlevel 1 goto fail
echo.
echo [2/3] pytest
python -m pytest
if errorlevel 1 goto fail
echo.
echo [3/3] mutation test
python mutate_test.py
if errorlevel 1 goto fail
echo.
echo ALL PASSED
exit /b 0

:fail
echo.
echo [FAIL] fix the step above before packaging
exit /b 1

@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul || set "PY=py"
echo === Step 1: build document inventory ===
%PY% src\doc_inventory.py
if errorlevel 1 exit /b 1
echo.
echo === Step 2: run validation tests ===
%PY% src\run_validation.py
if errorlevel 1 exit /b 1
echo.
echo All steps finished. Open the "output" folder for the deliverables.
endlocal

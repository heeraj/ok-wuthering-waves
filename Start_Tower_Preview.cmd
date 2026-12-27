@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "CHECK_ONLY=0"
set "EXIT_CODE=1"

if /I "%~1"=="--check" set "CHECK_ONLY=1"
if not "%~1"=="" if /I not "%~1"=="--check" goto usage
if not "%~2"=="" goto usage

echo.
echo Tower of Adversity - isolated development preview
echo This launcher uses only the extracted source folder and its .venv.
echo It does not install into OK-Manager or start a game task automatically.
echo.
if not exist "requirements.txt" goto incomplete
if not exist "main_debug.py" goto incomplete
if not exist "run_test.py" goto incomplete
if not exist "src\task\TowerOfAdversityTask.py" goto incomplete
if not exist "src\task\toa_results.py" goto incomplete
if not exist "tests\TestToAResults.py" goto incomplete
if not exist "tests\TestTowerOfAdversityTask.py" goto incomplete

if exist ".venv\Scripts\python.exe" goto validate_venv
echo [1/4] Creating the Python 3.12 virtual environment...
py -3.12 -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if not errorlevel 1 goto create_with_py
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>&1
if errorlevel 1 goto need_python
python -m venv ".venv"
if errorlevel 1 goto failed
goto validate_venv

:create_with_py
py -3.12 -m venv ".venv"
if errorlevel 1 goto failed

:validate_venv
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))"
if errorlevel 1 goto wrong_venv
echo [1/4] Python 3.12 environment ready.
".venv\Scripts\python.exe" --version

echo.
echo [2/4] Installing/checking the repository's pinned requirements...
echo The first run may take several minutes and needs internet access.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

echo.
echo [3/4] Running the Tower result and retry policy tests...
".venv\Scripts\python.exe" -u -m unittest discover -s tests -p "TestToAResults.py"
if errorlevel 1 goto failed
echo Running registered Tower task tests with the actual installed framework...
".venv\Scripts\python.exe" -u run_test.py tests/TestTowerOfAdversityTask.py
if errorlevel 1 goto failed

if "%CHECK_ONLY%"=="1" (
    echo [4/4] Offline preview checks passed. No GUI or game task launched.
    set "EXIT_CODE=0"
    goto finish
)

echo.
echo [4/4] Opening OK-Wuwa in debug mode.
echo Before the first Tower run, disable unrelated Auto Combat.
echo Select a floor and team manually, enter its arena, and approach the F prompt.
echo Set Maximum Retries to 0 for the first test. Confirm scores manually.
echo The preview is not yet validated in live gameplay.
echo.
".venv\Scripts\python.exe" -u main_debug.py
if errorlevel 1 goto failed
set "EXIT_CODE=0"
goto finish

:need_python
echo Python 3.12 was not found.
echo Install Python 3.12 for Windows from https://www.python.org/downloads/windows/
echo Then open this launcher again.
goto finish

:wrong_venv
echo The existing .venv does not use Python 3.12.
echo Keep your existing files and extract the preview into a new folder.
goto finish

:incomplete
echo The preview source is incomplete. Extract the entire branch ZIP first.
echo Do not copy only this launcher into the installed OK-Manager directory.
goto finish

:usage
echo Usage: Start_Tower_Preview.cmd [--check]
goto finish

:failed
echo.
echo Preview setup or tests failed. The game task was not launched by this script.
echo Share the error output with the developer; do not skip failed checks.

:finish
popd
if "%CHECK_ONLY%"=="0" pause
exit /b %EXIT_CODE%

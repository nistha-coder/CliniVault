@echo off
setlocal
pushd "%~dp0" || exit /b 1
python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto python
py -3 -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>&1
if not errorlevel 1 goto launcher
set "runtime="
if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\selected-framework" set /p "runtime="<"%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\selected-framework"
if not defined runtime goto missing
if not exist "%runtime%\dependencies\python\python.exe" goto missing
"%runtime%\dependencies\python\python.exe" -m clinivault %*
goto done
:python
python -m clinivault %*
goto done
:launcher
py -3 -m clinivault %*
goto done
:missing
echo Install Python 3.10 or newer and reopen the terminal. 1>&2
popd
exit /b 1
:done
set "result=%errorlevel%"
popd
exit /b %result%

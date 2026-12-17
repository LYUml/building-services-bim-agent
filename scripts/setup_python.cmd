@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Private, relocatable CPython from the upstream python-build-standalone release.
if not defined USERPROFILE exit /b 1
set "BSA_ARCH=%PROCESSOR_ARCHITECTURE%"
if defined PROCESSOR_ARCHITEW6432 set "BSA_ARCH=%PROCESSOR_ARCHITEW6432%"
if /i not "%BSA_ARCH%"=="AMD64" (
  echo A local CPython 3.12 is required on this Windows architecture.
  exit /b 1
)
rem This runs before Python is available. Match bsa.work_area.root() and keep
rem a clean installation's interpreter inside its isolated work directory.
if not defined BSA_WORK_ROOT set "BSA_WORK_ROOT=%USERPROFILE%\Desktop\BSA-Work"
set "BSA_CACHE=%BSA_WORK_ROOT%\Runtime\Python"
set "BSA_DIST=cpython-3.12.16-20261201-x64"
set "BSA_HASH=952f83b16f7e8023bac5e1c48dba9e4c1b9a14d63341eb5433c05869093acb97"
set "BSA_URL=https://github.com/astral-sh/python-build-standalone/releases/download/20261201/cpython-3.12.16+20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
set "BSA_PRIVATE_PY=%BSA_CACHE%\%BSA_DIST%\python\python.exe"
rem Only inspect local paths. Never bootstrap through a junction or symlink.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command ^
  "$ErrorActionPreference='Stop'; $r=$env:BSA_WORK_ROOT;" ^
  "if ($r -notmatch '^[a-z]:[\\/].+' -or $r -match '(^|[\\/])\.\.([\\/]|$)') {exit 1};" ^
  "$root=[IO.DirectoryInfo]::new($r);" ^
  "if (!$root.Parent -or $root.FullName.TrimEnd('\') -eq $env:USERPROFILE.TrimEnd('\')) {exit 1};" ^
  "for ($p=[IO.DirectoryInfo]::new($env:BSA_PRIVATE_PY); $p; $p=$p.Parent) {" ^
  "  if ((Test-Path -LiteralPath $p.FullName) -and ((Get-Item -Force -LiteralPath $p.FullName).Attributes -band [IO.FileAttributes]::ReparsePoint)) {exit 1}" ^
  "}"
if errorlevel 1 (
  echo Set BSA_WORK_ROOT to a dedicated local directory without links.
  exit /b 1
)
if exist "%BSA_PRIVATE_PY%" goto check
if not exist "%BSA_CACHE%\" mkdir "%BSA_CACHE%"
if not exist "%BSA_CACHE%\" exit /b 1
set "BSA_STAGE=%BSA_CACHE%\install-%RANDOM%-%RANDOM%"
mkdir "%BSA_STAGE%" || exit /b 1
echo Downloading the pinned BSA Python runtime...
"%SystemRoot%\System32\curl.exe" --fail --location --silent --show-error --retry 2 --output "%BSA_STAGE%\runtime.tar.gz" "%BSA_URL%"
if errorlevel 1 exit /b 1
"%SystemRoot%\System32\certutil.exe" -hashfile "%BSA_STAGE%\runtime.tar.gz" SHA256 | "%SystemRoot%\System32\findstr.exe" /i /x "%BSA_HASH%" >nul
if errorlevel 1 (
  echo Python download did not match the recorded SHA-256.
  exit /b 1
)
"%SystemRoot%\System32\tar.exe" -xf "%BSA_STAGE%\runtime.tar.gz" -C "%BSA_STAGE%"
if errorlevel 1 exit /b 1
"%BSA_STAGE%\python\python.exe" -I -B -c "import sys,venv,ensurepip; assert sys.version_info[:3] == (3,12,16)"
if errorlevel 1 exit /b 1
del /q "%BSA_STAGE%\runtime.tar.gz"
ren "%BSA_STAGE%" "%BSA_DIST%" 2>nul
:check
if not exist "%BSA_PRIVATE_PY%" exit /b 1
"%BSA_PRIVATE_PY%" -I -B -c "import sys,venv,ensurepip; assert sys.version_info[:3] == (3,12,16)"
if errorlevel 1 exit /b 1
endlocal & set "BSA_SETUP_PYTHON=%BSA_PRIVATE_PY%" & exit /b 0

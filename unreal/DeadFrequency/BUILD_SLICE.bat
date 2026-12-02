@echo off
setlocal EnableExtensions
title DEAD FREQUENCY - build the Unreal vertical slice
rem One click: compile the C++ -> import the art and build the L_slice level in the editor -> package Win64.
rem Needs Unreal Engine 5.8 (Epic Games Launcher) and Visual Studio 2022 with "Game development with C++".
rem Logs go to Saved\BuildLogs. If a step fails, send the log it names.

cd /d "%~dp0"
set "ROOT=%CD%"
set "PROJ=%ROOT%\DeadFrequency.uproject"
set "LOGS=%ROOT%\Saved\BuildLogs"
if not exist "%LOGS%" mkdir "%LOGS%"

if defined UE_ROOT goto haveue
for /f "tokens=2,*" %%A in ('reg query "HKLM\SOFTWARE\EpicGames\Unreal Engine\5.8" /v InstalledDirectory 2^>nul ^| find "InstalledDirectory"') do set "UE_ROOT=%%B"
if not defined UE_ROOT if exist "C:\Program Files\Epic Games\UE_5.8\Engine" set "UE_ROOT=C:\Program Files\Epic Games\UE_5.8"
if not defined UE_ROOT (
  echo Unreal Engine 5.8 was not found. Install it from the Epic Games Launcher,
  echo or set UE_ROOT to its folder, for example:  set UE_ROOT=D:\Epic\UE_5.8
  pause
  exit /b 1
)
:haveue
echo Unreal Engine: %UE_ROOT%
set "UBT=%UE_ROOT%\Engine\Build\BatchFiles\Build.bat"
set "EDITOR=%UE_ROOT%\Engine\Binaries\Win64\UnrealEditor.exe"
set "UAT=%UE_ROOT%\Engine\Build\BatchFiles\RunUAT.bat"

echo.
echo [1/3] Compiling the game code (editor build)...
call "%UBT%" DeadFrequencyEditor Win64 Development -Project="%PROJ%" -WaitMutex -NoHotReload > "%LOGS%\1_compile.log" 2>&1
if errorlevel 1 (
  echo Compile FAILED. Send this file: %LOGS%\1_compile.log
  start "" notepad "%LOGS%\1_compile.log"
  pause
  exit /b 1
)

echo.
echo [2/3] Importing the art and building the level. The editor opens and closes by itself.
echo       The first time it compiles shaders: this can take 30-60 minutes. Leave it running.
set "DF_QUIT=1"
start "" /wait "%EDITOR%" "%PROJ%" -ExecutePythonScript="%ROOT%\Tools\build_slice.py" -unattended -nosplash -abslog="%LOGS%\2_content.log"
if not exist "%ROOT%\Content\DeadFrequency\Maps\L_slice.umap" (
  echo The level was not built. Send these files:
  echo   %ROOT%\Saved\DF_BuildSlice.log
  echo   %LOGS%\2_content.log
  pause
  exit /b 1
)
findstr /c:"PROBLEM" "%ROOT%\Saved\DF_BuildSlice.log" >nul && echo Note: the builder reported problems; see %ROOT%\Saved\DF_BuildSlice.log

echo.
echo [3/3] Packaging the game for Windows...
call "%UAT%" BuildCookRun -project="%PROJ%" -noP4 -platform=Win64 -clientconfig=Development -build -cook -stage -pak -archive -archivedirectory="%ROOT%\Packaged" -map=/Game/DeadFrequency/Maps/L_slice -unattended -utf8output > "%LOGS%\3_package.log" 2>&1
if errorlevel 1 (
  echo Packaging FAILED. Send this file: %LOGS%\3_package.log
  pause
  exit /b 1
)

echo.
echo DONE. The game: %ROOT%\Packaged\Windows\DeadFrequency.exe
start "" "%ROOT%\Packaged\Windows"
pause

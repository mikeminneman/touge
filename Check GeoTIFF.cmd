@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" goto help
set "source=%~f1"
cd /d "%~dp0" || goto failed
set "tool=uv.exe"
if exist ".work\tools\uv.exe" set "tool=.work\tools\uv.exe"
"%tool%" --version >nul 2>&1
if errorlevel 1 goto setup
echo Inspecting the local elevation grid and making a separate Float32 copy.
"%tool%" run --frozen --python 3.12 touge geotiff --dem "%source%" --float32 "build\%~n1-float32.tif"
if errorlevel 1 goto failed
echo.
echo Try "build\%~n1-float32.tif" in your terrain importer.
echo Check that the source really contains bare ground heights in metres.
pause
exit /b 0

:help
echo Drag one local ground elevation TIFF onto this file.
echo The new copy goes in build. Your source stays unchanged.
echo Open docs\GEOTIFF.md for the road preview and setup guide.
pause
exit /b 0

:setup
echo Install uv from https://docs.astral.sh/uv/ and reopen this folder.
:failed
echo No copy created. See the message above and docs\GEOTIFF.md.
pause
exit /b 1

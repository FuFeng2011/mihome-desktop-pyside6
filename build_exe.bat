@echo off
chcp 65001 >nul
rem 构建单文件 EXE：build_exe.bat
rem 产物直接放在项目根目录（米家桌面版.exe），不埋进 dist\，双击就能找到。
cd /d "%~dp0"
set "PY=python"

echo [1/3] 生成图标...
"%PY%" tools\make_icon.py
if errorlevel 1 goto :fail

echo [2/3] PyInstaller 打包（单文件 / 无控制台）...
rem --distpath "." 让 exe 落在根目录；--workpath 仍用 build\，中间产物不污染根目录。
"%PY%" -m PyInstaller --noconfirm --clean --windowed --onefile ^
    --distpath "." ^
    --name "米家桌面版" ^
    --icon "assets\app.ico" ^
    --version-file "assets\version_info.txt" ^
    --add-data "assets;assets" ^
    --paths "." ^
    --hidden-import "app.agent_api" ^
    "main.py"
if errorlevel 1 goto :fail

echo [3/3] 校验包里没有混进用户数据...
"%PY%" tools\check_bundle_data.py
if errorlevel 1 goto :fail

echo.
echo 构建完成：米家桌面版.exe（项目根目录）
goto :eof

:fail
echo 构建失败，请检查上方日志。
if not defined NOPAUSE pause
exit /b 1

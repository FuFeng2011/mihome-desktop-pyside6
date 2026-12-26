@echo off
chcp 65001 >nul
rem 米家桌面版启动脚本（需要 PATH 里有 pythonw）
cd /d "%~dp0"
pythonw main.py

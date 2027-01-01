@echo off
title payl0ad net
cd /d "%~dp0"
python server.py --host 127.0.0.1 --port 6767
pause

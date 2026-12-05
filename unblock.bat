@echo off
cd /d %~dp0
powershell -NoProfile -Command "Get-ChildItem -Path '%~dp0' -Recurse -File | Unblock-File -ErrorAction SilentlyContinue"
echo OK - files unblocked
pause

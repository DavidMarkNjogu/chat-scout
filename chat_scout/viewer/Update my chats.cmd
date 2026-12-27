@echo off
title Update my chats
echo Saving new Claude Code and Antigravity chats. The first time takes about 4 minutes.
cd /d "%USERPROFILE%\Desktop\2026\chat-scout"
python -m chat_scout.archive
if errorlevel 1 (echo. & echo Something was not saved. The lines above say what.) else (echo. & echo Finished. Reload the My chats window.)
pause

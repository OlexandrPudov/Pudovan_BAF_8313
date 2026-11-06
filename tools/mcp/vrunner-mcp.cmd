@echo off
rem MCP-сервер vanessa-runner (autumn-mcp) для OpenCode.
rem Причина обёртки: vrunner-mcp.bat вызывает `oscript` из PATH, а в процессе
rem агента PATH не содержит C:\Tools\oscript-2.2.0\bin. Обёртка добавляет его
rem только для этого процесса и передаёт все аргументы дальше.
set "PATH=C:\Tools\oscript-2.2.0\bin;%PATH%"
call "C:\Tools\oscript-2.2.0\bin\vrunner-mcp.bat" %*

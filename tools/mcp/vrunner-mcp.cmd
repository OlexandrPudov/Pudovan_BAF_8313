@echo off
rem MCP server: vanessa-runner (autumn-mcp) for OpenCode / Claude Code.
rem vrunner-mcp.bat calls `oscript` from PATH; add the project's OneScript for this process only.
rem Keep this file ASCII-only: cmd.exe misparses UTF-8 text.
set "PATH=%~dp0..\oscript-2.2.1\bin;%PATH%"
call "%~dp0..\oscript-2.2.1\bin\vrunner-mcp.bat" %*

@echo off
rem MCP server: BSL Language Server for Claude Code (.mcp.json) and OpenCode.
rem Workspace = database dump: src\acc by default, or first argument (acc or ut).
rem Keep this file ASCII-only: cmd.exe misparses UTF-8 text.
set "BSLWS=acc"
if not "%~1"=="" set "BSLWS=%~1"
cd /d "%~dp0..\..\src\%BSLWS%"
"%~dp0..\bsl-language-server\1.0.7\bsl-language-server.exe" mcp -c "%~dp0..\..\.bsl-language-server.json"

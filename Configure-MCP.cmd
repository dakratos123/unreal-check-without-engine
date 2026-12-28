@echo off
setlocal
set "project=%~f1"
if not defined project (
  echo Drop a trusted UE project folder or .uproject file onto Configure-MCP.cmd.
  pause
  exit /b 2
)
pushd "%~dp0" || exit /b 2
if not exist ".mcp-env\Scripts\python.exe" (
  echo Creating a Python 3.12 environment for the local MCP server.
  python -m venv .mcp-env || py -3.12 -m venv .mcp-env || goto failed
)
".mcp-env\Scripts\python.exe" -m pip install -r requirements-mcp.txt || goto failed
echo Copy the following server entry to a compatible local MCP client.
".mcp-env\Scripts\python.exe" assistant_tools.py mcp-config "%project%" || goto failed
popd
pause
exit /b 0
:failed
echo Setup incomplete. Check Python 3.12 and pip above.
popd
pause
exit /b 1

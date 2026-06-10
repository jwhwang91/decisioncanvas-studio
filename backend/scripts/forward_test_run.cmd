@echo off
REM Daily paper forward-test seed run.
REM Registered with Windows Task Scheduler as "DecisionCanvas-ForwardTestRun".
REM Opens fresh paper candidates through the full live stack (inbox proposals if present in
REM data\logs\forward_test\inbox\, else synthetic watchlist candidates). Logs the day's decisions.
cd /d "C:\Users\test\PycharmProjects\decisioncanvas-studio"
set "LIVE_MARKET_DATA=1"
set "DEMO_MODE=0"
set "PY=C:\Users\test\anaconda3\envs\PythonPrjs311_64\python.exe"
set "LOG=data\logs\forward_test\run.log"
echo. >> "%LOG%"
echo ==================== %DATE% %TIME% ==================== >> "%LOG%"
"%PY%" -m backend.scripts.paper_forward_test run >> "%LOG%" 2>&1

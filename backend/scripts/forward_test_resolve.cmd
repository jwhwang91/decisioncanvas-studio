@echo off
REM Daily paper forward-test resolve + report.
REM Registered with Windows Task Scheduler as "DecisionCanvas-ForwardTestResolve".
REM Resolves any open paper positions against post-entry live price, then appends a report.
cd /d "C:\Users\test\PycharmProjects\decisioncanvas-studio"
set "LIVE_MARKET_DATA=1"
set "DEMO_MODE=0"
set "PY=C:\Users\test\anaconda3\envs\PythonPrjs311_64\python.exe"
set "LOG=data\logs\forward_test\resolve.log"
echo. >> "%LOG%"
echo ==================== %DATE% %TIME% ==================== >> "%LOG%"
"%PY%" -m backend.scripts.paper_forward_test resolve >> "%LOG%" 2>&1
"%PY%" -m backend.scripts.paper_forward_test report  >> "%LOG%" 2>&1

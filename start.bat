@echo off
echo Starting VaaniMarg (HWA26-L43L)...
start "VaaniMarg Backend" cmd /k "cd backend && python r2_transit.py && python r3_offline.py && uvicorn main:app --reload"
start "VaaniMarg Frontend" cmd /k "cd frontend && python -m http.server 5500"
timeout /t 3 >nul
start http://localhost:5500
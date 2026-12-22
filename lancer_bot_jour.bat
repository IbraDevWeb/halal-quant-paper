@echo off
chcp 65001 >nul
echo ============================================================
echo   HALAL QUANT AI v0.9 - Simulation quotidienne (Vrais cours)
echo   Mode 100%% argent fictif (0 EUR reel engage)
echo ============================================================
echo.
py -3 -m halal_quant.live_paper_cli run-today
if errorlevel 1 (
    python -m halal_quant.live_paper_cli run-today
)
if exist dashboard.html (
    echo.
    echo Ouverture du tableau de bord dashboard.html...
    start "" dashboard.html
)
echo.
pause

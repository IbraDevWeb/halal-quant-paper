@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m halal_quant.dashboard_server
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python 3 n'est pas installe. Voir GUIDE_DEMARRAGE.md.
    ) else (
        python -m halal_quant.dashboard_server
    )
)
pause

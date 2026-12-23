@echo off
setlocal
cd /d "%~dp0"
echo HALAL QUANT AI - Correctif TLS BCE pour Windows
echo Installation facultative de Truststore depuis PyPI (gratuite, empreinte SHA-256 verifiee).
echo Aucun compte, aucune cle API, aucune collecte BCE ni modification des certificats Windows.
choice /C ON /N /M "Autoriser ce telechargement et cette installation [O/N] ? "
if not "%errorlevel%"=="1" goto :fin
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m pip --isolated --disable-pip-version-check install --user --only-binary=:all: --no-deps --require-hashes --index-url https://pypi.org/simple -r requirements-bce-windows.txt
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python 3 introuvable. Installation annulee.
        goto :fin
    )
    python -m pip --isolated --disable-pip-version-check install --user --only-binary=:all: --no-deps --require-hashes --index-url https://pypi.org/simple -r requirements-bce-windows.txt
)
if errorlevel 1 (
    echo Installation non confirmee. Ne pas desactiver la verification TLS.
) else (
    echo Installation terminee. Au prochain cycle autorise, choisir XML et validation native Windows.
    echo Aucune requete BCE lancee par cet installateur.
)
:fin
pause
endlocal

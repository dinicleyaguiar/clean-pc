@echo off
title Gerar Executavel - Otimizador GD Tecnologia
cd /d "%~dp0"

echo.
echo ===============================================
echo   GERANDO OTIMIZADOR GD TECNOLOGIA
echo ===============================================
echo.

python -m pip install --upgrade pyinstaller
if errorlevel 1 goto erro

python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "Otimizador_GD_Tecnologia" ^
  --icon "icone_gd.ico" ^
  --add-data "logo_gd.png;." ^
  --add-data "icone_gd.ico;." ^
  otimizador_gd.py

if errorlevel 1 goto erro

echo.
echo Executavel gerado com sucesso:
echo %~dp0dist\Otimizador_GD_Tecnologia.exe
echo.
pause
exit /b 0

:erro
echo.
echo Nao foi possivel gerar o executavel.
echo Confira se o Python esta instalado e disponivel no PATH.
echo.
pause
exit /b 1

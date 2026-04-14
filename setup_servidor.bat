@echo off
TITLE Configuração do Sistema de Analise Institucional
echo ======================================================
echo   INSTALADOR DE SERVIDOR - SISTEMA DE ACOES
echo ======================================================
echo.

echo [1/4] A verificar instalacao de Python...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERRO] Python nao encontrado! Por favor instala o Python 3.10 ou superior.
    pause
    exit /b
)

echo [2/4] A criar ambiente virtual (venv)...
python -m venv venv
if %errorlevel% neq 0 (
    echo [ERRO] Falha ao criar venv.
    pause
    exit /b
)

echo [3/4] A instalar dependencias (requirements.txt)...
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERRO] Falha ao instalar dependencias.
    pause
    exit /b
)

echo [4/4] Verificacao de ficheiros criticos...
if not exist .env (
    echo [AVISO] Ficheiro .env nao encontrado! 
    echo Lembra-te de copiar o .env com as chaves API para esta pasta.
)

echo.
echo ======================================================
echo   CONFIGURACAO CONCLUIDA COM SUCESSO!
echo ======================================================
echo Para iniciar o bot, corre o ficheiro: INICIAR_BOT.bat
echo.
pause

:: Criar o atalho de inicio
echo @echo off > INICIAR_BOT.bat
echo call venv\Scripts\activate >> INICIAR_BOT.bat
echo python scheduler.py >> INICIAR_BOT.bat
echo pause >> INICIAR_BOT.bat

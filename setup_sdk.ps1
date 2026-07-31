# setup_sdk.ps1 — Configura o ambiente local para o PTCG AI Battle Challenge
# Uso: .\setup_sdk.ps1

$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

Write-Host "=== PTCG Agent — Setup do Ambiente ===" -ForegroundColor Cyan
Write-Host ""

# 1. Cria virtualenv
Write-Host "[1/4] Criando ambiente virtual Python..." -ForegroundColor Yellow
python -m venv venv
Write-Host "      OK" -ForegroundColor Green

# 2. Instala dependências
Write-Host "[2/4] Instalando dependências..." -ForegroundColor Yellow
& ".\venv\Scripts\pip.exe" install -r requirements.txt
Write-Host "      OK" -ForegroundColor Green

# 3. Instala kaggle CLI para download do SDK
Write-Host "[3/4] Instalando kaggle CLI..." -ForegroundColor Yellow
& ".\venv\Scripts\pip.exe" install kaggle
Write-Host "      OK" -ForegroundColor Green

Write-Host ""
Write-Host "[4/4] Instruções para baixar o SDK oficial:" -ForegroundColor Yellow
Write-Host ""
Write-Host "  a) Acesse https://www.kaggle.com/account" -ForegroundColor White
Write-Host "     -> 'Create New Token' -> salve kaggle.json em ~/.kaggle/kaggle.json" -ForegroundColor White
Write-Host ""
Write-Host "  b) Depois execute:" -ForegroundColor White
Write-Host "     .\venv\Scripts\kaggle.exe competitions download -c pokemon-tcg-ai-battle" -ForegroundColor Cyan
Write-Host "     Extraia o arquivo e copie a pasta 'cg' para dentro de C:\Users\italo\ptcg-agent\" -ForegroundColor White
Write-Host ""
Write-Host "=== Setup concluído! ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "Para testar o agente localmente (sem a engine oficial):" -ForegroundColor White
Write-Host "  .\venv\Scripts\python.exe eval.py" -ForegroundColor Cyan
Write-Host ""
Write-Host "Para testar com mais partidas:" -ForegroundColor White
Write-Host "  .\venv\Scripts\python.exe eval.py --games 100" -ForegroundColor Cyan

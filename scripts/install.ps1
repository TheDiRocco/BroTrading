# Installation de BroTrading sous Windows (x64).
#
# Lancement, depuis le dossier du projet :
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#
# Ce que fait ce script :
#   1. installe uv (gestionnaire Python d'Astral) s'il est absent, par son installeur officiel ;
#   2. installe Python 3.13 par uv (sans toucher au Python du système) ;
#   3. installe les dépendances exactes du fichier uv.lock : uv sync --locked ;
#   4. vérifie que la commande brotrading répond.
# Il n'écrit rien en dehors du dossier du projet, du cache de uv et de %USERPROFILE%\.local\bin (uv).
# Aucune clé n'est demandée ici : le wallet et les clés d'API se rangent ensuite avec brotrading.

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }

if (-not [Environment]::Is64BitOperatingSystem) {
    throw "BroTrading demande un Windows 64 bits (x64)."
}

Step "uv"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "uv absent : installation par l'installeur officiel (https://astral.sh/uv)."
    powershell -ExecutionPolicy Bypass -NoProfile -Command "irm https://astral.sh/uv/install.ps1 | iex"
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv reste introuvable : ouvrez une nouvelle console PowerShell puis relancez ce script."
    }
}
uv --version

Step "Python 3.13"
uv python install 3.13

Step "Dépendances (uv sync --locked)"
uv sync --locked --python 3.13

Step "Vérification"
uv run brotrading --version
if ($LASTEXITCODE -ne 0) { throw "brotrading ne répond pas : voir les messages ci-dessus." }

Write-Host ""
Write-Host "BroTrading est installé." -ForegroundColor Green
Write-Host "Suite : uv run brotrading init, puis uv run brotrading config check, puis uv run brotrading run"

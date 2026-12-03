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
# Il s'arrête au premier échec, avec l'étape en cause. Il est rejouable sans risque.
# Ce qu'il écrit hors du dossier du projet : uv et son cache, Python 3.13 (géré par uv, sous
# %APPDATA%\uv), et le Path de l'utilisateur (ajouté par l'installeur de uv).
# Aucune clé n'est demandée ici : le wallet et les clés d'API se rangent ensuite avec brotrading.

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }

# $ErrorActionPreference ne réagit pas au code de sortie d'un programme : on le contrôle à chaque appel.
function Invoke-Checked($label, [scriptblock]$command, $hint = "") {
    & $command
    if ($LASTEXITCODE -ne 0) {
        $message = "$label a échoué (code $LASTEXITCODE) : voir les messages ci-dessus."
        if ($hint) { $message = "$message $hint" }
        throw $message
    }
}

$arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
if ($arch -ne "AMD64") {
    throw "BroTrading demande un Windows 64 bits sur processeur x64 (AMD64) ; trouvé : $arch."
}

Step "uv"
$uvInstalled = $false
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "uv absent : installation par l'installeur officiel (https://astral.sh/uv)."
    Invoke-Checked "L'installation de uv" {
        powershell -ExecutionPolicy Bypass -NoProfile -Command "irm https://astral.sh/uv/install.ps1 | iex"
    }
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv reste introuvable : ouvrez une nouvelle console PowerShell puis relancez ce script."
    }
    $uvInstalled = $true
}
Invoke-Checked "uv --version" { uv --version }

Step "Python 3.13"
Invoke-Checked "L'installation de Python 3.13" { uv python install 3.13 }

Step "Dépendances (uv sync --locked)"
Invoke-Checked "uv sync --locked" { uv sync --locked --python 3.13 } `
    "Si uv signale un réglage inconnu, mettez-le à jour (uv self update) puis relancez ce script."

Step "Vérification"
Invoke-Checked "brotrading --version" { uv run --locked brotrading --version }

Write-Host ""
Write-Host "BroTrading est installé." -ForegroundColor Green
if ($uvInstalled) {
    Write-Host "uv vient d'être installé : fermez cette console PowerShell, rouvrez-la dans le dossier du projet," -ForegroundColor Yellow
    Write-Host "puis continuez (une console déjà ouverte ne trouve pas encore la commande uv)." -ForegroundColor Yellow
}
Write-Host "Suite, dans le dossier du projet : uv run brotrading init, puis uv run brotrading config check,"
Write-Host "puis uv run brotrading run"

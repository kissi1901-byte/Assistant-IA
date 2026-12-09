# Construit le dossier d'installation à copier sur une clé USB :
#   build\MonAssistant-Installation\
#       Installer Mon Assistant.exe
#       Mon Assistant\            (le programme)
#       hors-ligne\               (seulement avec -AvecIA : l'IA de ce PC, pour installer sans Internet)
#
# Utilisation (depuis le dossier du projet) :
#   powershell -ExecutionPolicy Bypass -File installateur\construire.ps1
#   powershell -ExecutionPolicy Bypass -File installateur\construire.ps1 -AvecIA
param([switch]$AvecIA)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$py = Join-Path $root ".venv\Scripts\python.exe"
$out = Join-Path $root "build\MonAssistant-Installation"

Get-Process "Mon Assistant" -ErrorAction SilentlyContinue | Stop-Process -Force  # libère le dossier
Write-Host "1/4 Construction de Mon Assistant.exe..."
& $py -m PyInstaller installateur\MonAssistant.spec --noconfirm --distpath build\dist --workpath build\work --log-level WARN
if ($LASTEXITCODE -ne 0 -or -not (Test-Path "build\dist\Mon Assistant\Mon Assistant.exe")) { throw "Échec : Mon Assistant.exe" }
Write-Host "2/4 Construction de l'installateur..."
& $py -m PyInstaller installateur\Installer.spec --noconfirm --distpath build\dist --workpath build\work-installer --log-level WARN
if ($LASTEXITCODE -ne 0 -or -not (Test-Path "build\dist\Installer Mon Assistant.exe")) { throw "Échec : installateur" }

Write-Host "3/4 Assemblage..."
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory $out | Out-Null
Copy-Item "build\dist\Mon Assistant" $out -Recurse
Copy-Item "build\dist\Installer Mon Assistant.exe" $out
$app = Join-Path $out "Mon Assistant"
Copy-Item fiches $app -Recurse
Copy-Item LISEZMOI.md $app
# configuration de départ : réglages du helpdesk gardés, client et voix vides, tout en automatique
# (écrit par Python : PowerShell 5.1 ajouterait une marque BOM que Python refuse de lire)
& $py -c "import json,sys; c=json.load(open('config.json',encoding='utf-8')); c['client']={'numero':'','nom':''}; c['langue']='auto'; c['niveau']='auto'; c.setdefault('voix',{}).update({k:'' for k in list(c['voix']) if k.startswith('voix_')}); json.dump(c,open(sys.argv[1],'w',encoding='utf-8'),ensure_ascii=False,indent=2)" (Join-Path $app "config.json")

if ($AvecIA) {
    Write-Host "4/4 Copie de l'IA de ce PC dans hors-ligne\ (installation sans Internet)..."
    $models = Join-Path $env:USERPROFILE ".ollama\models"
    Copy-Item $models (Join-Path $out "hors-ligne\ollama-models") -Recurse
    $hf = Join-Path $env:USERPROFILE ".cache\huggingface"
    if (Test-Path $hf) { Copy-Item $hf (Join-Path $out "hors-ligne\huggingface") -Recurse }
} else {
    Write-Host "4/4 Sans IA hors-ligne : Ollama et l'IA seront téléchargés pendant l'installation."
}
$size = (Get-ChildItem $out -Recurse -File | Measure-Object Length -Sum).Sum / 1GB
Write-Host ("Terminé : {0}  ({1:N2} Go)" -f $out, $size)

# fichier à publier sur GitHub (mise à jour automatique des PC installés) : sans le dossier hors-ligne
$version = (& $py -c "from app.version import VERSION; print(VERSION)").Trim()
$zip = "build\MonAssistant-Installation.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path (Join-Path $out "Mon Assistant"), (Join-Path $out "Installer Mon Assistant.exe") -DestinationPath $zip -CompressionLevel Optimal
Write-Host ("Version {0} : publiez {1} dans une Release GitHub nommée v{0}" -f $version, (Resolve-Path $zip))

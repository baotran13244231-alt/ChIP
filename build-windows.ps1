$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if ($LASTEXITCODE -ne 0) { throw "Python 3.10 or newer is required." }

$BuildVenv = Join-Path $PSScriptRoot ".build-venv"
$Python = Join-Path $BuildVenv "Scripts\python.exe"
$BuildDir = Join-Path $PSScriptRoot "build\windows"
$DistDir = Join-Path $PSScriptRoot "dist\windows"
New-Item -ItemType Directory -Force -Path $BuildDir, $DistDir | Out-Null

py -3 -m venv $BuildVenv
if ($LASTEXITCODE -ne 0) { throw "Could not create the build environment. Install Python 3.10+ first." }
& $Python -m pip install --upgrade pip pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Could not install PyInstaller." }
& $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name DeviceMaintenance --workpath $BuildDir --distpath $DistDir --specpath $BuildDir device_maintenance_app.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
Write-Host "Built $DistDir\DeviceMaintenance.exe"

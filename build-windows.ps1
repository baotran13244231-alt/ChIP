$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$PythonCommand = Get-Command py -ErrorAction SilentlyContinue
if ($PythonCommand) {
    $PythonLauncher = $PythonCommand.Source
    $PythonPrefixArgs = @('-3')
} else {
    $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PythonCommand) {
        throw "Python 3.10 or newer is required. Install Python from python.org and enable Add python.exe to PATH."
    }
    $PythonLauncher = $PythonCommand.Source
    $PythonPrefixArgs = @()
}

& $PythonLauncher @PythonPrefixArgs -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if ($LASTEXITCODE -ne 0) { throw "Python 3.10 or newer is required." }

$BuildVenv = Join-Path $PSScriptRoot ".build-venv"
$Python = Join-Path $BuildVenv "Scripts\python.exe"
$BuildDir = Join-Path $PSScriptRoot "build\windows"
$DistDir = Join-Path $PSScriptRoot "dist\windows"
New-Item -ItemType Directory -Force -Path $BuildDir, $DistDir | Out-Null

& $PythonLauncher @PythonPrefixArgs -m venv $BuildVenv
if ($LASTEXITCODE -ne 0) { throw "Could not create the build environment. Install Python 3.10+ first." }
& $Python -m pip install --upgrade pip pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Could not install PyInstaller." }
& $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name DeviceMaintenance --workpath $BuildDir --distpath $DistDir --specpath $BuildDir device_maintenance_app.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
Write-Host "Built $DistDir\DeviceMaintenance.exe"

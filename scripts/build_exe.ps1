# Build standalone Medcoz.exe for Windows using PyInstaller
$ErrorActionPreference = "Stop"

Write-Host "Generating Shooting Plus Windows icon (assets\medcoz.ico)..."
python scripts/generate_icon.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Building Medcoz.exe..."
python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --onefile `
  --name "Medcoz" `
  --icon "assets\medcoz.ico" `
  --add-data "assets;assets" `
  --collect-submodules "argon2" `
  --hidden-import "_cffi_backend" `
  medcoz/main.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Done! Standalone executable created at: dist\Medcoz.exe"

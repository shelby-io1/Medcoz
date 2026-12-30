# Build standalone Medcoz.exe for Windows using PyInstaller
$ErrorActionPreference = "Stop"

Write-Host "Building Medcoz.exe..."
python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --onefile `
  --name "Medcoz" `
  --add-data "assets;assets" `
  medcoz/main.py

Write-Host "Done! Standalone executable created at: dist\Medcoz.exe"

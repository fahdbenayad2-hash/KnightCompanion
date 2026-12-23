# Builds dist\KnightCompanion\KnightCompanion.exe, which runs without Python installed.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& .venv\Scripts\python.exe run_knight.pyw --stop-listening      # the old program cannot be replaced while it waits for the key
& .venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --name KnightCompanion `
    --icon knight\assets\knight.ico --add-data 'knight\assets;knight\assets' `
    --exclude-module PIL --exclude-module tkinter --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml run_knight.pyw
if ($LASTEXITCODE) { throw 'PyInstaller failed' }

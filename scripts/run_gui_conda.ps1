$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = Join-Path $root "src"
& (Join-Path $root ".conda\pyside\python.exe") -m thermoapplet.gui


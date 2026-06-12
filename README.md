# ThermoApplet

Proof-of-concept for a thermodynamic calculation core behind a future visual learning app for power-plant cycles.

## Run the current PoC

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe examples\pump_heater_poc.py
```

The example simulates liquid water flowing through an ideal pump and a constant-pressure heater.

## Run the desktop GUI with Conda

```powershell
C:\Users\PC\anaconda3\Scripts\conda.exe create -y -p .\.conda\pyside -c conda-forge python=3.13 pyside6=6.11.1 coolprop numpy
.\scripts\run_gui_conda.ps1
```

The desktop GUI uses PySide6 from conda-forge. This avoids the native Qt DLL issue seen with the pip wheel in the current Anaconda-based Python environment.

The current GUI is a first Baukasten prototype: drag pump or heater components from the palette, connect fixed ports, edit component and stream values in the right-side panel, calculate via button, and save/load projects as JSON.

Smoke test:

```powershell
$env:PYTHONPATH='src'
.\.conda\pyside\python.exe -m thermoapplet.gui --smoke-test
```

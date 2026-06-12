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

from __future__ import annotations

from thermoapplet import PumpHeaterInputs, Stream, simulate_pump_heater


def print_stream(label: str, stream: Stream) -> None:
    state = stream.state
    print(f"{label:<24} {stream.id}")
    print(f"  Fluid:              {state.fluid}")
    print(f"  Mass flow:          {stream.mass_flow_kg_per_s:10.3f} kg/s")
    print(f"  Pressure:           {state.pressure_bar:10.3f} bar")
    print(f"  Temperature:        {state.temperature_c:10.3f} degC")
    print(f"  Enthalpy:           {state.enthalpy_kj_per_kg:10.3f} kJ/kg")
    print(f"  Entropy:            {state.entropy_kj_per_kg_k:10.5f} kJ/(kg K)")
    print(f"  Phase:              {state.phase}")
    print()


def main() -> None:
    result = simulate_pump_heater(PumpHeaterInputs())

    print("ThermoApplet PoC: open pump-heater system")
    print("=" * 48)
    for label, stream in result.streams:
        print_stream(label, stream)

    print("Component balances")
    print("=" * 48)
    print(f"  Ideal pump work:    {result.pump_work_kj_per_kg:10.3f} kJ/kg")
    print(f"  Heater heat input:  {result.heat_added_kj_per_kg:10.3f} kJ/kg")


if __name__ == "__main__":
    main()

from __future__ import annotations

from thermoapplet import Heater, IdealPump, Stream, ThermodynamicState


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
    feedwater = Stream(
        id="feedwater_in",
        mass_flow_kg_per_s=1.0,
        state=ThermodynamicState.from_pressure_temperature(
            fluid="Water",
            pressure_pa=100_000.0,
            temperature_k=293.15,
        ),
        source_component_id=None,
        target_component_id="pump_1",
    )

    pump = IdealPump(
        id="pump_1",
        label="Ideal feedwater pump",
        outlet_pressure_pa=1_000_000.0,
    )
    pumped_water = pump.solve(feedwater)

    heater = Heater(
        id="heater_1",
        label="Constant-pressure heater",
        outlet_temperature_k=473.15,
    )
    heated_water = heater.solve(pumped_water)

    print("ThermoApplet PoC: open pump-heater system")
    print("=" * 48)
    print_stream("Before pump", feedwater)
    print_stream("After pump", pumped_water)
    print_stream("After heater", heated_water)

    pump_work_kj_per_kg = (
        pumped_water.state.enthalpy_j_per_kg - feedwater.state.enthalpy_j_per_kg
    ) / 1_000.0
    heat_added_kj_per_kg = (
        heated_water.state.enthalpy_j_per_kg - pumped_water.state.enthalpy_j_per_kg
    ) / 1_000.0

    print("Component balances")
    print("=" * 48)
    print(f"  Ideal pump work:    {pump_work_kj_per_kg:10.3f} kJ/kg")
    print(f"  Heater heat input:  {heat_added_kj_per_kg:10.3f} kJ/kg")


if __name__ == "__main__":
    main()


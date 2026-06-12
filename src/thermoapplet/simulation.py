from __future__ import annotations

from dataclasses import dataclass

from .components import Heater, IdealPump
from .streams import Stream
from .state import ThermodynamicState


@dataclass(frozen=True)
class PumpHeaterInputs:
    fluid: str = "Water"
    mass_flow_kg_per_s: float = 1.0
    inlet_pressure_bar: float = 1.0
    inlet_temperature_c: float = 20.0
    pump_outlet_pressure_bar: float = 10.0
    heater_outlet_temperature_c: float = 200.0


@dataclass(frozen=True)
class PumpHeaterResult:
    feedwater: Stream
    pumped_water: Stream
    heated_water: Stream
    pump_work_kj_per_kg: float
    heat_added_kj_per_kg: float

    @property
    def streams(self) -> tuple[tuple[str, Stream], ...]:
        return (
            ("Before pump", self.feedwater),
            ("After pump", self.pumped_water),
            ("After heater", self.heated_water),
        )


def simulate_pump_heater(inputs: PumpHeaterInputs) -> PumpHeaterResult:
    feedwater = Stream(
        id="feedwater_in",
        mass_flow_kg_per_s=inputs.mass_flow_kg_per_s,
        state=ThermodynamicState.from_pressure_temperature(
            fluid=inputs.fluid,
            pressure_pa=inputs.inlet_pressure_bar * 100_000.0,
            temperature_k=inputs.inlet_temperature_c + 273.15,
        ),
        source_component_id=None,
        target_component_id="pump_1",
    )

    pump = IdealPump(
        id="pump_1",
        label="Ideal feedwater pump",
        outlet_pressure_pa=inputs.pump_outlet_pressure_bar * 100_000.0,
    )
    pumped_water = pump.solve(feedwater)

    heater = Heater(
        id="heater_1",
        label="Constant-pressure heater",
        outlet_temperature_k=inputs.heater_outlet_temperature_c + 273.15,
    )
    heated_water = heater.solve(pumped_water)

    pump_work_kj_per_kg = (
        pumped_water.state.enthalpy_j_per_kg - feedwater.state.enthalpy_j_per_kg
    ) / 1_000.0
    heat_added_kj_per_kg = (
        heated_water.state.enthalpy_j_per_kg - pumped_water.state.enthalpy_j_per_kg
    ) / 1_000.0

    return PumpHeaterResult(
        feedwater=feedwater,
        pumped_water=pumped_water,
        heated_water=heated_water,
        pump_work_kj_per_kg=pump_work_kj_per_kg,
        heat_added_kj_per_kg=heat_added_kj_per_kg,
    )


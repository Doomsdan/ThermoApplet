
from dataclasses import dataclass
from typing import Self

from CoolProp.CoolProp import PhaseSI, PropsSI


@dataclass(frozen=True)
class ThermodynamicState:
    """Thermodynamic state of a pure fluid stream in SI base units."""

    fluid: str
    pressure_pa: float
    temperature_k: float
    enthalpy_j_per_kg: float
    entropy_j_per_kg_k: float
    phase: str

    @classmethod
    def from_pressure_temperature(
        cls,
        *,
        fluid: str,
        pressure_pa: float,
        temperature_k: float,
    ) -> Self:
        return cls(
            fluid=fluid,
            pressure_pa=pressure_pa,
            temperature_k=temperature_k,
            enthalpy_j_per_kg=PropsSI("H", "P", pressure_pa, "T", temperature_k, fluid),
            entropy_j_per_kg_k=PropsSI("S", "P", pressure_pa, "T", temperature_k, fluid),
            phase=PhaseSI("P", pressure_pa, "T", temperature_k, fluid),
        )

    @classmethod
    def from_pressure_entropy(
        cls,
        *,
        fluid: str,
        pressure_pa: float,
        entropy_j_per_kg_k: float,
    ) -> Self:
        temperature_k = PropsSI("T", "P", pressure_pa, "S", entropy_j_per_kg_k, fluid)
        enthalpy_j_per_kg = PropsSI("H", "P", pressure_pa, "S", entropy_j_per_kg_k, fluid)

        return cls(
            fluid=fluid,
            pressure_pa=pressure_pa,
            temperature_k=temperature_k,
            enthalpy_j_per_kg=enthalpy_j_per_kg,
            entropy_j_per_kg_k=entropy_j_per_kg_k,
            phase=PhaseSI("P", pressure_pa, "S", entropy_j_per_kg_k, fluid),
        )

    @property
    def pressure_bar(self) -> float:
        return self.pressure_pa / 100_000.0

    @property
    def temperature_c(self) -> float:
        return self.temperature_k - 273.15

    @property
    def enthalpy_kj_per_kg(self) -> float:
        return self.enthalpy_j_per_kg / 1_000.0

    @property
    def entropy_kj_per_kg_k(self) -> float:
        return self.entropy_j_per_kg_k / 1_000.0

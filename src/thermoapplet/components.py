
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .state import ThermodynamicState
from .streams import Stream


@dataclass(frozen=True)
class Component(ABC):
    """Base class for graph nodes that transform inlet streams into outlet streams."""

    id: str
    label: str
    inlet_count: int = 1
    outlet_count: int = 1

    @abstractmethod
    def solve(self, inlet: Stream) -> Stream:
        """Calculate the outlet stream from an inlet stream."""


@dataclass(frozen=True)
class IdealPump(Component):
    """Ideal pump with isentropic compression to a target pressure."""

    outlet_pressure_pa: float = 1_000_000.0

    def solve(self, inlet: Stream) -> Stream:
        outlet_state = ThermodynamicState.from_pressure_entropy(
            fluid=inlet.state.fluid,
            pressure_pa=self.outlet_pressure_pa,
            entropy_j_per_kg_k=inlet.state.entropy_j_per_kg_k,
        )

        return inlet.with_state(
            id=f"{inlet.id}_after_{self.id}",
            state=outlet_state,
            source_component_id=self.id,
            target_component_id=None,
        )


@dataclass(frozen=True)
class Heater(Component):
    """Constant-pressure heater that raises the outlet temperature."""

    outlet_temperature_k: float = 473.15

    def solve(self, inlet: Stream) -> Stream:
        outlet_state = ThermodynamicState.from_pressure_temperature(
            fluid=inlet.state.fluid,
            pressure_pa=inlet.state.pressure_pa,
            temperature_k=self.outlet_temperature_k,
        )

        return inlet.with_state(
            id=f"{inlet.id}_after_{self.id}",
            state=outlet_state,
            source_component_id=self.id,
            target_component_id=None,
        )

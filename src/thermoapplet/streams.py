
from dataclasses import dataclass
from typing import Self

from .state import ThermodynamicState


@dataclass(frozen=True)
class Stream:
    """Directed material connection between two thermodynamic components."""

    id: str
    mass_flow_kg_per_s: float
    state: ThermodynamicState
    source_component_id: str | None = None
    target_component_id: str | None = None

    def with_state(
        self,
        *,
        id: str,
        state: ThermodynamicState,
        source_component_id: str | None,
        target_component_id: str | None,
    ) -> Self:
        return Stream(
            id=id,
            mass_flow_kg_per_s=self.mass_flow_kg_per_s,
            state=state,
            source_component_id=source_component_id,
            target_component_id=target_component_id,
        )

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from .components import Heater, IdealPump
from .state import ThermodynamicState
from .streams import Stream


COMPONENT_DEFINITIONS: dict[str, dict[str, Any]] = {
    "inlet": {
        "label": "Eintritt",
        "inputs": [],
        "outputs": ["out"],
        "params": {},
        "palette": False,
    },
    "outlet": {
        "label": "Austritt",
        "inputs": ["in"],
        "outputs": [],
        "params": {},
        "palette": False,
    },
    "pump": {
        "label": "Pumpe",
        "inputs": ["in"],
        "outputs": ["out"],
        "params": {"outlet_pressure_bar": 10.0},
        "palette": True,
    },
    "heater": {
        "label": "Erhitzer",
        "inputs": ["in"],
        "outputs": ["out"],
        "params": {"outlet_temperature_c": 200.0},
        "palette": True,
    },
}


@dataclass
class ComponentNode:
    id: str
    type: str
    label: str
    x: float
    y: float
    params: dict[str, float] = field(default_factory=dict)

    @property
    def inputs(self) -> list[str]:
        return list(COMPONENT_DEFINITIONS[self.type]["inputs"])

    @property
    def outputs(self) -> list[str]:
        return list(COMPONENT_DEFINITIONS[self.type]["outputs"])


@dataclass
class StreamLink:
    id: str
    number: int
    source_component_id: str
    source_port: str
    target_component_id: str
    target_port: str
    mass_flow_kg_per_s: float = 1.0
    known_pressure_bar: float | None = None
    known_temperature_c: float | None = None

    @property
    def label(self) -> str:
        return f"S{self.number}"


@dataclass
class GraphCalculationResult:
    stream_states: dict[str, ThermodynamicState] = field(default_factory=dict)
    component_values: dict[str, dict[str, float]] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)


@dataclass
class ThermoGraph:
    components: dict[str, ComponentNode] = field(default_factory=dict)
    streams: dict[str, StreamLink] = field(default_factory=dict)

    @classmethod
    def default(cls) -> "ThermoGraph":
        graph = cls()
        graph.add_component("inlet", 80.0, 220.0, component_id="inlet_1")
        graph.add_component("outlet", 760.0, 220.0, component_id="outlet_1")
        return graph

    @classmethod
    def demo(cls) -> "ThermoGraph":
        graph = cls.default()
        pump = graph.add_component("pump", 300.0, 220.0, component_id="pump_1")
        heater = graph.add_component("heater", 540.0, 220.0, component_id="heater_1")

        inlet = graph.add_stream("inlet_1", "out", pump.id, "in")
        inlet.known_pressure_bar = 1.0
        inlet.known_temperature_c = 20.0
        inlet.mass_flow_kg_per_s = 1.0

        graph.add_stream(pump.id, "out", heater.id, "in")
        graph.add_stream(heater.id, "out", "outlet_1", "in")
        return graph

    def add_component(
        self,
        component_type: str,
        x: float,
        y: float,
        *,
        component_id: str | None = None,
    ) -> ComponentNode:
        if component_type not in COMPONENT_DEFINITIONS:
            raise ValueError(f"Unknown component type: {component_type}")

        definition = COMPONENT_DEFINITIONS[component_type]
        component = ComponentNode(
            id=component_id or self._new_id(component_type),
            type=component_type,
            label=definition["label"],
            x=x,
            y=y,
            params=dict(definition["params"]),
        )
        self.components[component.id] = component
        return component

    def remove_component(self, component_id: str) -> None:
        if component_id not in self.components:
            return

        connected_streams = [
            stream_id
            for stream_id, stream in self.streams.items()
            if stream.source_component_id == component_id
            or stream.target_component_id == component_id
        ]
        for stream_id in connected_streams:
            self.streams.pop(stream_id, None)

        self.components.pop(component_id, None)
        self.renumber_streams()

    def add_stream(
        self,
        source_component_id: str,
        source_port: str,
        target_component_id: str,
        target_port: str,
    ) -> StreamLink:
        can_connect, reason = self.can_connect(
            source_component_id,
            source_port,
            target_component_id,
            target_port,
        )
        if not can_connect:
            raise ValueError(reason)

        stream = StreamLink(
            id=self._new_id("stream"),
            number=len(self.streams) + 1,
            source_component_id=source_component_id,
            source_port=source_port,
            target_component_id=target_component_id,
            target_port=target_port,
        )
        self.streams[stream.id] = stream
        self.renumber_streams()
        return stream

    def remove_stream(self, stream_id: str) -> None:
        self.streams.pop(stream_id, None)
        self.renumber_streams()

    def renumber_streams(self) -> None:
        ordered_streams = sorted(self.streams.values(), key=lambda stream: stream.number)
        for index, stream in enumerate(ordered_streams, start=1):
            stream.number = index

    def can_connect(
        self,
        source_component_id: str,
        source_port: str,
        target_component_id: str,
        target_port: str,
    ) -> tuple[bool, str]:
        if source_component_id == target_component_id:
            return False, "Eine Komponente kann nicht mit sich selbst verbunden werden."

        source = self.components.get(source_component_id)
        target = self.components.get(target_component_id)
        if source is None or target is None:
            return False, "Start- oder Zielkomponente existiert nicht."

        if source_port not in source.outputs:
            return False, "Verbindungen müssen an einem Ausgang starten."
        if target_port not in target.inputs:
            return False, "Verbindungen müssen an einem Eingang enden."

        for stream in self.streams.values():
            if (
                stream.source_component_id == source_component_id
                and stream.source_port == source_port
            ):
                return False, "Dieser Ausgang ist bereits verbunden."
            if (
                stream.target_component_id == target_component_id
                and stream.target_port == target_port
            ):
                return False, "Dieser Eingang ist bereits verbunden."

        return True, ""

    def input_stream_for(self, component_id: str, port: str = "in") -> StreamLink | None:
        for stream in self.streams.values():
            if stream.target_component_id == component_id and stream.target_port == port:
                return stream
        return None

    def output_stream_for(
        self,
        component_id: str,
        port: str = "out",
    ) -> StreamLink | None:
        for stream in self.streams.values():
            if stream.source_component_id == component_id and stream.source_port == port:
                return stream
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "components": [
                {
                    "id": component.id,
                    "type": component.type,
                    "label": component.label,
                    "x": component.x,
                    "y": component.y,
                    "params": component.params,
                }
                for component in self.components.values()
            ],
            "streams": [
                {
                    "id": stream.id,
                    "number": stream.number,
                    "source_component_id": stream.source_component_id,
                    "source_port": stream.source_port,
                    "target_component_id": stream.target_component_id,
                    "target_port": stream.target_port,
                    "mass_flow_kg_per_s": stream.mass_flow_kg_per_s,
                    "known_pressure_bar": stream.known_pressure_bar,
                    "known_temperature_c": stream.known_temperature_c,
                }
                for stream in self.streams.values()
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ThermoGraph":
        graph = cls()
        for component_data in data.get("components", []):
            component = ComponentNode(
                id=str(component_data["id"]),
                type=str(component_data["type"]),
                label=str(component_data.get("label") or COMPONENT_DEFINITIONS[str(component_data["type"])]["label"]),
                x=float(component_data.get("x", 0.0)),
                y=float(component_data.get("y", 0.0)),
                params={
                    str(key): float(value)
                    for key, value in dict(component_data.get("params", {})).items()
                },
            )
            graph.components[component.id] = component

        for stream_data in data.get("streams", []):
            stream = StreamLink(
                id=str(stream_data["id"]),
                number=int(stream_data.get("number", len(graph.streams) + 1)),
                source_component_id=str(stream_data["source_component_id"]),
                source_port=str(stream_data.get("source_port", "out")),
                target_component_id=str(stream_data["target_component_id"]),
                target_port=str(stream_data.get("target_port", "in")),
                mass_flow_kg_per_s=float(stream_data.get("mass_flow_kg_per_s", 1.0)),
                known_pressure_bar=_optional_float(stream_data.get("known_pressure_bar")),
                known_temperature_c=_optional_float(stream_data.get("known_temperature_c")),
            )
            graph.streams[stream.id] = stream

        graph.renumber_streams()
        return graph

    @staticmethod
    def _new_id(prefix: str) -> str:
        return f"{prefix}_{uuid4().hex[:8]}"


def calculate_graph(graph: ThermoGraph, *, fluid: str = "Water") -> GraphCalculationResult:
    result = GraphCalculationResult()

    for stream in graph.streams.values():
        if stream.known_pressure_bar is not None and stream.known_temperature_c is not None:
            result.stream_states[stream.id] = ThermodynamicState.from_pressure_temperature(
                fluid=fluid,
                pressure_pa=stream.known_pressure_bar * 100_000.0,
                temperature_k=stream.known_temperature_c + 273.15,
            )

    max_iterations = max(4, len(graph.components) + len(graph.streams) + 1)
    changed = True
    iteration = 0

    while changed and iteration < max_iterations:
        changed = False
        iteration += 1

        for component in graph.components.values():
            if component.type in {"inlet", "outlet"}:
                continue

            inlet_stream = graph.input_stream_for(component.id)
            outlet_stream = graph.output_stream_for(component.id)
            if inlet_stream is None or outlet_stream is None:
                continue
            if inlet_stream.id not in result.stream_states:
                continue
            if outlet_stream.id in result.stream_states:
                continue

            calculated_state = _solve_component(component, inlet_stream, result)
            if calculated_state is None:
                continue

            result.stream_states[outlet_stream.id] = calculated_state
            changed = True

    _add_diagnostics(graph, result)
    return result


def _solve_component(
    component: ComponentNode,
    inlet_stream: StreamLink,
    result: GraphCalculationResult,
) -> ThermodynamicState | None:
    inlet_state = result.stream_states[inlet_stream.id]
    stream = Stream(
        id=inlet_stream.id,
        mass_flow_kg_per_s=inlet_stream.mass_flow_kg_per_s,
        state=inlet_state,
        source_component_id=inlet_stream.source_component_id,
        target_component_id=inlet_stream.target_component_id,
    )

    if component.type == "pump":
        outlet_pressure_bar = component.params.get("outlet_pressure_bar", 10.0)
        pump = IdealPump(
            id=component.id,
            label=component.label,
            outlet_pressure_pa=outlet_pressure_bar * 100_000.0,
        )
        outlet = pump.solve(stream)
        result.component_values[component.id] = {
            "pump_work_kj_per_kg": (
                outlet.state.enthalpy_j_per_kg - inlet_state.enthalpy_j_per_kg
            )
            / 1_000.0
        }
        return outlet.state

    if component.type == "heater":
        outlet_temperature_c = component.params.get("outlet_temperature_c", 200.0)
        heater = Heater(
            id=component.id,
            label=component.label,
            outlet_temperature_k=outlet_temperature_c + 273.15,
        )
        outlet = heater.solve(stream)
        result.component_values[component.id] = {
            "heat_added_kj_per_kg": (
                outlet.state.enthalpy_j_per_kg - inlet_state.enthalpy_j_per_kg
            )
            / 1_000.0
        }
        return outlet.state

    result.messages.append(f"{component.label} kann noch nicht berechnet werden.")
    return None


def _add_diagnostics(graph: ThermoGraph, result: GraphCalculationResult) -> None:
    if not graph.streams:
        result.messages.append("Noch keine Streams verbunden.")
        return

    for stream in sorted(graph.streams.values(), key=lambda item: item.number):
        if stream.id not in result.stream_states:
            result.messages.append(
                f"{stream.label} wurde nicht berechnet. Wahrscheinlich fehlt ein bekannter Eintrittszustand."
            )


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)

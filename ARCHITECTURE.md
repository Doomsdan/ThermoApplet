# ThermoApplet Architecture

## Goal

ThermoApplet will let learners assemble digital thermal power plants from visual components. The calculation core should treat the plant as a directed graph:

- Nodes are thermodynamic components such as pumps, turbines, heaters, condensers, boilers, mixers, splitters, and valves.
- Edges are material connections carrying a mass flow and a thermodynamic state.
- A solver propagates and reconciles pressure, temperature, enthalpy, entropy, phase, and mass flow through the graph.

This first proof of concept implements a minimal open graph:

```text
feedwater_in -> ideal_pump -> pumped_water -> heater -> heated_water
```

## Core Concepts

### Thermodynamic State

A `ThermodynamicState` represents the intensive state of a fluid at one point in the graph.

Initial PoC fields:

- `fluid`: CoolProp fluid name, initially `Water`.
- `pressure_pa`: absolute pressure in Pa.
- `temperature_k`: temperature in K.
- `enthalpy_j_per_kg`: specific enthalpy in J/kg.
- `entropy_j_per_kg_k`: specific entropy in J/(kg K).
- `phase`: optional human-readable phase from the property backend.

The state should normally be created through factory methods such as `from_pressure_temperature` or `from_pressure_entropy` so that all dependent properties are calculated consistently by the selected thermodynamic backend.

### Connection / Stream

A `Stream` is a directed edge between two components. It carries:

- A unique `id`.
- A `mass_flow_kg_per_s`.
- A `state`, once known.
- Optional `source_component_id` and `target_component_id`.

In the visual app, streams will be the lines that connect component ports. In the calculation core, streams are the values passed between component models.

### Component

A `Component` is a graph node with named inlet and outlet ports. Each component owns a calculation rule:

```text
outlet_stream = component.solve(inlet_stream)
```

Initial base fields:

- `id`: stable component identifier.
- `label`: display label for the future UI.
- `inlet_count` and `outlet_count`: expected graph arity.

Initial concrete PoC components:

- `IdealPump`: raises pressure with ideal isentropic compression.
- `Heater`: raises temperature at constant pressure.

Future components should define their own parameters, for example isentropic efficiency for turbines/pumps, pressure losses for heat exchangers, and heat duty or outlet constraints for boilers.

## Thermodynamic Backend

The PoC uses `CoolProp` because it provides robust water/steam properties via IAPWS-IF97/HEOS style property calls and is easy to call from Python:

```python
PropsSI("H", "P", pressure_pa, "T", temperature_k, "Water")
```

The application code should keep CoolProp behind a small state API. That keeps the future GUI and graph solver independent from a specific property package and makes it possible to add alternatives later.

## Calculation Flow

For an open, acyclic graph:

1. User or scenario defines known inlet streams.
2. Components are evaluated in topological order.
3. Each component reads inlet stream states and writes outlet stream states.
4. Results are formatted for the UI or terminal.

For closed cycles and larger plants, the solver will need iteration because upstream and downstream constraints depend on each other. Later versions should add:

- Port-level constraints.
- Initial guesses.
- Residual equations.
- Convergence criteria.
- Diagnostics for over- and under-specified graphs.

## Units

Internal units are SI:

- Pressure: Pa
- Temperature: K
- Specific enthalpy: J/kg
- Specific entropy: J/(kg K)
- Mass flow: kg/s

The UI and terminal output can convert to learner-friendly units such as bar, degC, kJ/kg, and kJ/(kg K).

## Current PoC Scope

Implemented now:

- Water state calculation through CoolProp.
- Stream and component base classes.
- Ideal pump component.
- Constant-pressure heater component.
- Terminal example for an open pump-heater chain.

Explicitly not implemented yet:

- GUI.
- Closed-loop cycle solving.
- Component libraries beyond pump and heater.
- Pressure losses, efficiencies below 100 %, heat duties, and validation UI.
- Persistence format for user-built graphs.


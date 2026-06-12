from __future__ import annotations

import argparse
import tkinter as tk
from tkinter import messagebox, ttk

from .simulation import PumpHeaterInputs, PumpHeaterResult, simulate_pump_heater


class ThermoAppletGui(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("ThermoApplet - Desktop PoC")
        self.minsize(980, 620)
        
        # Fenster maximiert starten (Vollbild, aber mit Taskleiste und Titelzeile)
        self.state("zoomed")

        self.vars = {
            "fluid": tk.StringVar(value="Water"),
            "mass_flow": tk.StringVar(value="1.0"),
            "inlet_pressure": tk.StringVar(value="1.0"),
            "inlet_temperature": tk.StringVar(value="20.0"),
            "pump_pressure": tk.StringVar(value="10.0"),
            "heater_temperature": tk.StringVar(value="200.0"),
        }
        self.status_var = tk.StringVar(value="Ready")
        self.balance_var = tk.StringVar(value="")

        self._configure_style()
        self._build_layout()
        self.calculate()

    def _configure_style(self) -> None:
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Segoe UI", 14, "bold"))
        style.configure("Hint.TLabel", foreground="#555555")
        style.configure("Accent.TButton", padding=(14, 7))

    def _build_layout(self) -> None:
        sidebar = ttk.Frame(self, padding=16)
        sidebar.grid(row=0, column=0, sticky="nsw")
        sidebar.columnconfigure(1, weight=1)

        ttk.Label(sidebar, text="Pump-heater chain", style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        self._add_input(sidebar, 1, "Fluid", "fluid")
        self._add_input(sidebar, 2, "Mass flow [kg/s]", "mass_flow")
        self._add_input(sidebar, 3, "Inlet pressure [bar]", "inlet_pressure")
        self._add_input(sidebar, 4, "Inlet temperature [degC]", "inlet_temperature")
        self._add_input(sidebar, 5, "Pump outlet [bar]", "pump_pressure")
        self._add_input(sidebar, 6, "Heater outlet [degC]", "heater_temperature")

        ttk.Button(
            sidebar,
            text="Calculate",
            style="Accent.TButton",
            command=self.calculate,
        ).grid(row=7, column=0, columnspan=2, sticky="ew", pady=(16, 8))
        ttk.Button(sidebar, text="Reset defaults", command=self.reset_defaults).grid(
            row=8, column=0, columnspan=2, sticky="ew"
        )

        ttk.Label(
            sidebar,
            text=(
                "This PoC keeps the graph fixed. The values already use the same "
                "thermodynamic core as the terminal example."
            ),
            style="Hint.TLabel",
            wraplength=260,
        ).grid(row=9, column=0, columnspan=2, sticky="w", pady=(22, 0))

        main = ttk.Frame(self, padding=(0, 16, 16, 16))
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)

        self.canvas = tk.Canvas(
            main,
            height=210,
            background="#f7f8fa",
            highlightthickness=1,
            highlightbackground="#d7dbe0",
        )
        self.canvas.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.canvas.bind("<Configure>", lambda _event: self._draw_diagram())

        table_frame = ttk.Frame(main)
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        columns = ("point", "pressure", "temperature", "enthalpy", "entropy", "phase")
        self.results = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            height=6,
        )
        headings = {
            "point": "Point",
            "pressure": "p [bar]",
            "temperature": "T [degC]",
            "enthalpy": "h [kJ/kg]",
            "entropy": "s [kJ/(kg K)]",
            "phase": "Phase",
        }
        widths = {
            "point": 130,
            "pressure": 95,
            "temperature": 105,
            "enthalpy": 115,
            "entropy": 125,
            "phase": 105,
        }
        for key in columns:
            self.results.heading(key, text=headings[key])
            self.results.column(key, width=widths[key], anchor="center")
        self.results.grid(row=0, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.results.yview,
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.results.configure(yscrollcommand=scrollbar.set)

        ttk.Label(main, textvariable=self.balance_var, style="Title.TLabel").grid(
            row=2, column=0, sticky="w", pady=(14, 4)
        )
        ttk.Label(main, textvariable=self.status_var, style="Hint.TLabel").grid(
            row=3, column=0, sticky="w"
        )

    def _add_input(
        self,
        parent: ttk.Frame,
        row: int,
        label: str,
        variable_key: str,
    ) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=6)
        entry = ttk.Entry(parent, textvariable=self.vars[variable_key], width=18)
        entry.grid(row=row, column=1, sticky="ew", padx=(10, 0), pady=6)
        entry.bind("<Return>", lambda _event: self.calculate())

    def reset_defaults(self) -> None:
        defaults = PumpHeaterInputs()
        self.vars["fluid"].set(defaults.fluid)
        self.vars["mass_flow"].set(str(defaults.mass_flow_kg_per_s))
        self.vars["inlet_pressure"].set(str(defaults.inlet_pressure_bar))
        self.vars["inlet_temperature"].set(str(defaults.inlet_temperature_c))
        self.vars["pump_pressure"].set(str(defaults.pump_outlet_pressure_bar))
        self.vars["heater_temperature"].set(str(defaults.heater_outlet_temperature_c))
        self.calculate()

    def calculate(self) -> None:
        try:
            inputs = self._read_inputs()
            result = simulate_pump_heater(inputs)
        except Exception as exc:
            self.status_var.set("Calculation failed")
            messagebox.showerror("Calculation failed", str(exc))
            return

        self._update_table(result)
        self.balance_var.set(
            "Pump work: "
            f"{result.pump_work_kj_per_kg:.3f} kJ/kg   |   "
            "Heat input: "
            f"{result.heat_added_kj_per_kg:.3f} kJ/kg"
        )
        self.status_var.set("Calculation complete")
        self._draw_diagram()

    def _read_inputs(self) -> PumpHeaterInputs:
        inputs = PumpHeaterInputs(
            fluid=self.vars["fluid"].get().strip() or "Water",
            mass_flow_kg_per_s=float(self.vars["mass_flow"].get()),
            inlet_pressure_bar=float(self.vars["inlet_pressure"].get()),
            inlet_temperature_c=float(self.vars["inlet_temperature"].get()),
            pump_outlet_pressure_bar=float(self.vars["pump_pressure"].get()),
            heater_outlet_temperature_c=float(self.vars["heater_temperature"].get()),
        )

        if inputs.mass_flow_kg_per_s <= 0:
            raise ValueError("Mass flow must be greater than zero.")
        if inputs.inlet_pressure_bar <= 0 or inputs.pump_outlet_pressure_bar <= 0:
            raise ValueError("Pressures must be greater than zero.")

        return inputs

    def _update_table(self, result: PumpHeaterResult) -> None:
        for item in self.results.get_children():
            self.results.delete(item)

        for label, stream in result.streams:
            state = stream.state
            self.results.insert(
                "",
                "end",
                values=(
                    label,
                    f"{state.pressure_bar:.3f}",
                    f"{state.temperature_c:.3f}",
                    f"{state.enthalpy_kj_per_kg:.3f}",
                    f"{state.entropy_kj_per_kg_k:.5f}",
                    state.phase,
                ),
            )

    def _draw_diagram(self) -> None:
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), 700)
        height = max(self.canvas.winfo_height(), 200)
        center_y = height // 2
        pipe_color = "#2f5d7c"
        equipment_color = "#20252b"

        inlet_x = 70
        pump_x = width // 2 - 150
        heater_x = width // 2 + 130
        outlet_x = width - 70

        pump_radius = 42
        heater_width = 138
        heater_height = 78

        pipe_segments = [
            (inlet_x + 42, pump_x - pump_radius),
            (pump_x + pump_radius, heater_x - heater_width // 2),
            (heater_x + heater_width // 2, outlet_x - 42),
        ]
        for start_x, end_x in pipe_segments:
            self._draw_arrow(start_x, end_x, center_y, pipe_color)

        self._draw_boundary_arrow(inlet_x, center_y, "Feedwater")
        self._draw_pump_symbol(pump_x, center_y, pump_radius, pipe_color, equipment_color)
        self._draw_heater_symbol(
            heater_x,
            center_y,
            heater_width,
            heater_height,
            pipe_color,
            equipment_color,
        )
        self._draw_boundary_arrow(outlet_x, center_y, "Outlet")

        self.canvas.create_text(
            28,
            24,
            text="Fixed process schematic",
            fill="#20252b",
            anchor="w",
            font=("Segoe UI", 13, "bold"),
        )

    def _draw_arrow(
        self,
        start_x: int,
        end_x: int,
        y: int,
        color: str = "#2f5d7c",
    ) -> None:
        self.canvas.create_line(
            start_x,
            y,
            end_x,
            y,
            fill=color,
            width=4,
            arrow=tk.LAST,
            arrowshape=(14, 18, 7),
        )

    def _draw_boundary_arrow(
        self,
        x: int,
        y: int,
        label: str,
    ) -> None:
        points = [
            x - 34,
            y - 22,
            x + 32,
            y,
            x - 34,
            y + 22,
        ]
        self.canvas.create_polygon(
            points,
            fill="#ffffff",
            outline="#2f5d7c",
            width=3,
        )
        self.canvas.create_text(
            x,
            y + 48,
            text=label,
            fill="#20252b",
            font=("Segoe UI", 10),
        )

    def _draw_pump_symbol(
        self,
        x: int,
        y: int,
        radius: int,
        pipe_color: str,
        equipment_color: str,
    ) -> None:
        self.canvas.create_oval(
            x - radius,
            y - radius,
            x + radius,
            y + radius,
            fill="#ffffff",
            outline=equipment_color,
            width=3,
        )
        self.canvas.create_polygon(
            x - 18,
            y - 24,
            x + 25,
            y,
            x - 18,
            y + 24,
            fill="#ffffff",
            outline=pipe_color,
            width=3,
        )
        self.canvas.create_line(
            x - 26,
            y,
            x - radius,
            y,
            fill=pipe_color,
            width=4,
        )
        self.canvas.create_line(
            x + 25,
            y,
            x + radius,
            y,
            fill=pipe_color,
            width=4,
        )
        self._draw_equipment_label(x, y + radius + 22, "Pumpe")

    def _draw_heater_symbol(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        pipe_color: str,
        equipment_color: str,
    ) -> None:
        left = x - width // 2
        right = x + width // 2
        top = y - height // 2
        bottom = y + height // 2

        self.canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            fill="#ffffff",
            outline=equipment_color,
            width=3,
        )
        self.canvas.create_line(
            left,
            y,
            right,
            y,
            fill=pipe_color,
            width=4,
        )
        coil_points = [
            left + 18,
            y - 22,
            left + 34,
            y + 22,
            left + 50,
            y - 22,
            left + 66,
            y + 22,
            left + 82,
            y - 22,
            left + 98,
            y + 22,
            left + 116,
            y - 22,
        ]
        self.canvas.create_line(
            *coil_points,
            fill="#a6432d",
            width=3,
            smooth=False,
        )
        for arrow_x in (x - 34, x, x + 34):
            self.canvas.create_line(
                arrow_x,
                bottom + 30,
                arrow_x,
                bottom + 8,
                fill="#a6432d",
                width=2,
                arrow=tk.LAST,
                arrowshape=(9, 12, 5),
            )
        self._draw_equipment_label(x, bottom + 50, "Erhitzer")

    def _draw_equipment_label(self, x: int, y: int, label: str) -> None:
        self.canvas.create_text(
            x,
            y,
            text=label,
            fill="#20252b",
            font=("Segoe UI", 10, "bold"),
        )


def run_smoke_test() -> None:
    result = simulate_pump_heater(PumpHeaterInputs())
    if result.heated_water.state.temperature_c < 199.9:
        raise RuntimeError("Unexpected heater outlet temperature.")
    print("GUI smoke test passed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()

    if args.smoke_test:
        run_smoke_test()
        return

    app = ThermoAppletGui()
    app.mainloop()


if __name__ == "__main__":
    main()

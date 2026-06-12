from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

from PySide6.QtCore import QLineF, QMimeData, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QDrag,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QApplication,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .graph import (
    COMPONENT_DEFINITIONS,
    ComponentNode,
    StreamLink,
    ThermoGraph,
    calculate_graph,
)
from .state import ThermodynamicState


MIME_COMPONENT = "application/x-thermoapplet-component"


class ComponentPalette(QListWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setDragEnabled(True)
        self.setSpacing(6)
        self.setMinimumWidth(150)

        for component_type, definition in COMPONENT_DEFINITIONS.items():
            if not definition["palette"]:
                continue
            item = QListWidgetItem(str(definition["label"]))
            item.setData(Qt.ItemDataRole.UserRole, component_type)
            self.addItem(item)

    def mimeData(self, items: list[QListWidgetItem]) -> QMimeData:
        mime_data = QMimeData()
        if items:
            component_type = str(items[0].data(Qt.ItemDataRole.UserRole))
            mime_data.setData(MIME_COMPONENT, component_type.encode("utf-8"))
        return mime_data

    def startDrag(self, supported_actions: Qt.DropAction) -> None:
        item = self.currentItem()
        if item is None:
            return

        drag = QDrag(self)
        drag.setMimeData(self.mimeData([item]))
        drag.exec(supported_actions)


class DiagramView(QGraphicsView):
    def __init__(self, scene: "DiagramScene", editor: "ThermoAppletWindow") -> None:
        super().__init__(scene)
        self.editor = editor
        self.setAcceptDrops(True)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)

    def dragEnterEvent(self, event: Any) -> None:
        if event.mimeData().hasFormat(MIME_COMPONENT):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: Any) -> None:
        if event.mimeData().hasFormat(MIME_COMPONENT):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: Any) -> None:
        if not event.mimeData().hasFormat(MIME_COMPONENT):
            super().dropEvent(event)
            return

        component_type = bytes(event.mimeData().data(MIME_COMPONENT)).decode("utf-8")
        scene_pos = self.mapToScene(event.position().toPoint())
        self.editor.add_component(component_type, scene_pos)
        event.acceptProposedAction()


class DiagramScene(QGraphicsScene):
    def __init__(self, editor: "ThermoAppletWindow") -> None:
        super().__init__(editor)
        self.editor = editor
        self.pending_port: tuple[str, str] | None = None
        self.temp_line: QGraphicsLineItem | None = None
        self.selectionChanged.connect(self.editor.update_properties_panel)

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            port = self.find_port_at(event.scenePos())
            if port is not None:
                component_id, port_name, port_kind = port
                if port_kind == "output":
                    self.start_connection(component_id, port_name, event.scenePos())
                    event.accept()
                    return
                if port_kind == "input" and self.pending_port is not None:
                    source_component_id, source_port = self.pending_port
                    self.editor.add_stream_from_ports(
                        source_component_id,
                        source_port,
                        component_id,
                        port_name,
                    )
                    self.cancel_connection()
                    event.accept()
                    return

            if self.pending_port is not None:
                self.cancel_connection()

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self.pending_port is not None and self.temp_line is not None:
            source_component_id, source_port = self.pending_port
            source_item = self.editor.component_items[source_component_id]
            start = source_item.port_scene_pos(source_port)
            self.temp_line.setLine(QLineF(start, event.scenePos()))
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Escape and self.pending_port is not None:
            self.cancel_connection()
            event.accept()
            return
        super().keyPressEvent(event)

    def find_port_at(self, scene_pos: QPointF) -> tuple[str, str, str] | None:
        for item in self.editor.component_items.values():
            port = item.port_at_scene_pos(scene_pos)
            if port is not None:
                return port
        return None

    def start_connection(self, component_id: str, port_name: str, scene_pos: QPointF) -> None:
        self.cancel_connection()
        self.pending_port = (component_id, port_name)
        component_item = self.editor.component_items[component_id]
        start = component_item.port_scene_pos(port_name)
        self.temp_line = self.addLine(
            QLineF(start, scene_pos),
            QPen(QColor("#6b7785"), 2, Qt.PenStyle.DashLine),
        )
        self.temp_line.setZValue(-10)
        self.editor.statusBar().showMessage("Eingang anklicken, um den Stream zu verbinden.")

    def cancel_connection(self) -> None:
        if self.temp_line is not None:
            self.removeItem(self.temp_line)
        self.temp_line = None
        self.pending_port = None
        self.editor.statusBar().clearMessage()


class ComponentItem(QGraphicsItem):
    WIDTH = 132
    HEIGHT = 116
    PORT_RADIUS = 8

    def __init__(self, component: ComponentNode) -> None:
        super().__init__()
        self.component = component
        self.setPos(component.x, component.y)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setZValue(10)
        self.setToolTip(component.label)

    def boundingRect(self) -> QRectF:
        return QRectF(
            -self.WIDTH / 2,
            -self.HEIGHT / 2,
            self.WIDTH,
            self.HEIGHT,
        )

    def paint(self, painter: QPainter, _option: Any, _widget: QWidget | None = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isSelected():
            painter.setPen(QPen(QColor("#2f7de1"), 2, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(self.boundingRect().adjusted(3, 3, -3, -3), 8, 8)

        if self.component.type == "pump":
            self._paint_pump(painter)
        elif self.component.type == "heater":
            self._paint_heater(painter)
        elif self.component.type == "inlet":
            self._paint_boundary(painter, "Eintritt", output=True)
        elif self.component.type == "outlet":
            self._paint_boundary(painter, "Austritt", output=False)

        self._paint_ports(painter)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            scene = self.scene()
            if scene is not None and hasattr(scene, "editor"):
                scene.editor.component_moved(self.component.id, self.pos())
        return super().itemChange(change, value)

    def port_scene_pos(self, port_name: str) -> QPointF:
        return self.mapToScene(self._port_local_pos(port_name))

    def port_at_scene_pos(self, scene_pos: QPointF) -> tuple[str, str, str] | None:
        for port_name in self.component.inputs:
            if QLineF(scene_pos, self.port_scene_pos(port_name)).length() <= 14:
                return self.component.id, port_name, "input"
        for port_name in self.component.outputs:
            if QLineF(scene_pos, self.port_scene_pos(port_name)).length() <= 14:
                return self.component.id, port_name, "output"
        return None

    def _port_local_pos(self, port_name: str) -> QPointF:
        if port_name == "in":
            return QPointF(-58, 0)
        return QPointF(58, 0)

    def _paint_ports(self, painter: QPainter) -> None:
        for port_name in self.component.inputs:
            self._paint_port(painter, self._port_local_pos(port_name), QColor("#3d7b46"))
        for port_name in self.component.outputs:
            self._paint_port(painter, self._port_local_pos(port_name), QColor("#2f5d7c"))

    def _paint_port(self, painter: QPainter, pos: QPointF, color: QColor) -> None:
        painter.setPen(QPen(color, 2))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(pos, self.PORT_RADIUS, self.PORT_RADIUS)

    def _paint_pump(self, painter: QPainter) -> None:
        equipment = QColor("#20252b")
        pipe = QColor("#2f5d7c")

        painter.setPen(QPen(equipment, 3))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(QPointF(0, 0), 34, 34)

        painter.setPen(QPen(pipe, 3))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(-17, -23),
                    QPointF(25, 0),
                    QPointF(-17, 23),
                ]
            )
        )
        painter.setPen(QPen(pipe, 4))
        painter.drawLine(QPointF(-58, 0), QPointF(-34, 0))
        painter.drawLine(QPointF(25, 0), QPointF(58, 0))
        self._paint_label(painter, "Pumpe")

    def _paint_heater(self, painter: QPainter) -> None:
        equipment = QColor("#20252b")
        pipe = QColor("#2f5d7c")
        heat = QColor("#a6432d")

        rect = QRectF(-48, -31, 96, 62)
        painter.setPen(QPen(equipment, 3))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawRect(rect)

        painter.setPen(QPen(pipe, 4))
        painter.drawLine(QPointF(-58, 0), QPointF(58, 0))

        painter.setPen(QPen(heat, 3))
        points = [
            QPointF(-38, -20),
            QPointF(-24, 20),
            QPointF(-10, -20),
            QPointF(4, 20),
            QPointF(18, -20),
            QPointF(32, 20),
            QPointF(42, -20),
        ]
        for start, end in zip(points, points[1:]):
            painter.drawLine(start, end)

        for x in (-26, 0, 26):
            painter.drawLine(QPointF(x, 54), QPointF(x, 38))
            self._draw_arrow_head(painter, QPointF(x, 36), QPointF(x, 48), heat)

        self._paint_label(painter, "Erhitzer")

    def _paint_boundary(self, painter: QPainter, label: str, *, output: bool) -> None:
        color = QColor("#2f5d7c")
        painter.setPen(QPen(color, 3))
        painter.setBrush(QBrush(QColor("#ffffff")))
        if output:
            polygon = QPolygonF(
                [
                    QPointF(-42, -24),
                    QPointF(34, 0),
                    QPointF(-42, 24),
                ]
            )
        else:
            polygon = QPolygonF(
                [
                    QPointF(42, -24),
                    QPointF(-34, 0),
                    QPointF(42, 24),
                ]
            )
        painter.drawPolygon(polygon)
        self._paint_label(painter, label)

    def _paint_label(self, painter: QPainter, label: str) -> None:
        painter.setPen(QPen(QColor("#20252b"), 1))
        painter.drawText(
            QRectF(-60, 39, 120, 24),
            Qt.AlignmentFlag.AlignCenter,
            label,
        )

    def _draw_arrow_head(
        self,
        painter: QPainter,
        tip: QPointF,
        previous: QPointF,
        color: QColor,
    ) -> None:
        angle = math.atan2(tip.y() - previous.y(), tip.x() - previous.x())
        size = 8
        points = QPolygonF(
            [
                tip,
                QPointF(
                    tip.x() - size * math.cos(angle - math.pi / 6),
                    tip.y() - size * math.sin(angle - math.pi / 6),
                ),
                QPointF(
                    tip.x() - size * math.cos(angle + math.pi / 6),
                    tip.y() - size * math.sin(angle + math.pi / 6),
                ),
            ]
        )
        painter.setBrush(QBrush(color))
        painter.setPen(QPen(color, 1))
        painter.drawPolygon(points)


class StreamItem(QGraphicsItem):
    def __init__(self, stream: StreamLink, editor: "ThermoAppletWindow") -> None:
        super().__init__()
        self.stream = stream
        self.editor = editor
        self.path = QPainterPath()
        self.midpoint = QPointF()
        self.target_point = QPointF()
        self.previous_target_point = QPointF()
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(0)
        self.update_geometry()

    def boundingRect(self) -> QRectF:
        return self.shape().boundingRect().adjusted(-16, -28, 16, 16)

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(18)
        shape = stroker.createStroke(self.path)
        shape.addEllipse(self.midpoint, 13, 13)
        return shape

    def paint(self, painter: QPainter, _option: Any, _widget: QWidget | None = None) -> None:
        color = QColor("#d07a2d") if self.isSelected() else QColor("#2f5d7c")
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(color, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path)

        self._draw_arrow_head(painter, color)

        painter.setPen(QPen(color, 2))
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(self.midpoint, 9, 9)

        painter.setPen(QPen(QColor("#20252b"), 1))
        painter.drawText(
            QRectF(self.midpoint.x() - 24, self.midpoint.y() - 34, 48, 18),
            Qt.AlignmentFlag.AlignCenter,
            self.stream.label,
        )

    def update_geometry(self) -> None:
        self.prepareGeometryChange()
        source_item = self.editor.component_items.get(self.stream.source_component_id)
        target_item = self.editor.component_items.get(self.stream.target_component_id)
        if source_item is None or target_item is None:
            self.path = QPainterPath()
            return

        start = source_item.port_scene_pos(self.stream.source_port)
        end = target_item.port_scene_pos(self.stream.target_port)
        dx = max(70.0, abs(end.x() - start.x()) * 0.45)

        self.path = QPainterPath(start)
        self.path.cubicTo(
            QPointF(start.x() + dx, start.y()),
            QPointF(end.x() - dx, end.y()),
            end,
        )
        self.midpoint = self.path.pointAtPercent(0.5)
        self.target_point = end
        self.previous_target_point = self.path.pointAtPercent(0.94)
        self.update()

    def _draw_arrow_head(self, painter: QPainter, color: QColor) -> None:
        angle = math.atan2(
            self.target_point.y() - self.previous_target_point.y(),
            self.target_point.x() - self.previous_target_point.x(),
        )
        size = 12
        points = QPolygonF(
            [
                self.target_point,
                QPointF(
                    self.target_point.x() - size * math.cos(angle - math.pi / 6),
                    self.target_point.y() - size * math.sin(angle - math.pi / 6),
                ),
                QPointF(
                    self.target_point.x() - size * math.cos(angle + math.pi / 6),
                    self.target_point.y() - size * math.sin(angle + math.pi / 6),
                ),
            ]
        )
        painter.setPen(QPen(color, 1))
        painter.setBrush(QBrush(color))
        painter.drawPolygon(points)


class ThermoAppletWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ThermoApplet - Desktop Baukasten PoC")
        self.resize(1280, 760)

        self.graph = ThermoGraph.demo()
        self.last_result = None
        self.component_items: dict[str, ComponentItem] = {}
        self.stream_items: dict[str, StreamItem] = {}

        self.scene = DiagramScene(self)
        self.scene.setSceneRect(0, 0, 980, 620)
        self.view = DiagramView(self.scene, self)

        self.properties_panel = QWidget()
        self.properties_layout = QVBoxLayout(self.properties_panel)
        self.properties_layout.setContentsMargins(14, 14, 14, 14)
        self.properties_layout.setSpacing(10)

        self.result_table = QTableWidget(0, 9)
        self.result_table.setHorizontalHeaderLabels(
            ["Stream", "Von", "Nach", "m [kg/s]", "p [bar]", "T [degC]", "h [kJ/kg]", "s [kJ/kgK]", "Phase"]
        )
        self.result_table.setMaximumHeight(180)

        self._build_layout()
        self._create_actions()
        self._apply_style()
        self.rebuild_scene()
        self.calculate()

    def _build_layout(self) -> None:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_palette_panel())
        splitter.addWidget(self._build_workspace_panel())
        splitter.addWidget(self._build_properties_frame())
        splitter.setSizes([190, 820, 310])
        self.setCentralWidget(splitter)

    def _build_palette_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setMinimumWidth(180)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)

        title = QLabel("Baukasten")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        hint = QLabel("Komponente auf die Fläche ziehen.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        layout.addWidget(hint)

        layout.addWidget(ComponentPalette(), 1)
        layout.addSpacing(8)

        new_button = QPushButton("Neu")
        new_button.clicked.connect(self.new_project)
        layout.addWidget(new_button)

        demo_button = QPushButton("Demo laden")
        demo_button.clicked.connect(self.load_demo_project)
        layout.addWidget(demo_button)

        load_button = QPushButton("Laden")
        load_button.clicked.connect(self.load_project)
        layout.addWidget(load_button)

        save_button = QPushButton("Speichern")
        save_button.clicked.connect(self.save_project)
        layout.addWidget(save_button)

        layout.addStretch(1)
        return panel

    def _build_workspace_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)

        controls = QHBoxLayout()
        calculate_button = QPushButton("Berechnen")
        calculate_button.setObjectName("primaryButton")
        calculate_button.clicked.connect(self.calculate)
        controls.addWidget(calculate_button)

        delete_button = QPushButton("Auswahl löschen")
        delete_button.clicked.connect(self.delete_selected)
        controls.addWidget(delete_button)

        controls.addStretch(1)
        layout.addLayout(controls)
        layout.addWidget(self.view, 1)
        layout.addWidget(self.result_table)
        return panel

    def _build_properties_frame(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("sidePanel")
        frame.setMinimumWidth(290)
        frame.setLayout(QVBoxLayout())
        frame.layout().setContentsMargins(0, 0, 0, 0)
        frame.layout().addWidget(self.properties_panel)
        return frame

    def _create_actions(self) -> None:
        delete_action = QAction("Auswahl löschen", self)
        delete_action.setShortcut(QKeySequence.StandardKey.Delete)
        delete_action.triggered.connect(self.delete_selected)
        self.addAction(delete_action)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #f4f5f7;
            }
            QFrame#sidePanel {
                background: #ffffff;
                border: 1px solid #d8dde5;
            }
            QLabel#panelTitle {
                font-size: 16px;
                font-weight: 700;
                color: #20252b;
            }
            QLabel#hint {
                color: #5b6470;
            }
            QPushButton {
                padding: 7px 10px;
            }
            QPushButton#primaryButton {
                background: #2f5d7c;
                color: white;
                border: 0;
                border-radius: 4px;
                padding: 8px 14px;
                font-weight: 600;
            }
            QGraphicsView {
                background: #f9fafb;
                border: 1px solid #d8dde5;
            }
            """
        )

    def rebuild_scene(self) -> None:
        self.scene.clear()
        self.scene.pending_port = None
        self.scene.temp_line = None
        self.component_items.clear()
        self.stream_items.clear()

        for component in self.graph.components.values():
            item = ComponentItem(component)
            self.scene.addItem(item)
            self.component_items[component.id] = item

        for stream in sorted(self.graph.streams.values(), key=lambda item: item.number):
            item = StreamItem(stream, self)
            self.scene.addItem(item)
            self.stream_items[stream.id] = item

        self.update_properties_panel()

    def add_component(self, component_type: str, scene_pos: QPointF) -> None:
        component = self.graph.add_component(component_type, scene_pos.x(), scene_pos.y())
        item = ComponentItem(component)
        self.scene.addItem(item)
        self.component_items[component.id] = item
        self.scene.clearSelection()
        item.setSelected(True)
        self.statusBar().showMessage(f"{component.label} hinzugefügt.")

    def add_stream_from_ports(
        self,
        source_component_id: str,
        source_port: str,
        target_component_id: str,
        target_port: str,
    ) -> None:
        try:
            stream = self.graph.add_stream(
                source_component_id,
                source_port,
                target_component_id,
                target_port,
            )
        except ValueError as exc:
            QMessageBox.information(self, "Verbindung nicht möglich", str(exc))
            return

        item = StreamItem(stream, self)
        self.scene.addItem(item)
        self.stream_items[stream.id] = item
        self.scene.clearSelection()
        item.setSelected(True)
        self.refresh_stream_labels()
        self.statusBar().showMessage(f"{stream.label} verbunden.")

    def component_moved(self, component_id: str, position: QPointF) -> None:
        component = self.graph.components.get(component_id)
        if component is None:
            return
        component.x = position.x()
        component.y = position.y()
        for stream in self.graph.streams.values():
            if (
                stream.source_component_id == component_id
                or stream.target_component_id == component_id
            ):
                item = self.stream_items.get(stream.id)
                if item is not None:
                    item.update_geometry()

    def refresh_stream_labels(self) -> None:
        for item in self.stream_items.values():
            item.update()
        self.update_result_table()

    def update_properties_panel(self) -> None:
        self._clear_properties_panel()
        selected = self.scene.selectedItems()
        if not selected:
            self._show_project_help()
            return

        item = selected[0]
        if isinstance(item, ComponentItem):
            self._show_component_properties(item.component)
            return
        if isinstance(item, StreamItem):
            self._show_stream_properties(item.stream)
            return

        self._show_project_help()

    def _show_project_help(self) -> None:
        self._add_panel_title("Eigenschaften")
        label = QLabel(
            "Komponente oder Stream auswählen. Neue Streams entstehen, indem du zuerst einen Ausgangsport und danach einen Eingangsport anklickst."
        )
        label.setWordWrap(True)
        label.setObjectName("hint")
        self.properties_layout.addWidget(label)
        self.properties_layout.addStretch(1)

    def _show_component_properties(self, component: ComponentNode) -> None:
        self._add_panel_title(component.label)
        form = QFormLayout()
        form.addRow("Typ", QLabel(component.type))

        label_edit = QLineEdit(component.label)
        form.addRow("Name", label_edit)

        widgets: dict[str, QDoubleSpinBox] = {}
        if component.type == "pump":
            spin = self._double_spin(component.params.get("outlet_pressure_bar", 10.0), 0.01, 500.0, 3)
            widgets["outlet_pressure_bar"] = spin
            form.addRow("Ausgangsdruck [bar]", spin)
        elif component.type == "heater":
            spin = self._double_spin(component.params.get("outlet_temperature_c", 200.0), -100.0, 900.0, 3)
            widgets["outlet_temperature_c"] = spin
            form.addRow("Ausgangstemp. [degC]", spin)

        self.properties_layout.addLayout(form)

        apply_button = QPushButton("Übernehmen")
        apply_button.clicked.connect(lambda: self._apply_component_properties(component, label_edit, widgets))
        self.properties_layout.addWidget(apply_button)

        delete_button = QPushButton("Komponente löschen")
        delete_button.setEnabled(component.type not in {"inlet", "outlet"})
        delete_button.clicked.connect(lambda: self.delete_component(component.id))
        self.properties_layout.addWidget(delete_button)

        self._add_component_results(component)
        self.properties_layout.addStretch(1)

    def _show_stream_properties(self, stream: StreamLink) -> None:
        self._add_panel_title(stream.label)
        form = QFormLayout()
        form.addRow("Von", QLabel(self.graph.components[stream.source_component_id].label))
        form.addRow("Nach", QLabel(self.graph.components[stream.target_component_id].label))

        mass_flow = self._double_spin(stream.mass_flow_kg_per_s, 0.000001, 1_000_000.0, 4)
        form.addRow("Massenstrom [kg/s]", mass_flow)

        pressure = QLineEdit("" if stream.known_pressure_bar is None else str(stream.known_pressure_bar))
        temperature = QLineEdit("" if stream.known_temperature_c is None else str(stream.known_temperature_c))
        pressure.setPlaceholderText("optional")
        temperature.setPlaceholderText("optional")
        form.addRow("Bekannter Druck [bar]", pressure)
        form.addRow("Bekannte Temp. [degC]", temperature)

        self.properties_layout.addLayout(form)

        hint = QLabel("Leere Zustandsfelder bedeuten: Der Stream wird aus vorgeschalteten Bauteilen berechnet.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        self.properties_layout.addWidget(hint)

        apply_button = QPushButton("Übernehmen")
        apply_button.clicked.connect(lambda: self._apply_stream_properties(stream, mass_flow, pressure, temperature))
        self.properties_layout.addWidget(apply_button)

        delete_button = QPushButton("Stream löschen")
        delete_button.clicked.connect(lambda: self.delete_stream(stream.id))
        self.properties_layout.addWidget(delete_button)

        self._add_stream_results(stream)
        self.properties_layout.addStretch(1)

    def _add_component_results(self, component: ComponentNode) -> None:
        if self.last_result is None:
            return
        values = self.last_result.component_values.get(component.id)
        if not values:
            return

        self.properties_layout.addSpacing(8)
        self.properties_layout.addWidget(QLabel("Berechnete Werte"))
        for key, value in values.items():
            label = {
                "pump_work_kj_per_kg": "Pumpenarbeit [kJ/kg]",
                "heat_added_kj_per_kg": "Wärmezufuhr [kJ/kg]",
            }.get(key, key)
            self.properties_layout.addWidget(QLabel(f"{label}: {value:.3f}"))

    def _add_stream_results(self, stream: StreamLink) -> None:
        if self.last_result is None:
            return
        state = self.last_result.stream_states.get(stream.id)
        if state is None:
            self.properties_layout.addWidget(QLabel("Noch nicht berechnet."))
            return

        self.properties_layout.addSpacing(8)
        self.properties_layout.addWidget(QLabel("Berechneter Zustand"))
        for text in self._state_lines(state):
            self.properties_layout.addWidget(QLabel(text))

    def _apply_component_properties(
        self,
        component: ComponentNode,
        label_edit: QLineEdit,
        widgets: dict[str, QDoubleSpinBox],
    ) -> None:
        component.label = label_edit.text().strip() or COMPONENT_DEFINITIONS[component.type]["label"]
        for key, widget in widgets.items():
            component.params[key] = widget.value()
        self.component_items[component.id].component = component
        self.component_items[component.id].update()
        self.last_result = None
        self.update_result_table()
        self.statusBar().showMessage("Komponentenwerte aktualisiert.")

    def _apply_stream_properties(
        self,
        stream: StreamLink,
        mass_flow: QDoubleSpinBox,
        pressure: QLineEdit,
        temperature: QLineEdit,
    ) -> None:
        try:
            stream.mass_flow_kg_per_s = mass_flow.value()
            stream.known_pressure_bar = self._optional_float(pressure.text())
            stream.known_temperature_c = self._optional_float(temperature.text())
        except ValueError:
            QMessageBox.warning(self, "Ungültiger Wert", "Bitte numerische Werte oder leere Felder verwenden.")
            return

        self.last_result = None
        self.update_result_table()
        self.statusBar().showMessage(f"{stream.label} aktualisiert.")

    def delete_selected(self) -> None:
        selected = list(self.scene.selectedItems())
        if not selected:
            return

        for item in selected:
            if isinstance(item, StreamItem):
                self.graph.remove_stream(item.stream.id)
            elif isinstance(item, ComponentItem):
                if item.component.type in {"inlet", "outlet"}:
                    QMessageBox.information(self, "Nicht löschbar", "Eintritt und Austritt bleiben als Systemgrenzen erhalten.")
                    continue
                self.graph.remove_component(item.component.id)

        self.last_result = None
        self.rebuild_scene()
        self.update_result_table()

    def delete_component(self, component_id: str) -> None:
        component = self.graph.components.get(component_id)
        if component is None:
            return
        if component.type in {"inlet", "outlet"}:
            return
        self.graph.remove_component(component_id)
        self.last_result = None
        self.rebuild_scene()
        self.update_result_table()

    def delete_stream(self, stream_id: str) -> None:
        self.graph.remove_stream(stream_id)
        self.last_result = None
        self.rebuild_scene()
        self.update_result_table()

    def calculate(self) -> None:
        try:
            self.last_result = calculate_graph(self.graph)
        except Exception as exc:
            QMessageBox.critical(self, "Berechnung fehlgeschlagen", str(exc))
            return

        self.update_result_table()
        self.update_properties_panel()
        if self.last_result.messages:
            self.statusBar().showMessage(" | ".join(self.last_result.messages[:2]))
        else:
            self.statusBar().showMessage("Berechnung abgeschlossen.")

    def update_result_table(self) -> None:
        streams = sorted(self.graph.streams.values(), key=lambda item: item.number)
        self.result_table.setRowCount(len(streams))

        for row, stream in enumerate(streams):
            source = self.graph.components[stream.source_component_id]
            target = self.graph.components[stream.target_component_id]
            state = None if self.last_result is None else self.last_result.stream_states.get(stream.id)
            values = [
                stream.label,
                source.label,
                target.label,
                f"{stream.mass_flow_kg_per_s:.4g}",
                "",
                "",
                "",
                "",
                "",
            ]
            if state is not None:
                values[4:] = [
                    f"{state.pressure_bar:.3f}",
                    f"{state.temperature_c:.3f}",
                    f"{state.enthalpy_kj_per_kg:.3f}",
                    f"{state.entropy_kj_per_kg_k:.5f}",
                    state.phase,
                ]

            for column, value in enumerate(values):
                self.result_table.setItem(row, column, QTableWidgetItem(value))

        self.result_table.resizeColumnsToContents()

    def new_project(self) -> None:
        self.graph = ThermoGraph.default()
        self.last_result = None
        self.rebuild_scene()
        self.update_result_table()
        self.statusBar().showMessage("Neues Projekt erstellt.")

    def load_demo_project(self) -> None:
        self.graph = ThermoGraph.demo()
        self.last_result = None
        self.rebuild_scene()
        self.calculate()
        self.statusBar().showMessage("Demo-Projekt geladen.")

    def save_project(self) -> None:
        path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "ThermoApplet-Projekt speichern",
            "thermoapplet-project.json",
            "ThermoApplet Project (*.json)",
        )
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"

        Path(path).write_text(
            json.dumps(self.graph.to_dict(), indent=2),
            encoding="utf-8",
        )
        self.statusBar().showMessage(f"Projekt gespeichert: {path}")

    def load_project(self) -> None:
        path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "ThermoApplet-Projekt laden",
            "",
            "ThermoApplet Project (*.json)",
        )
        if not path:
            return

        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.graph = ThermoGraph.from_dict(data)
        self.last_result = None
        self.rebuild_scene()
        self.update_result_table()
        self.statusBar().showMessage(f"Projekt geladen: {path}")

    def _clear_properties_panel(self) -> None:
        while self.properties_layout.count():
            item = self.properties_layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()
            if widget is not None:
                widget.deleteLater()
            elif child_layout is not None:
                self._clear_layout(child_layout)

    def _clear_layout(self, layout: Any) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            child_layout = item.layout()
            if widget is not None:
                widget.deleteLater()
            elif child_layout is not None:
                self._clear_layout(child_layout)

    def _add_panel_title(self, text: str) -> None:
        title = QLabel(text)
        title.setObjectName("panelTitle")
        self.properties_layout.addWidget(title)

    def _double_spin(
        self,
        value: float,
        minimum: float,
        maximum: float,
        decimals: int,
    ) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setValue(value)
        spin.setKeyboardTracking(False)
        spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return spin

    def _optional_float(self, value: str) -> float | None:
        value = value.strip().replace(",", ".")
        if not value:
            return None
        return float(value)

    def _state_lines(self, state: ThermodynamicState) -> list[str]:
        return [
            f"p = {state.pressure_bar:.3f} bar",
            f"T = {state.temperature_c:.3f} degC",
            f"h = {state.enthalpy_kj_per_kg:.3f} kJ/kg",
            f"s = {state.entropy_kj_per_kg_k:.5f} kJ/(kg K)",
            f"Phase: {state.phase}",
        ]


def run_smoke_test() -> None:
    graph = ThermoGraph.demo()
    result = calculate_graph(graph)
    if len(result.stream_states) != 3:
        raise RuntimeError("Expected all demo streams to be calculated.")

    data = graph.to_dict()
    reloaded = ThermoGraph.from_dict(data)
    if [stream.number for stream in reloaded.streams.values()] != [1, 2, 3]:
        raise RuntimeError("Stream numbering did not survive JSON roundtrip.")

    first_stream = sorted(reloaded.streams.values(), key=lambda item: item.number)[0]
    reloaded.remove_stream(first_stream.id)
    if [stream.number for stream in sorted(reloaded.streams.values(), key=lambda item: item.number)] != [1, 2]:
        raise RuntimeError("Stream renumbering after deletion failed.")

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = ThermoAppletWindow()
    if "Baukasten" not in window.windowTitle():
        raise RuntimeError("GUI window did not initialize correctly.")
    window.close()
    app.quit()

    print("PySide6 GUI smoke test passed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()

    if args.smoke_test:
        run_smoke_test()
        return

    app = QApplication(sys.argv)
    window = ThermoAppletWindow()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

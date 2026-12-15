# -*- coding: utf-8 -*-
"""Chat-Panel des KI-Assistenten (QDockWidget, ohne .ui-Datei)."""

from qgis.core import QgsMapLayerProxyModel, QgsSettings
from qgis.gui import QgsCollapsibleGroupBox, QgsMapLayerComboBox
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QAbstractItemView, QComboBox, QDockWidget, QFormLayout, QHBoxLayout,
                                 QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget,
                                 QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from .i18n import tr
from .llm import BACKENDS, DEFAULT_MODELS

# Qt5/Qt6: voll qualifizierte Enums mit Fallback
_FILTER = getattr(QgsMapLayerProxyModel, "Filter", QgsMapLayerProxyModel)
_EDIT = getattr(QAbstractItemView, "EditTrigger", QAbstractItemView)
_SELB = getattr(QAbstractItemView, "SelectionBehavior", QAbstractItemView)
_SELM = getattr(QAbstractItemView, "SelectionMode", QAbstractItemView)
_RESIZE = getattr(QHeaderView, "ResizeMode", QHeaderView)
_DOCK_AREA = getattr(Qt, "DockWidgetArea", Qt)

SETTINGS_PREFIX = "ki_assistent/"


class AssistantDock(QDockWidget):
    """Chat oben, Plan-Tabelle in der Mitte, Knöpfe und Einstellungen unten."""

    def __init__(self, parent=None):
        super().__init__(tr("KI-Assistent"), parent)
        self.setObjectName("KiAssistentDock")
        self.setMinimumWidth(480)
        self.setAllowedAreas(_DOCK_AREA.LeftDockWidgetArea | _DOCK_AREA.RightDockWidgetArea)
        body = QWidget(self)
        lay = QVBoxLayout(body)

        self.chat = QTextBrowser(body)
        self.chat.setOpenExternalLinks(False)
        lay.addWidget(self.chat, 3)

        row = QHBoxLayout()
        self.input = QLineEdit(body)
        self.input.setPlaceholderText(tr("Frage oder Auftrag eingeben …"))
        self.send_btn = QPushButton(tr("Senden"), body)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        lay.addLayout(row)

        self.table = QTableWidget(0, 5, body)
        self.table.setHorizontalHeaderLabels([tr("Nr."), tr("Beschreibung"), tr("Parameter"),
                                              tr("Status"), tr("Objekte")])
        self.table.setEditTriggers(_EDIT.NoEditTriggers)
        self.table.setSelectionBehavior(_SELB.SelectRows)
        self.table.setSelectionMode(_SELM.SingleSelection)
        header = self.table.horizontalHeader()
        for col in (0, 3, 4):
            header.setSectionResizeMode(col, _RESIZE.ResizeToContents)
        header.setSectionResizeMode(1, _RESIZE.Stretch)
        header.setSectionResizeMode(2, _RESIZE.Interactive)
        self.table.setColumnWidth(2, 90)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setToolTip(tr("Doppelklick auf eine Zeile zoomt auf das Ergebnis."))
        lay.addWidget(self.table, 2)

        btns = QHBoxLayout()
        self.run_btn = QPushButton(tr("Plan ausführen"), body)
        self.discard_btn = QPushButton(tr("Plan verwerfen"), body)
        self.export_btn = QPushButton(tr("Ergebnis exportieren …"), body)
        self.log_btn = QPushButton(tr("Protokoll exportieren …"), body)
        for btn in (self.run_btn, self.discard_btn, self.export_btn, self.log_btn):
            btns.addWidget(btn)
        lay.addLayout(btns)

        box = QgsCollapsibleGroupBox(tr("Einstellungen"), body)
        form = QFormLayout(box)
        self.backend = QComboBox(box)
        self.backend.addItems(list(BACKENDS))
        self.model = QLineEdit(box)
        self.url = QLineEdit(box)
        self.context_layer = QgsMapLayerComboBox(box)
        self.context_layer.setFilters(_FILTER.VectorLayer)
        self.context_layer.setAllowEmptyLayer(True)
        self.context_layer.setLayer(None)
        form.addRow(QLabel(tr("KI-Backend:")), self.backend)
        form.addRow(QLabel(tr("Modell:")), self.model)
        form.addRow(QLabel(tr("Server-URL (Ollama):")), self.url)
        form.addRow(QLabel(tr("Kontext-Layer (optional):")), self.context_layer)
        box.setCollapsed(True)
        lay.addWidget(box)

        self.setWidget(body)
        self.load_settings()
        self.backend.currentTextChanged.connect(self._backend_changed)
        self.set_plan_buttons(False)

    # -- Einstellungen ----------------------------------------------------
    def load_settings(self):
        s = QgsSettings()
        backend = s.value(SETTINGS_PREFIX + "backend", "mock")
        idx = self.backend.findText(str(backend))
        self.backend.setCurrentIndex(max(idx, 0))
        self.model.setText(str(s.value(SETTINGS_PREFIX + "model", DEFAULT_MODELS.get(str(backend), ""))))
        self.url.setText(str(s.value(SETTINGS_PREFIX + "url", "http://localhost:11434")))

    def save_settings(self):
        s = QgsSettings()
        s.setValue(SETTINGS_PREFIX + "backend", self.backend.currentText())
        s.setValue(SETTINGS_PREFIX + "model", self.model.text().strip())
        s.setValue(SETTINGS_PREFIX + "url", self.url.text().strip())

    def _backend_changed(self, name):
        self.model.setText(DEFAULT_MODELS.get(name, ""))
        self.url.setEnabled(name == "ollama")

    # -- Anzeige ------------------------------------------------------------
    def set_plan_buttons(self, has_plan):
        self.run_btn.setEnabled(has_plan)
        self.discard_btn.setEnabled(has_plan)

    def add_message(self, who, text):
        safe = (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\n", "<br>"))
        color = "#1F3864" if who == tr("Du") else "#2E7D5B"
        self.chat.append('<p><b style="color:{0}">{1}:</b> {2}</p>'.format(color, who, safe))

    def show_steps(self, steps):
        self.table.setRowCount(0)
        for step in steps:
            r = self.table.rowCount()
            self.table.insertRow(r)
            params = ", ".join("{0}={1}".format(k, v) for k, v in step["params"].items())
            values = [str(step["index"]), step["explanation"], params, tr("geplant"), ""]
            for c, val in enumerate(values):
                item = QTableWidgetItem(val)
                item.setToolTip(val)
                self.table.setItem(r, c, item)

    def set_step_status(self, index, status, features=""):
        row = index - 1
        if 0 <= row < self.table.rowCount():
            self.table.setItem(row, 3, QTableWidgetItem(status))
            self.table.setItem(row, 4, QTableWidgetItem(str(features)))

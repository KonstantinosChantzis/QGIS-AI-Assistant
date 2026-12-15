# -*- coding: utf-8 -*-
"""QGIS-Plugin KI-Assistent: Chat-Panel, Plan mit Bestätigung, Ausführung über Processing."""

import json
import os

from qgis.core import (Qgis, QgsBlockingNetworkRequest, QgsCategorizedSymbolRenderer,
                       QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProcessingException, QgsProject,
                       QgsRectangle, QgsRendererCategory, QgsSettings, QgsSymbol, QgsVectorFileWriter,
                       QgsVectorLayer, QgsWkbTypes)
from qgis.PyQt.QtCore import QByteArray, Qt, QUrl
from qgis.PyQt.QtGui import QColor, QCursor, QIcon
from qgis.PyQt.QtNetwork import QNetworkRequest
from qgis.PyQt.QtWidgets import QAction, QApplication, QFileDialog, QMessageBox

from . import core
from .dialog import AssistantDock
from .i18n import set_language, tr, tr_lang
from .llm import KEY_VARS, LLMError, create_llm

PLUGIN = "ki_assistent"
OUTPUT_PROP = PLUGIN + "/output"
PALETTE = ["#1F77B4", "#FF7F0E", "#2CA02C", "#D62728", "#9467BD", "#8C564B", "#E377C2", "#7F7F7F",
           "#BCBD22", "#17BECF", "#393B79", "#637939"]

# Qt5/Qt6: voll qualifizierte Enums mit Fallback
_MSG = getattr(QMessageBox, "StandardButton", QMessageBox)
_WRITER_ERR = getattr(QgsVectorFileWriter, "WriterError", QgsVectorFileWriter)
_NET_ERR = getattr(QgsBlockingNetworkRequest, "ErrorCode", QgsBlockingNetworkRequest)
_CURSOR = getattr(Qt, "CursorShape", Qt)
_DOCK_AREA = getattr(Qt, "DockWidgetArea", Qt)
_GEOM = getattr(Qgis, "GeometryType", None) or getattr(QgsWkbTypes, "GeometryType", QgsWkbTypes)
_MSG_LEVEL = getattr(Qgis, "MessageLevel", Qgis)
_HEADER = getattr(QNetworkRequest, "KnownHeaders", QNetworkRequest)


def _geom_const(new_name, old_name):
    return getattr(_GEOM, new_name) if hasattr(_GEOM, new_name) else getattr(_GEOM, old_name)


_GEOM_NAMES = ((_geom_const("Point", "PointGeometry"), "point"),
               (_geom_const("Line", "LineGeometry"), "line"),
               (_geom_const("Polygon", "PolygonGeometry"), "polygon"))


def geometry_name(layer):
    """Geometrietyp als Text: point / line / polygon / none."""
    gtype = layer.geometryType()
    for const, name in _GEOM_NAMES:
        if gtype == const:
            return name
    return "none"


def qgis_transport(url, headers, payload):
    """HTTP-POST über QGIS (Proxy-Einstellungen von QGIS gelten). Gibt JSON als dict zurück."""
    request = QNetworkRequest(QUrl(url))
    for key, value in headers.items():
        if key.lower() == "content-type":
            request.setHeader(_HEADER.ContentTypeHeader, value)
        else:
            request.setRawHeader(key.encode("utf-8"), value.encode("utf-8"))
    blocking = QgsBlockingNetworkRequest()
    err = blocking.post(request, QByteArray(json.dumps(payload).encode("utf-8")))
    if err != _NET_ERR.NoError:
        raise LLMError(blocking.errorMessage())
    content = bytes(blocking.reply().content()).decode("utf-8")
    try:
        return json.loads(content)
    except ValueError as exc:
        raise LLMError(str(exc)) from exc


class KiAssistentPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dock = None
        self.agent = None
        self.plan = None
        self.outputs = []
        self.last_layers = []
        self.log = core.ToolLog()
        set_language(QgsSettings().value("locale/userLocale", "en"))

    # -- Plugin-Rahmen ----------------------------------------------------
    def initGui(self):
        icon = QIcon(os.path.join(os.path.dirname(__file__), "icon.png"))
        self.action = QAction(icon, tr("KI-Assistent"), self.iface.mainWindow())
        self.action.setCheckable(True)
        self.action.triggered.connect(self.toggle)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu(tr("KI-Assistent"), self.action)

    def unload(self):
        self.iface.removePluginVectorMenu(tr("KI-Assistent"), self.action)
        self.iface.removeToolBarIcon(self.action)
        if self.dock is not None:
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None

    def toggle(self, checked=True):
        if self.dock is None:
            self.dock = AssistantDock(self.iface.mainWindow())
            self.dock.send_btn.clicked.connect(self.ask)
            self.dock.input.returnPressed.connect(self.ask)
            self.dock.run_btn.clicked.connect(self.run_plan)
            self.dock.discard_btn.clicked.connect(self.discard_plan)
            self.dock.export_btn.clicked.connect(self.export_result)
            self.dock.log_btn.clicked.connect(self.export_log)
            self.dock.table.cellDoubleClicked.connect(self.zoom_to_row)
            self.dock.visibilityChanged.connect(self.action.setChecked)
            self._exclude_outputs()
            QgsProject.instance().layersAdded.connect(self._exclude_outputs)
            self.iface.addDockWidget(_DOCK_AREA.RightDockWidgetArea, self.dock)
        self.dock.setVisible(bool(checked))

    # -- Kontext ----------------------------------------------------------
    def _exclude_outputs(self, *args):
        if self.dock is None:
            return
        own = [lyr for lyr in QgsProject.instance().mapLayers().values() if lyr.customProperty(OUTPUT_PROP)]
        self.dock.context_layer.setExceptedLayerList(own)

    def project_layers(self):
        """Vektorlayer des Projekts (ohne eigene Ergebnislayer) als einfache Dicts für core.py."""
        out = []
        ctx = self.dock.context_layer.currentLayer() if self.dock else None
        for lyr in QgsProject.instance().mapLayers().values():
            if not isinstance(lyr, QgsVectorLayer) or lyr.customProperty(OUTPUT_PROP):
                continue
            geom = geometry_name(lyr)
            if geom == "none":
                continue
            item = {"name": lyr.name(), "geometry": geom, "fields": [f.name() for f in lyr.fields()],
                    "features": lyr.featureCount()}
            if ctx is not None and lyr.id() == ctx.id():
                out.insert(0, item)
            else:
                out.append(item)
        return out

    def find_layer(self, name):
        for lyr in QgsProject.instance().mapLayersByName(name):
            if not lyr.customProperty(OUTPUT_PROP):
                return lyr
        return None

    # -- Chat ---------------------------------------------------------------
    def ask(self):
        question = self.dock.input.text().strip()
        if not question:
            self.dock.add_message(tr("Assistent"), tr("Bitte zuerst eine Frage eingeben."))
            return
        self.dock.save_settings()
        self.dock.add_message(tr("Du"), question)
        self.dock.input.clear()
        backend = self.dock.backend.currentText()
        lang = core.detect_language(question)
        try:
            llm = create_llm(backend, qgis_transport, self.dock.model.text().strip(), self.dock.url.text().strip())
        except LLMError as exc:
            msg = str(exc)
            if msg.startswith("missing_key:"):
                msg = tr_lang("Für „{backend}“ fehlt die Umgebungsvariable {var}.", lang,
                              backend=backend, var=KEY_VARS.get(backend, ""))
            self.dock.add_message(tr("Assistent"), msg)
            return
        self.agent = core.Agent(llm, self.log)
        QApplication.setOverrideCursor(QCursor(_CURSOR.WaitCursor))
        try:
            result = self.agent.plan(question, self.project_layers())
        except LLMError as exc:
            result = {"language": lang, "steps": [], "errors": [str(exc)],
                      "message": tr_lang("Verbindung zum KI-Backend fehlgeschlagen: {msg}", lang, msg=str(exc))}
        finally:
            QApplication.restoreOverrideCursor()
        self.plan = result if result["steps"] else None
        self.last_layers = []
        self.dock.add_message(tr("Assistent"), result["message"])
        self.dock.show_steps(result["steps"])
        self.dock.set_plan_buttons(self.plan is not None)

    def discard_plan(self):
        if self.plan:
            for step in self.plan["steps"]:
                self.agent.record_execution(step, confirmed=False, feature_count=0)
        self.plan = None
        self.dock.show_steps([])
        self.dock.set_plan_buttons(False)
        self.dock.add_message(tr("Assistent"), tr("Plan verworfen."))

    # -- Ausführung ---------------------------------------------------------
    def run_plan(self):
        if not self.plan:
            return
        steps = self.plan["steps"]
        answer = QMessageBox.question(
            self.iface.mainWindow(), tr("Bestätigung"),
            tr("Wirklich ausführen? Es werden {n} Processing-Algorithmen gestartet. "
               "Die Quelldaten bleiben unverändert, Ergebnisse kommen als temporäre Layer.", n=len(steps)),
            _MSG.Yes | _MSG.No, _MSG.No)
        if answer != _MSG.Yes:
            return
        self.execute(steps, self.plan["language"])

    def execute(self, steps, lang):
        """Führt geprüfte Schritte aus (wird erst nach der Bestätigung aufgerufen)."""
        import processing
        step_layers = []
        results = []
        for step in steps:
            params = core.processing_params(step)
            for key, value in list(params.items()):
                if isinstance(value, str) and value.startswith("@"):
                    params[key] = step_layers[int(value[1:]) - 1]
                elif key in ("INPUT", "INTERSECT", "OVERLAY", "POLYGONS", "POINTS"):
                    params[key] = self.find_layer(value)
                elif key == "TARGET_CRS":
                    params[key] = QgsCoordinateReferenceSystem(value)
            try:
                res = processing.run(step["alg"], params)
            except QgsProcessingException as exc:
                self.agent.record_execution(step, confirmed=True, feature_count=0, error=str(exc))
                self.dock.set_step_status(step["index"], tr("Fehler"))
                self.dock.add_message(tr("Assistent"),
                                      tr_lang("Schritt {i} fehlgeschlagen: {msg}", lang, i=step["index"], msg=exc))
                break
            layer = res["OUTPUT"]
            if not isinstance(layer, QgsVectorLayer):
                layer = QgsVectorLayer(str(layer), "", "ogr")
            layer.setName("{0} {1}: {2}".format(tr("KI-Assistent"), step["index"], step["tool"]))
            layer.setCustomProperty(OUTPUT_PROP, True)
            self.style_layer(layer)
            QgsProject.instance().addMapLayer(layer)
            step_layers.append(layer)
            self.outputs.append(layer)
            count = layer.featureCount()
            self.agent.record_execution(step, confirmed=True, feature_count=count)
            self.dock.set_step_status(step["index"], tr("fertig"), count)
            results.append({"features": count, "layer": layer.name(), "values": self.values_of(layer)})
        self.last_layers = step_layers
        if results:
            self.dock.add_message(tr("Assistent"), core.summarize(steps, results, lang))
        self.plan = None
        self.dock.set_plan_buttons(False)
        self._exclude_outputs()

    @staticmethod
    def values_of(layer):
        """Bei Zählergebnissen: Name und Anzahl je Fläche (absteigend)."""
        idx = layer.fields().indexOf("NUMPOINTS")
        if idx < 0:
            return []
        label_idx = next((i for i, f in enumerate(layer.fields()) if f.typeName().lower() in ("string", "text")
                          and i != idx), 0)
        rows = [(str(f.attributes()[label_idx]), int(f.attributes()[idx] or 0)) for f in layer.getFeatures()]
        return sorted(rows, key=lambda r: -r[1])

    @staticmethod
    def style_layer(layer):
        """Kategorisierte Darstellung nach dem ersten Feld mit 2–12 Werten (z. B. NUMPOINTS, nutzung)."""
        names = [f.name() for f in layer.fields()]
        if "NUMPOINTS" in names:
            names.remove("NUMPOINTS")
            names.insert(0, "NUMPOINTS")
        for name in names:
            values = sorted({f[name] for f in layer.getFeatures()}, key=lambda v: str(v))
            if 2 <= len(values) <= 12:
                cats = []
                for i, val in enumerate(values):
                    sym = QgsSymbol.defaultSymbol(layer.geometryType())
                    sym.setColor(QColor(PALETTE[i % len(PALETTE)]))
                    cats.append(QgsRendererCategory(val, sym, str(val)))
                layer.setRenderer(QgsCategorizedSymbolRenderer(name, cats))
                return name
        return ""

    # -- Tabelle, Export --------------------------------------------------
    def zoom_to_row(self, row, _col=0):
        if row >= len(self.last_layers):
            return
        layer = self.last_layers[row]
        canvas = self.iface.mapCanvas()
        xform = QgsCoordinateTransform(layer.crs(), canvas.mapSettings().destinationCrs(), QgsProject.instance())
        rect = xform.transformBoundingBox(layer.extent())
        cx, cy = rect.center().x(), rect.center().y()
        half_w, half_h = max(rect.width(), 100.0) / 2.0, max(rect.height(), 100.0) / 2.0
        canvas.setExtent(QgsRectangle(cx - half_w, cy - half_h, cx + half_w, cy + half_h))
        canvas.refresh()

    def export_result(self):
        layer = self.outputs[-1] if self.outputs else None
        if layer is None:
            self.iface.messageBar().pushMessage(tr("KI-Assistent"), tr("Kein Ergebnislayer vorhanden."),
                                                level=_MSG_LEVEL.Warning)
            return
        path, _ = QFileDialog.getSaveFileName(self.dock, tr("Ergebnis exportieren"), "", tr("GeoPackage (*.gpkg)"))
        if not path:
            return
        ok, msg = write_gpkg(layer, path)
        text = tr("Ergebnis gespeichert: {path}", path=path) if ok else tr("Export fehlgeschlagen: {msg}", msg=msg)
        self.iface.messageBar().pushMessage(tr("KI-Assistent"), text,
                                            level=_MSG_LEVEL.Success if ok else _MSG_LEVEL.Critical)

    def export_log(self):
        path, _ = QFileDialog.getSaveFileName(self.dock, tr("Protokoll exportieren"), "", tr("JSON (*.json)"))
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.log.to_json())
        self.iface.messageBar().pushMessage(tr("KI-Assistent"), tr("Protokoll gespeichert: {path}", path=path),
                                            level=_MSG_LEVEL.Success)


def write_gpkg(layer, path):
    """Layer als GeoPackage speichern (writeAsVectorFormatV3)."""
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GPKG"
    options.layerName = layer.name().replace(":", "")
    res = QgsVectorFileWriter.writeAsVectorFormatV3(layer, path, QgsProject.instance().transformContext(), options)
    return res[0] == _WRITER_ERR.NoError, res[1]

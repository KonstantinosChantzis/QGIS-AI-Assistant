# -*- coding: utf-8 -*-
"""Test des Plugins in echtem QGIS (headless) mit den Testdaten und dem Backend "mock".

Start (Linux, QGIS installiert):  QT_QPA_PLATFORM=offscreen python3 tests/qgis_integration_run.py
Schreibt examples/beispielausgaben.json, examples/protokoll_beispiel.json und die Panel-Bilder in images/.
"""

import json
import os
import sys

from qgis.core import QgsApplication, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapCanvas, QgsMessageBar
from qgis.PyQt.QtWidgets import QMainWindow, QMessageBox

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
GPKG = os.path.join(REPO, "testdata", "ki_assistent_testdaten.gpkg")
_MSG = getattr(QMessageBox, "StandardButton", QMessageBox)

QUESTIONS = [
    "Erzeuge einen Puffer von 10 m um die Wasserleitungen und zeige die Gebäude, die darin liegen.",
    "How many hydrants are in each district?",
    "Zeige alle Wasserleitungen aus Grauguss mit Baujahr vor 1960.",
    "Dissolve the buildings by nutzung.",
    "Lösche alle Gebäude.",
    "Buffer the pipes by 50 km.",
]


class FakeIface:
    """Einfacher iface-Ersatz für den Test ohne QGIS-Oberfläche."""

    def __init__(self):
        self.win = QMainWindow()
        self.canvas = QgsMapCanvas(self.win)
        self.win.setCentralWidget(self.canvas)
        self.bar = QgsMessageBar(self.win)

    def mainWindow(self):  # noqa: N802
        return self.win

    def mapCanvas(self):  # noqa: N802
        return self.canvas

    def messageBar(self):  # noqa: N802
        return self.bar

    def addToolBarIcon(self, action):  # noqa: N802
        self.win.addAction(action)

    def removeToolBarIcon(self, action):  # noqa: N802
        self.win.removeAction(action)

    def addPluginToVectorMenu(self, name, action):  # noqa: N802
        self.menu = (name, action)

    def removePluginVectorMenu(self, name, action):  # noqa: N802
        self.menu = None

    def addDockWidget(self, area, dock):  # noqa: N802
        self.win.addDockWidget(area, dock)

    def removeDockWidget(self, dock):  # noqa: N802
        self.win.removeDockWidget(dock)


def main():
    QgsApplication.setPrefixPath("/usr", True)
    app = QgsApplication([], True)
    app.initQgis()
    sys.path.append("/usr/share/qgis/python/plugins")
    from processing.core.Processing import Processing
    Processing.initialize()

    for name in ("Stadtteile", "Wasserleitungen", "Hydranten", "Gebäude"):
        lyr = QgsVectorLayer("{0}|layername={1}".format(GPKG, name), name, "ogr")
        assert lyr.isValid(), name
        QgsProject.instance().addMapLayer(lyr)

    import ki_assistent
    from ki_assistent import i18n
    iface = FakeIface()
    plugin = ki_assistent.classFactory(iface)
    plugin.initGui()
    plugin.toggle(True)
    dock = plugin.dock
    dock.backend.setCurrentText("mock")
    QMessageBox.question = staticmethod(lambda *args: _MSG.Yes)  # Bestätigung im Test automatisch

    out = []
    for n, question in enumerate(QUESTIONS, start=1):
        # Oberfläche in der Sprache der Frage neu aufbauen (wie QGIS auf Deutsch bzw. Englisch)
        iface.removeDockWidget(plugin.dock)
        plugin.dock.deleteLater()
        plugin.dock = None
        i18n.set_language("de" if n % 2 else "en")
        plugin.toggle(True)
        dock = plugin.dock
        dock.backend.setCurrentText("mock")
        dock.input.setText(question)
        plugin.ask()
        plan = plugin.plan
        entry = {"question": question, "language": plugin.log.entries[-1]["language"],
                 "valid": plan is not None, "errors": plugin.log.entries[-1].get("errors", []),
                 "steps": [{"tool": s["tool"], "alg": s["alg"], "params": s["params"],
                            "explanation": s["explanation"]} for s in (plan or {}).get("steps", [])]}
        if plan is not None:
            plugin.run_plan()
            entry["results"] = [{"layer": lyr.name(), "features": lyr.featureCount(),
                                 "values": plugin.values_of(lyr)} for lyr in plugin.last_layers]
        entry["chat"] = dock.chat.toPlainText().split("\n")[-6:]
        out.append(entry)
        dock.resize(560, 820)
        iface.win.resize(1100, 820)
        app.processEvents()
        shots = {1: "02_chat_panel_de.png", 2: "03_chat_panel_en.png", 5: "04_abgewiesen.png"}
        if n in shots:
            dock.grab().save(os.path.join(REPO, "images", shots[n]))

    # Ergebnis exportieren (letzter Ergebnislayer) und Zoom testen
    from ki_assistent.ki_assistent import write_gpkg
    tmp = os.path.join(REPO, "examples", "_export_test.gpkg")
    ok, _ = write_gpkg(plugin.outputs[0], tmp)
    assert ok and os.path.exists(tmp)
    os.remove(tmp)
    plugin.last_layers = [plugin.outputs[1]]
    plugin.zoom_to_row(0)
    ext = iface.canvas.extent()
    assert ext.width() >= 99 and ext.height() >= 99

    with open(os.path.join(REPO, "examples", "beispielausgaben.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(REPO, "examples", "protokoll_beispiel.json"), "w", encoding="utf-8") as fh:
        fh.write(plugin.log.to_json())
    print(json.dumps([{k: e[k] for k in ("question", "valid", "errors")} | {"results": e.get("results")}
                      for e in out], ensure_ascii=False, indent=1))
    plugin.unload()
    app.exitQgis()


if __name__ == "__main__":
    main()

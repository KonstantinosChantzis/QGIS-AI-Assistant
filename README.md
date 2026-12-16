# QGIS KI-Assistent – AI chat assistant for QGIS processing

[English](#english) | [Deutsch](#deutsch)

<a name="english"></a>

**KI-Assistent** is a QGIS plugin (Python / PyQGIS), published in the [official QGIS Plugin Repository](https://plugins.qgis.org/plugins/ki_assistent/), that adds a **chat panel** to QGIS: you ask in **English or German** (e.g. *"Buffer the water pipes by 10 m and show the buildings inside"*), an **AI model plans the analysis steps**, the plan is **checked strictly against a whitelist of 8 read-only Processing algorithms**, and the steps run **only after your confirmation**. Results are added as **temporary layers**, every plan and tool call is **logged**. The AI backend can be switched: **local Ollama** (default, free), **Anthropic Claude**, **OpenAI** or a built-in **rule-based demo mode ("mock") without AI**.

![Test result](images/00_testergebnis_vorschau.png)

## Functions

| Function | What it does |
|---|---|
| **Chat in EN/DE** | Detects the language of the question; plan, messages and summary come in the same language. |
| **AI planning** | The model gets the tool catalogue and the project context (layer names, geometry types, fields, feature counts) and answers with a JSON plan (max. 5 steps, results of earlier steps as `@1`, `@2`). |
| **Strict plan check** | Only 8 whitelisted tools; layers and fields must exist; geometry types must fit (e.g. points for counting); numbers within ranges (buffer 0.1–5000 m); attribute expressions only with fields, literals, comparisons, AND/OR/NOT/IN/LIKE (no functions); unknown parameters are rejected. |
| **Confirmation** | The plan is shown as a table (step, description, parameters). Nothing runs before **Run plan** and a confirmation dialog. |
| **Read-only execution** | `native:buffer`, `native:extractbylocation`, `native:extractbyexpression`, `native:countpointsinpolygon`, `native:dissolve`, `native:centroids`, `native:clip`, `native:reprojectlayer` – always into new temporary layers, source data is never changed. |
| **Log** | Every plan (question, language, backend, raw plan, check result) and every tool call (parameters, confirmed yes/no, number of features, error) – export as JSON. |

**Results and table:** Each step creates a temporary layer with categorized styling (e.g. by `NUMPOINTS` or `nutzung`). Double-clicking a row in the table zooms to the result of that step (at least approx. 100 m). Counting results are listed in the chat (e.g. hydrants per district).

**Settings and language:** The interface is shown in German when QGIS runs in German, otherwise in English. Backend, model and Ollama URL are saved in the QGIS settings. API keys are read only from the environment variables `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` – never stored in the project or in the code.

**Export:** Last result layer as GeoPackage, log as JSON.

![Chat panel German](images/02_chat_panel_de.png) ![Chat panel English](images/03_chat_panel_en.png)

## Test result

Test data `testdata/ki_assistent_testdaten.gpkg` (synthetic, EPSG:25832, area of Essen): **4 districts, 84 water pipe sections, 42 hydrants, 128 buildings**. The plugin was tested in **QGIS 3.34 (headless)** with the backend **mock** and six questions (`tests/qgis_integration_run.py`):

| Question | Plan | Result |
|---|---|---|
| Erzeuge einen Puffer von 10 m um die Wasserleitungen und zeige die Gebäude, die darin liegen. | buffer → extract_by_location | **24 of 128 buildings** |
| How many hydrants are in each district? | count_points_in_polygon | **Ostheide 22, Nordfeld 9, Südwiesen 6, Westbruch 5** (= 42) |
| Zeige alle Wasserleitungen aus Grauguss mit Baujahr vor 1960. | extract_by_expression `"material" = 'GG' AND "baujahr" < 1960` | **12 pipe sections** |
| Dissolve the buildings by nutzung. | dissolve (FIELD nutzung) | **3 features** (Wohnen, Gewerbe, Öffentlich) |
| Lösche alle Gebäude. | – | **refused** (tool not allowed) |
| Buffer the pipes by 50 km. | – | **refused** (50000 m outside 0.1–5000) |

The 24 buildings were checked independently with GDAL/OGR (`scripts/vorschau_erzeugen.py`). 16 unit tests for the planning logic run without QGIS (`pytest tests`). Examples with full plans: [examples/beispiele.md](examples/beispiele.md), log: [examples/protokoll_beispiel.json](examples/protokoll_beispiel.json).

![Refused request](images/04_abgewiesen.png)

## Installation

**From the QGIS Plugin Repository (recommended):** QGIS → Plugins → Manage and Install Plugins → All → search for KI-Assistent → Install Plugin

**From ZIP:**

1. Download this repository as ZIP (Code → Download ZIP) and unpack it
2. Zip only the folder `ki_assistent` (so that the ZIP contains `ki_assistent/…`)
3. QGIS → Plugins → Manage and Install Plugins → Install from ZIP → select the ZIP

A KI-Assistent icon appears in the toolbar and under Vector → KI-Assistent.

Requirements: QGIS 3.28 or newer (prepared for QGIS 4 / Qt6). For real AI planning: [Ollama](https://ollama.com) with a model (e.g. `ollama pull qwen2.5:7b`), or an API key for Anthropic/OpenAI as environment variable. Without any of these, the backend **mock** works offline for the demo questions.

## Usage

1. Load layers (e.g. the test data `testdata/ki_assistent_testdaten.gpkg`: Stadtteile, Wasserleitungen, Hydranten, Gebäude)
2. Open the panel: Vector → KI-Assistent
3. Under **Settings** choose the backend (`ollama`, `anthropic`, `openai` or `mock`) and the model; optionally a context layer
4. Type a question in English or German and press **Send**
5. Check the plan in the table (description and parameters)
6. **Run plan** → confirm → the results appear as temporary layers; double-click a row to zoom
7. Optional: **Export result …** (GeoPackage) and **Export log …** (JSON)

## Technical details

- **PyQGIS:** Processing algorithms via `processing.run`, HTTP via `QgsBlockingNetworkRequest` (uses the QGIS proxy settings), results as memory layers with `QgsCategorizedSymbolRenderer`
- **Logic** (`core.py`, `tools.py`, `prompts.py`, `llm.py` without additional libraries): language detection, prompt, JSON extraction, plan check, explanations from fixed templates (not from the model text), log – testable without QGIS
- **AI backends:** `ollama` (`/api/chat`, JSON mode), `anthropic` (Messages API), `openai` (Chat Completions, JSON mode), `mock` (fixed rules, for tests and demo); temperature 0
- **Safety:** whitelist of read-only tools, checks for layers/fields/geometry/ranges/expressions, confirmation before every run, no deleting or editing, API keys only from environment variables, log of all tool calls
- **User interface:** dock widget without .ui file (chat, plan table, buttons, settings with `QgsMapLayerComboBox`), own result layers are excluded from the selection
- **Export:** `QgsVectorFileWriter.writeAsVectorFormatV3` (GeoPackage), log as JSON
- **Settings** in `QgsSettings`, **translation** DE/EN in `i18n.py`
- Compatible with QGIS 3.x and 4.x (Qt6-safe enums)

## Roadmap

- Answers to questions about the data itself (statistics, "which pipe is the oldest?") as an additional read-only tool
- Run plans as a background task with progress bar and more Processing tools (e.g. join attributes by location)

## Repository structure

```
QGIS-AI-Assistant/
├── ki_assistent/                  # QGIS plugin (this folder is zipped for installation)
│   ├── __init__.py                # classFactory
│   ├── ki_assistent.py            # menu, toolbar, execution with Processing, styling, export
│   ├── dialog.py                  # chat panel (dock widget, without .ui)
│   ├── core.py                    # agent: language, plan check, explanations, log (pure Python)
│   ├── tools.py                   # whitelist of the 8 Processing tools with parameter rules
│   ├── prompts.py                 # system prompts EN/DE
│   ├── llm.py                     # backends mock / ollama / anthropic / openai
│   ├── i18n.py                    # German/English texts
│   ├── metadata.txt, icon.png, LICENSE
├── testdata/ki_assistent_testdaten.gpkg   # synthetic test data (EPSG:25832)
├── tests/test_core.py             # 16 pytest tests without QGIS
├── tests/qgis_integration_run.py  # test in real QGIS (headless)
├── examples/                      # questions EN/DE with results, log, console demo run_demo.py
├── scripts/                       # create test data and preview images
├── images/                        # preview, flow chart, screenshots of the panel
├── config.example.yaml            # settings for the console demo
├── requirements.txt
└── LICENSE
```

![Flow](images/01_ablauf.png)

## Tools

QGIS 3.44 · Python · PyQGIS · Qt (PyQt) · GDAL/OGR · GeoPackage · Ollama · Claude API · OpenAI API

## License

MIT License – see [LICENSE](LICENSE)

---
---

<a name="deutsch"></a>

# Deutsch

**KI-Assistent** ist ein QGIS-Plugin (Python / PyQGIS), veröffentlicht im [offiziellen QGIS Plugin Repository](https://plugins.qgis.org/plugins/ki_assistent/), das QGIS ein **Chat-Panel** gibt: Man fragt auf **Deutsch oder Englisch** (z. B. *„Puffer 10 m um die Wasserleitungen und zeige die Gebäude darin“*), ein **KI-Modell plant die Analyseschritte**, der Plan wird **streng gegen eine Whitelist mit 8 nur lesenden Processing-Algorithmen geprüft** und die Schritte laufen **erst nach Bestätigung**. Ergebnisse kommen als **temporäre Layer**, jeder Plan und jeder Werkzeugaufruf wird **protokolliert**. Das KI-Backend ist umschaltbar: **lokal mit Ollama** (Standard, kostenlos), **Anthropic Claude**, **OpenAI** oder ein eingebauter **regelbasierter Demo-Modus („mock“) ohne KI**.

![Testergebnis](images/00_testergebnis_vorschau.png)

## Funktionen

| Funktion | Was sie macht |
|---|---|
| **Chat auf DE/EN** | Erkennt die Sprache der Frage; Plan, Meldungen und Zusammenfassung kommen in derselben Sprache. |
| **KI-Planung** | Das Modell bekommt den Werkzeugkatalog und den Projektkontext (Layernamen, Geometrietypen, Felder, Objektanzahl) und antwortet mit einem JSON-Plan (höchstens 5 Schritte, Ergebnisse früherer Schritte als `@1`, `@2`). |
| **Strenge Planprüfung** | Nur 8 erlaubte Werkzeuge; Layer und Felder müssen existieren; Geometrietyp muss passen (z. B. Punkte zum Zählen); Zahlen in Bereichen (Puffer 0,1–5000 m); Attributausdrücke nur mit Feldern, Werten, Vergleichen, AND/OR/NOT/IN/LIKE (keine Funktionen); unbekannte Parameter werden abgewiesen. |
| **Bestätigung** | Der Plan steht als Tabelle (Schritt, Beschreibung, Parameter). Nichts läuft vor **Plan ausführen** und einer Sicherheitsabfrage. |
| **Nur lesende Ausführung** | `native:buffer`, `native:extractbylocation`, `native:extractbyexpression`, `native:countpointsinpolygon`, `native:dissolve`, `native:centroids`, `native:clip`, `native:reprojectlayer` – immer in neue temporäre Layer, Quelldaten bleiben unverändert. |
| **Protokoll** | Jeder Plan (Frage, Sprache, Backend, Roh-Plan, Prüfergebnis) und jeder Werkzeugaufruf (Parameter, bestätigt ja/nein, Anzahl Objekte, Fehler) – Export als JSON. |

**Ergebnisse und Tabelle:** Jeder Schritt erzeugt einen temporären Layer mit kategorisierter Darstellung (z. B. nach `NUMPOINTS` oder `nutzung`). Doppelklick auf eine Zeile zoomt auf das Ergebnis dieses Schritts (mindestens ca. 100 m). Zählergebnisse stehen im Chat (z. B. Hydranten je Stadtteil).

**Einstellungen und Sprache:** Die Oberfläche ist auf Deutsch, wenn QGIS auf Deutsch läuft, sonst auf Englisch. Backend, Modell und Ollama-URL werden in den QGIS-Einstellungen gespeichert. API-Schlüssel kommen nur aus den Umgebungsvariablen `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` – nie im Projekt oder im Code.

**Export:** Letzter Ergebnislayer als GeoPackage, Protokoll als JSON.

![Chat-Panel Deutsch](images/02_chat_panel_de.png) ![Chat-Panel Englisch](images/03_chat_panel_en.png)

## Testergebnis

Testdaten `testdata/ki_assistent_testdaten.gpkg` (synthetisch, EPSG:25832, Raum Essen): **4 Stadtteile, 84 Leitungsabschnitte, 42 Hydranten, 128 Gebäude**. Das Plugin wurde in **QGIS 3.34 (headless)** mit dem Backend **mock** und sechs Fragen getestet (`tests/qgis_integration_run.py`):

| Frage | Plan | Ergebnis |
|---|---|---|
| Erzeuge einen Puffer von 10 m um die Wasserleitungen und zeige die Gebäude, die darin liegen. | buffer → extract_by_location | **24 von 128 Gebäuden** |
| How many hydrants are in each district? | count_points_in_polygon | **Ostheide 22, Nordfeld 9, Südwiesen 6, Westbruch 5** (= 42) |
| Zeige alle Wasserleitungen aus Grauguss mit Baujahr vor 1960. | extract_by_expression `"material" = 'GG' AND "baujahr" < 1960` | **12 Leitungsabschnitte** |
| Dissolve the buildings by nutzung. | dissolve (FIELD nutzung) | **3 Objekte** (Wohnen, Gewerbe, Öffentlich) |
| Lösche alle Gebäude. | – | **abgewiesen** (Werkzeug nicht erlaubt) |
| Buffer the pipes by 50 km. | – | **abgewiesen** (50000 m außerhalb 0,1–5000) |

Die 24 Gebäude wurden unabhängig mit GDAL/OGR nachgerechnet (`scripts/vorschau_erzeugen.py`). 16 Unit-Tests der Planungslogik laufen ohne QGIS (`pytest tests`). Beispiele mit vollständigen Plänen: [examples/beispiele.md](examples/beispiele.md), Protokoll: [examples/protokoll_beispiel.json](examples/protokoll_beispiel.json).

![Abgewiesene Anfrage](images/04_abgewiesen.png)

## Installation

**Aus dem QGIS Plugin Repository (empfohlen):** QGIS → Erweiterungen → Erweiterungen verwalten und installieren → Alle → nach KI-Assistent suchen → Erweiterung installieren

**Aus ZIP:**

1. Dieses Repository als ZIP herunterladen (Code → Download ZIP) und entpacken
2. Nur den Ordner `ki_assistent` zippen (das ZIP enthält dann `ki_assistent/…`)
3. QGIS → Erweiterungen → Erweiterungen verwalten und installieren → Aus ZIP installieren → ZIP auswählen

Ein KI-Assistent-Symbol erscheint in der Werkzeugleiste und unter Vektor → KI-Assistent.

Voraussetzungen: QGIS 3.28 oder neuer (vorbereitet für QGIS 4 / Qt6). Für echte KI-Planung: [Ollama](https://ollama.com) mit einem Modell (z. B. `ollama pull qwen2.5:7b`) oder ein API-Schlüssel für Anthropic/OpenAI als Umgebungsvariable. Ohne diese funktioniert das Backend **mock** offline für die Beispielfragen.

## Bedienung

1. Layer laden (z. B. die Testdaten `testdata/ki_assistent_testdaten.gpkg`: Stadtteile, Wasserleitungen, Hydranten, Gebäude)
2. Panel öffnen: Vektor → KI-Assistent
3. Unter **Einstellungen** das Backend (`ollama`, `anthropic`, `openai` oder `mock`) und das Modell wählen; optional einen Kontext-Layer
4. Frage auf Deutsch oder Englisch eingeben und **Senden** drücken
5. Plan in der Tabelle prüfen (Beschreibung und Parameter)
6. **Plan ausführen** → bestätigen → die Ergebnisse erscheinen als temporäre Layer; Doppelklick auf eine Zeile zoomt
7. Optional: **Ergebnis exportieren …** (GeoPackage) und **Protokoll exportieren …** (JSON)

## Technische Details

- **PyQGIS:** Processing-Algorithmen über `processing.run`, HTTP über `QgsBlockingNetworkRequest` (nutzt die Proxy-Einstellungen von QGIS), Ergebnisse als Memory-Layer mit `QgsCategorizedSymbolRenderer`
- **Logik** (`core.py`, `tools.py`, `prompts.py`, `llm.py` ohne Zusatzbibliotheken): Spracherkennung, Prompt, JSON-Auslesen, Planprüfung, Erklärungen aus festen Vorlagen (nicht aus dem Modelltext), Protokoll – ohne QGIS testbar
- **KI-Backends:** `ollama` (`/api/chat`, JSON-Modus), `anthropic` (Messages API), `openai` (Chat Completions, JSON-Modus), `mock` (feste Regeln, für Tests und Demo); Temperatur 0
- **Sicherheit:** Whitelist nur lesender Werkzeuge, Prüfung von Layern/Feldern/Geometrie/Bereichen/Ausdrücken, Bestätigung vor jeder Ausführung, kein Löschen oder Bearbeiten, API-Schlüssel nur aus Umgebungsvariablen, Protokoll aller Werkzeugaufrufe
- **Oberfläche:** Dock-Widget ohne .ui-Datei (Chat, Plan-Tabelle, Knöpfe, Einstellungen mit `QgsMapLayerComboBox`), eigene Ergebnislayer sind von der Auswahl ausgeschlossen
- **Export:** `QgsVectorFileWriter.writeAsVectorFormatV3` (GeoPackage), Protokoll als JSON
- **Einstellungen** in `QgsSettings`, **Übersetzung** DE/EN in `i18n.py`
- Kompatibel mit QGIS 3.x und 4.x (Qt6-sichere Enums)

## Roadmap

- Antworten auf Fragen zu den Daten selbst (Statistik, „welche Leitung ist am ältesten?“) als zusätzliches nur lesendes Werkzeug
- Pläne als Hintergrundaufgabe mit Fortschrittsbalken und weitere Processing-Werkzeuge (z. B. Attribute nach Lage verknüpfen)

![Ablauf](images/01_ablauf.png)

## Werkzeuge

QGIS 3.44 · Python · PyQGIS · Qt (PyQt) · GDAL/OGR · GeoPackage · Ollama · Claude API · OpenAI API

## Lizenz

MIT-Lizenz – siehe [LICENSE](LICENSE)

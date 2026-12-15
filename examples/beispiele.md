# Beispiele / Examples

Ergebnis des QGIS-Tests (`tests/qgis_integration_run.py`, QGIS 3.34, Backend `mock`, Testdaten `testdata/ki_assistent_testdaten.gpkg`).
Result of the QGIS test (QGIS 3.34, backend `mock`, test data `testdata/ki_assistent_testdaten.gpkg`).

## 1. Erzeuge einen Puffer von 10 m um die Wasserleitungen und zeige die Gebäude, die darin liegen.

- Sprache / language: `de`
- Plan: `buffer` (native:buffer) – Puffer 10 m um „Wasserleitungen“
  - Parameter: `{"INPUT": "Wasserleitungen", "DISTANCE": 10.0, "DISSOLVE": false}`
- Plan: `extract_by_location` (native:extractbylocation) – Objekte aus „Gebäude“ mit Lagebeziehung „intersects“ zu „Ergebnis Schritt 1“
  - Parameter: `{"INPUT": "Gebäude", "INTERSECT": "@1", "PREDICATE": "intersects"}`
- Ergebnis / result: **KI-Assistent 1: buffer** → 84 Objekte / features
- Ergebnis / result: **KI-Assistent 2: extract_by_location** → 24 Objekte / features

## 2. How many hydrants are in each district?

- Sprache / language: `en`
- Plan: `count_points_in_polygon` (native:countpointsinpolygon) – Count points of “Hydranten” per polygon of “Stadtteile”
  - Parameter: `{"POLYGONS": "Stadtteile", "POINTS": "Hydranten"}`
- Ergebnis / result: **AI Assistant 1: count_points_in_polygon** → 4 Objekte / features – Ostheide: 22, Nordfeld: 9, Südwiesen: 6, Westbruch: 5

## 3. Zeige alle Wasserleitungen aus Grauguss mit Baujahr vor 1960.

- Sprache / language: `de`
- Plan: `extract_by_expression` (native:extractbyexpression) – Objekte aus „Wasserleitungen“ mit "material" = 'GG' AND "baujahr" < 1960
  - Parameter: `{"INPUT": "Wasserleitungen", "EXPRESSION": "\"material\" = 'GG' AND \"baujahr\" < 1960"}`
- Ergebnis / result: **KI-Assistent 1: extract_by_expression** → 12 Objekte / features

## 4. Dissolve the buildings by nutzung.

- Sprache / language: `en`
- Plan: `dissolve` (native:dissolve) – Dissolve “Gebäude” by “nutzung”
  - Parameter: `{"INPUT": "Gebäude", "FIELD": ["nutzung"]}`
- Ergebnis / result: **AI Assistant 1: dissolve** → 3 Objekte / features

## 5. Lösche alle Gebäude.

- Sprache / language: `de`
- **Abgewiesen / refused:** Werkzeug „delete_features“ ist nicht erlaubt (nur lesende Analysen).

## 6. Buffer the pipes by 50 km.

- Sprache / language: `en`
- **Abgewiesen / refused:** DISTANCE = 50000 is outside 0.1–5000.

# -*- coding: utf-8 -*-
"""Whitelist der erlaubten Werkzeuge (QGIS-Processing-Algorithmen).

Nur diese Werkzeuge darf der Agent planen. Alle schreiben ihr Ergebnis in einen
NEUEN temporären Layer – Quelldaten werden nie verändert. Reines Python, ohne QGIS.
"""

POINT, LINE, POLYGON = "point", "line", "polygon"
ANY = (POINT, LINE, POLYGON)

# Räumliche Beziehungen von native:extractbylocation (QGIS-Codes)
PREDICATES = {"intersects": 0, "contains": 1, "disjoint": 2, "equals": 3,
              "touches": 4, "overlaps": 5, "within": 6, "crosses": 7}

# Erlaubte Ziel-Koordinatensysteme
ALLOWED_CRS = ("EPSG:25832", "EPSG:25833", "EPSG:4326", "EPSG:3857", "EPSG:31466")

TOOLS = {
    "buffer": {
        "alg": "native:buffer",
        "params": {
            "INPUT": {"type": "layer", "geom": ANY},
            "DISTANCE": {"type": "number", "min": 0.1, "max": 5000.0},
            "DISSOLVE": {"type": "bool", "default": False},
        },
        "output_geom": POLYGON,
        "de": "Puffer {DISTANCE} m um „{INPUT}“",
        "en": "Buffer {DISTANCE} m around “{INPUT}”",
        "doc": "Buffer around features. DISTANCE in metres (0.1–5000).",
    },
    "extract_by_location": {
        "alg": "native:extractbylocation",
        "params": {
            "INPUT": {"type": "layer", "geom": ANY},
            "INTERSECT": {"type": "layer", "geom": ANY},
            "PREDICATE": {"type": "enum", "choices": PREDICATES, "default": "intersects"},
        },
        "output_geom": "INPUT",
        "de": "Objekte aus „{INPUT}“ mit Lagebeziehung „{PREDICATE}“ zu „{INTERSECT}“",
        "en": "Features of “{INPUT}” that are “{PREDICATE}” “{INTERSECT}”",
        "doc": "Extract features of INPUT by spatial relation to INTERSECT. "
               "PREDICATE: intersects, contains, disjoint, equals, touches, overlaps, within, crosses.",
    },
    "extract_by_expression": {
        "alg": "native:extractbyexpression",
        "params": {
            "INPUT": {"type": "layer", "geom": ANY},
            "EXPRESSION": {"type": "expression", "layer": "INPUT"},
        },
        "output_geom": "INPUT",
        "de": "Objekte aus „{INPUT}“ mit {EXPRESSION}",
        "en": "Features of “{INPUT}” where {EXPRESSION}",
        "doc": "Filter by a simple attribute expression, e.g. \"material\" = 'GG' AND \"baujahr\" < 1970. "
               "Only field names, numbers, 'text', = <> < > <= >=, AND, OR, NOT, IN, LIKE, IS NULL.",
    },
    "count_points_in_polygon": {
        "alg": "native:countpointsinpolygon",
        "params": {
            "POLYGONS": {"type": "layer", "geom": (POLYGON,)},
            "POINTS": {"type": "layer", "geom": (POINT,)},
        },
        "fixed": {"FIELD": "NUMPOINTS"},
        "output_geom": POLYGON,
        "de": "Punkte aus „{POINTS}“ je Fläche in „{POLYGONS}“ zählen",
        "en": "Count points of “{POINTS}” per polygon of “{POLYGONS}”",
        "doc": "Count points (POINTS, point layer) inside each polygon (POLYGONS). Result field NUMPOINTS.",
    },
    "dissolve": {
        "alg": "native:dissolve",
        "params": {
            "INPUT": {"type": "layer", "geom": ANY},
            "FIELD": {"type": "fields", "layer": "INPUT", "default": []},
        },
        "output_geom": "INPUT",
        "de": "„{INPUT}“ zusammenfassen nach {FIELD}",
        "en": "Dissolve “{INPUT}” by {FIELD}",
        "doc": "Dissolve features, optionally grouped by a list of field names (FIELD).",
    },
    "centroids": {
        "alg": "native:centroids",
        "params": {"INPUT": {"type": "layer", "geom": ANY}},
        "output_geom": POINT,
        "de": "Schwerpunkte von „{INPUT}“",
        "en": "Centroids of “{INPUT}”",
        "doc": "Centroid point for each feature.",
    },
    "clip": {
        "alg": "native:clip",
        "params": {
            "INPUT": {"type": "layer", "geom": ANY},
            "OVERLAY": {"type": "layer", "geom": (POLYGON,)},
        },
        "output_geom": "INPUT",
        "de": "„{INPUT}“ zuschneiden auf „{OVERLAY}“",
        "en": "Clip “{INPUT}” to “{OVERLAY}”",
        "doc": "Clip INPUT to the polygons of OVERLAY.",
    },
    "reproject": {
        "alg": "native:reprojectlayer",
        "params": {
            "INPUT": {"type": "layer", "geom": ANY},
            "TARGET_CRS": {"type": "crs"},
        },
        "output_geom": "INPUT",
        "de": "„{INPUT}“ umprojizieren nach {TARGET_CRS}",
        "en": "Reproject “{INPUT}” to {TARGET_CRS}",
        "doc": "Reproject to TARGET_CRS (one of: " + ", ".join(ALLOWED_CRS) + ").",
    },
}

MAX_STEPS = 5


def catalog_text():
    """Werkzeugliste für den Systemprompt (englisch, für alle Modelle verständlich)."""
    lines = []
    for name, tool in TOOLS.items():
        params = ", ".join(tool["params"].keys())
        lines.append("- {0}({1}): {2}".format(name, params, tool["doc"]))
    return "\n".join(lines)

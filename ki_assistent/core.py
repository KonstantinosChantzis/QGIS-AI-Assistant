# -*- coding: utf-8 -*-
"""Planungslogik des KI-Assistenten – reines Python, ohne QGIS testbar.

Ablauf: Frage → Sprache erkennen → Prompt bauen → LLM antwortet mit JSON-Plan →
Plan streng prüfen (Whitelist, Layer, Felder, Wertebereiche, Ausdruck) →
Erklärung je Schritt in der Sprache der Frage → (Bestätigung im Plugin) →
Ausführung im Plugin → Protokoll und Zusammenfassung.
"""

import datetime
import json
import re

from .i18n import tr_lang
from .tools import ALLOWED_CRS, MAX_STEPS, PREDICATES, TOOLS

# ---------------------------------------------------------------------------
# Spracherkennung
# ---------------------------------------------------------------------------
_DE_WORDS = {"der", "die", "das", "und", "oder", "mit", "um", "von", "alle", "zeige", "wie", "viele",
             "je", "pro", "erzeuge", "erstelle", "puffer", "gebäude", "leitungen", "nach", "vor", "aus",
             "im", "in", "sind", "liegen", "welche", "lösche", "wähle", "zähle", "auf", "darin", "einen",
             "eine", "den", "dem", "des", "ist", "fasse", "zusammen", "schwerpunkte", "ich", "bitte"}
_EN_WORDS = {"the", "and", "or", "with", "around", "of", "all", "show", "how", "many", "each", "per",
             "create", "buffer", "buildings", "pipes", "by", "before", "from", "in", "are", "inside",
             "which", "delete", "select", "count", "to", "a", "an", "is", "dissolve", "centroids",
             "please", "within", "older", "than", "made", "find", "district", "districts"}


def detect_language(text):
    """'de' oder 'en' – nach Umlauten und typischen Wörtern."""
    low = str(text or "").lower()
    words = re.findall(r"[a-zäöüß]+", low)
    de = sum(1 for w in words if w in _DE_WORDS) + 2 * len(re.findall(r"[äöüß]", low))
    en = sum(1 for w in words if w in _EN_WORDS)
    return "de" if de > en else "en"


# ---------------------------------------------------------------------------
# Antwort des LLM lesen
# ---------------------------------------------------------------------------
def extract_json(text):
    """Erstes JSON-Objekt aus dem LLM-Text holen (auch aus ```json …```). None, wenn keins da ist."""
    raw = str(text or "")
    start = raw.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(raw)):
        ch = raw[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(raw[start:i + 1])
                except ValueError:
                    return None
                return obj if isinstance(obj, dict) else None
    return None


# ---------------------------------------------------------------------------
# Ausdrucksprüfung (nur einfache Attributfilter)
# ---------------------------------------------------------------------------
_TOKEN_RE = re.compile(
    r"\s*(?:(?P<field>\"[^\"]+\")|(?P<string>'(?:[^']|'')*')|(?P<number>-?\d+(?:\.\d+)?)"
    r"|(?P<op><=|>=|<>|!=|=|<|>|\(|\)|,)|(?P<word>[A-Za-z_]+))"
)
_KEYWORDS = {"AND", "OR", "NOT", "IN", "LIKE", "ILIKE", "IS", "NULL", "TRUE", "FALSE"}


def validate_expression(expr, fields):
    """Gibt (ok, Fehlercode, Detail) zurück. Erlaubt nur Felder, Literale, Vergleiche, AND/OR/NOT."""
    text = str(expr or "").strip()
    if not text or len(text) > 300:
        return False, "expr_invalid", text[:40]
    pos = 0
    used = 0
    while pos < len(text):
        m = _TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            return False, "expr_invalid", text[pos:pos + 15]
        pos = m.end()
        if m.group("field"):
            name = m.group("field")[1:-1]
            if name not in fields:
                return False, "unknown_field", name
            used += 1
        elif m.group("word"):
            if m.group("word").upper() not in _KEYWORDS:
                return False, "expr_word", m.group("word")
    if used == 0:
        return False, "expr_invalid", text[:40]
    return True, "", ""


# ---------------------------------------------------------------------------
# Plan prüfen
# ---------------------------------------------------------------------------
def _layer_index(layers):
    return {lyr["name"]: lyr for lyr in layers}


def _err(lang, code, **kw):
    msgs = {
        "unknown_tool": ("Werkzeug „{tool}“ ist nicht erlaubt (nur lesende Analysen).",
                         "Tool “{tool}” is not allowed (read-only analyses only)."),
        "unknown_param": ("Unbekannter Parameter „{param}“ bei {tool}.",
                          "Unknown parameter “{param}” for {tool}."),
        "missing_param": ("Parameter „{param}“ fehlt bei {tool}.", "Parameter “{param}” is missing for {tool}."),
        "unknown_layer": ("Layer „{value}“ gibt es im Projekt nicht.",
                          "Layer “{value}” does not exist in the project."),
        "bad_geom": ("Layer „{value}“ hat den falschen Geometrietyp für {param}.",
                     "Layer “{value}” has the wrong geometry type for {param}."),
        "bad_step_ref": ("Verweis „{value}“ zeigt auf keinen früheren Schritt.",
                         "Reference “{value}” does not point to an earlier step."),
        "not_number": ("{param} muss eine Zahl sein.", "{param} must be a number."),
        "out_of_range": ("{param} = {value} liegt außerhalb von {lo}–{hi}.",
                         "{param} = {value} is outside {lo}–{hi}."),
        "bad_choice": ("„{value}“ ist kein erlaubter Wert für {param}.",
                       "“{value}” is not an allowed value for {param}."),
        "unknown_field": ("Feld „{value}“ gibt es nicht.", "Field “{value}” does not exist."),
        "expr_invalid": ("Ausdruck nicht erlaubt: {value}", "Expression not allowed: {value}"),
        "expr_word": ("Funktion/Wort „{value}“ ist im Ausdruck nicht erlaubt.",
                      "Function/word “{value}” is not allowed in the expression."),
        "too_many": ("Zu viele Schritte (höchstens {max}).", "Too many steps (at most {max})."),
        "not_understood": ("Ich habe die Anfrage nicht verstanden. Bitte nenne Layer und Werkzeug genauer.",
                           "I did not understand the request. Please name the layer and the tool more precisely."),
        "no_json": ("Die KI hat keinen gültigen Plan geliefert.", "The AI did not return a valid plan."),
    }
    de, en = msgs[code]
    text = de if lang == "de" else en
    return text.format(**kw)


def _check_layer(value, spec, pname, tool, layers, steps_geom, lang, errors):
    """Layername oder Verweis '@N' prüfen; gibt den Geometrietyp zurück."""
    if isinstance(value, str) and value.startswith("@"):
        idx = value[1:]
        if not idx.isdigit() or int(idx) < 1 or int(idx) > len(steps_geom):
            errors.append(_err(lang, "bad_step_ref", value=value))
            return None
        geom = steps_geom[int(idx) - 1]
        fields = None
    else:
        lyr = layers.get(value)
        if lyr is None:
            errors.append(_err(lang, "unknown_layer", value=value))
            return None
        geom = lyr["geometry"]
        fields = lyr.get("fields", [])
    if geom not in spec["geom"]:
        errors.append(_err(lang, "bad_geom", value=value, param=pname))
        return None
    return geom, fields


def validate_plan(plan_obj, layers, lang):
    """Prüft den LLM-Plan streng. Rückgabe: (geprüfte Schritte, Fehlerliste)."""
    errors = []
    lyr_idx = _layer_index(layers)
    raw_steps = plan_obj.get("steps") or []
    if not isinstance(raw_steps, list):
        return [], [_err(lang, "no_json")]
    if len(raw_steps) > MAX_STEPS:
        return [], [_err(lang, "too_many", max=MAX_STEPS)]
    steps = []
    steps_geom = []
    steps_fields = []
    for raw in raw_steps:
        tool_name = str((raw or {}).get("tool", ""))
        tool = TOOLS.get(tool_name)
        if tool is None:
            errors.append(_err(lang, "unknown_tool", tool=tool_name))
            continue
        given = dict((raw or {}).get("params") or {})
        for pname in given:
            if pname not in tool["params"]:
                errors.append(_err(lang, "unknown_param", param=pname, tool=tool_name))
        params = {}
        layer_fields = {}
        geoms = {}
        for pname, spec in tool["params"].items():
            if pname not in given:
                if "default" in spec:
                    params[pname] = spec["default"]
                    continue
                errors.append(_err(lang, "missing_param", param=pname, tool=tool_name))
                continue
            value = given[pname]
            ptype = spec["type"]
            if ptype == "layer":
                res = _check_layer(str(value), spec, pname, tool_name, lyr_idx, steps_geom, lang, errors)
                if res is not None:
                    geoms[pname] = res[0]
                    if res[1] is None:
                        layer_fields[pname] = steps_fields[int(str(value)[1:]) - 1]
                    else:
                        layer_fields[pname] = res[1]
                    params[pname] = str(value)
            elif ptype == "number":
                if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                    errors.append(_err(lang, "not_number", param=pname))
                    continue
                if isinstance(value, str) and not re.fullmatch(r"-?\d+(\.\d+)?", value.strip()):
                    errors.append(_err(lang, "not_number", param=pname))
                    continue
                num = float(value)
                if num < spec["min"] or num > spec["max"]:
                    errors.append(_err(lang, "out_of_range", param=pname, value=_fmt_num(num),
                                       lo=_fmt_num(spec["min"]), hi=_fmt_num(spec["max"])))
                    continue
                params[pname] = num
            elif ptype == "bool":
                params[pname] = bool(value) and str(value).lower() not in ("false", "0", "nein", "no")
            elif ptype == "enum":
                key = str(value).lower()
                if key not in spec["choices"]:
                    errors.append(_err(lang, "bad_choice", value=value, param=pname))
                    continue
                params[pname] = key
            elif ptype == "crs":
                val = str(value).upper()
                if val.isdigit():
                    val = "EPSG:" + val
                if val not in ALLOWED_CRS:
                    errors.append(_err(lang, "bad_choice", value=value, param=pname))
                    continue
                params[pname] = val
            elif ptype in ("fields", "expression"):
                params[pname] = value
        # Felder und Ausdruck erst prüfen, wenn der Bezugslayer bekannt ist
        for pname, spec in tool["params"].items():
            if spec["type"] not in ("fields", "expression") or pname not in params:
                continue
            fields = layer_fields.get(spec["layer"])
            if fields is None:
                continue
            if spec["type"] == "fields":
                vals = params[pname]
                vals = [vals] if isinstance(vals, str) else list(vals or [])
                bad = [f for f in vals if f not in fields]
                if bad:
                    errors.append(_err(lang, "unknown_field", value=bad[0]))
                    continue
                params[pname] = vals
            else:
                ok, code, detail = validate_expression(params[pname], fields)
                if not ok:
                    errors.append(_err(lang, code, value=detail))
                    continue
        out_geom = tool["output_geom"]
        if out_geom == "INPUT":
            out_geom = geoms.get("INPUT")
        if tool_name == "count_points_in_polygon":
            out_fields = list(layer_fields.get("POLYGONS") or []) + ["NUMPOINTS"]
        else:
            first = next(iter(tool["params"]))
            out_fields = list(layer_fields.get(first) or [])
        steps_geom.append(out_geom)
        steps_fields.append(out_fields)
        steps.append({"tool": tool_name, "alg": tool["alg"], "params": params})
    if not raw_steps and not errors:
        errors.append(_err(lang, "not_understood"))
    if errors:
        return [], errors
    for i, step in enumerate(steps, start=1):
        step["index"] = i
        step["explanation"] = explain_step(step, lang)
    return steps, []


def _fmt_num(num):
    num = float(num)
    return str(int(num)) if num.is_integer() else ("%.2f" % num).rstrip("0")


def _fmt_value(value, lang):
    if isinstance(value, float):
        return _fmt_num(value)
    if isinstance(value, list):
        if not value:
            return "–"
        return ", ".join("„%s“" % v if lang == "de" else "“%s”" % v for v in value)
    if isinstance(value, str) and value.startswith("@"):
        return ("Ergebnis Schritt %s" if lang == "de" else "result of step %s") % value[1:]
    return str(value)


def explain_step(step, lang):
    """Erklärung eines Schritts aus der Vorlage – nicht aus dem LLM-Text (sicher und gleichbleibend)."""
    tool = TOOLS[step["tool"]]
    values = {k: _fmt_value(v, lang) for k, v in step["params"].items()}
    return tool[lang].format(**values)


# ---------------------------------------------------------------------------
# Prozessing-Parameter für QGIS (ohne QGIS-Objekte)
# ---------------------------------------------------------------------------
def processing_params(step):
    """Parameter-Dict für processing.run; Layer bleiben Namen/Verweise (Plugin ersetzt sie)."""
    tool = TOOLS[step["tool"]]
    out = dict(tool.get("fixed", {}))
    for pname, value in step["params"].items():
        spec = tool["params"][pname]
        if spec["type"] == "enum" and pname == "PREDICATE":
            out[pname] = [PREDICATES[value]]
        else:
            out[pname] = value
    out["OUTPUT"] = "TEMPORARY_OUTPUT"
    return out


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------
class ToolLog:
    """Protokoll aller Planungen und Werkzeugaufrufe."""

    def __init__(self):
        self.entries = []

    def add(self, event, **data):
        entry = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "event": event}
        entry.update(data)
        self.entries.append(entry)
        return entry

    def to_json(self):
        return json.dumps(self.entries, ensure_ascii=False, indent=2)


class Agent:
    """Plant Schritte mit einem LLM und prüft sie. Führt selbst nichts aus."""

    def __init__(self, llm, log=None):
        self.llm = llm
        self.log = log or ToolLog()

    def plan(self, question, layers):
        from .prompts import build_messages
        lang = detect_language(question)
        messages = build_messages(question, layers, lang)
        raw = self.llm.complete(messages)
        try_obj = extract_json(raw)
        if try_obj is None:
            error = _err(lang, "no_json")
            self.log.add("plan", question=question, language=lang, backend=self.llm.name,
                         valid=False, errors=[error])
            return {"language": lang, "steps": [], "errors": [error], "message": error}
        steps, errors = validate_plan(try_obj, layers, lang)
        self.log.add("plan", question=question, language=lang, backend=self.llm.name,
                     raw_plan=try_obj, valid=not errors, errors=errors,
                     steps=[{"tool": s["tool"], "params": s["params"]} for s in steps])
        if errors:
            msg = "\n".join("• " + e for e in errors)
        else:
            msg = tr_lang("Plan mit {n} Schritt(en). Bitte prüfen und mit „Plan ausführen“ bestätigen.",
                          lang, n=len(steps))
        return {"language": lang, "steps": steps, "errors": errors, "message": msg}

    def record_execution(self, step, confirmed, feature_count, error=""):
        return self.log.add("tool_call", step=step["index"], tool=step["tool"], alg=step["alg"],
                            params=step["params"], confirmed=confirmed,
                            features=feature_count, error=error)


def summarize(steps, results, lang):
    """Kurze Antwort nach der Ausführung. results: Liste {features, values?}."""
    if not results:
        return ""
    last = results[-1]
    n = last.get("features", 0)
    if lang == "de":
        lines = ["{0} Schritt(e) ausgeführt. Ergebnis: {1} Objekt(e) im Layer „{2}“.".format(
            len(results), n, last.get("layer", ""))]
    else:
        lines = ["{0} step(s) completed. Result: {1} feature(s) in layer “{2}”.".format(
            len(results), n, last.get("layer", ""))]
    for label, value in last.get("values", [])[:8]:
        lines.append("  {0}: {1}".format(label, value))
    return "\n".join(lines)

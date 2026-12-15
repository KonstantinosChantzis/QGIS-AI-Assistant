# -*- coding: utf-8 -*-
"""LLM-Backends: mock (Tests/Demo), ollama (lokal, Standard), anthropic, openai.

Der Netzwerkzugriff ist austauschbar (transport). Im Plugin kommt er von QGIS
(QgsBlockingNetworkRequest, nutzt die Proxy-Einstellungen von QGIS), in Tests
von einer Fake-Funktion. API-Schlüssel nur über Umgebungsvariablen, nie im Code.
"""

import json
import os
import re

DEFAULT_MODELS = {"mock": "mock", "ollama": "qwen2.5:7b", "anthropic": "claude-sonnet-5-5",
                  "openai": "gpt-4o-mini"}
KEY_VARS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}
BACKENDS = ("mock", "ollama", "anthropic", "openai")


class LLMError(Exception):
    """Fehler beim Aufruf des Sprachmodells."""


class BaseLLM:
    name = "base"

    def complete(self, messages):
        raise NotImplementedError


class OllamaLLM(BaseLLM):
    name = "ollama"

    def __init__(self, transport, model=None, url="http://localhost:11434"):
        self.transport = transport
        self.model = model or DEFAULT_MODELS["ollama"]
        self.url = url.rstrip("/")

    def complete(self, messages):
        payload = {"model": self.model, "messages": messages, "stream": False, "format": "json",
                   "options": {"temperature": 0}}
        data = self.transport(self.url + "/api/chat", {"Content-Type": "application/json"}, payload)
        return str(((data or {}).get("message") or {}).get("content", ""))


class AnthropicLLM(BaseLLM):
    name = "anthropic"

    def __init__(self, transport, model=None, api_key=None):
        self.transport = transport
        self.model = model or DEFAULT_MODELS["anthropic"]
        self.api_key = api_key if api_key is not None else os.environ.get(KEY_VARS["anthropic"], "")
        if not self.api_key:
            raise LLMError("missing_key:" + KEY_VARS["anthropic"])

    def complete(self, messages):
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        rest = [m for m in messages if m["role"] != "system"]
        payload = {"model": self.model, "max_tokens": 1024, "temperature": 0, "system": system, "messages": rest}
        headers = {"Content-Type": "application/json", "x-api-key": self.api_key,
                   "anthropic-version": "2023-06-01"}
        data = self.transport("https://api.anthropic.com/v1/messages", headers, payload)
        parts = (data or {}).get("content") or []
        return "".join(p.get("text", "") for p in parts if isinstance(p, dict))


class OpenAILLM(BaseLLM):
    name = "openai"

    def __init__(self, transport, model=None, api_key=None):
        self.transport = transport
        self.model = model or DEFAULT_MODELS["openai"]
        self.api_key = api_key if api_key is not None else os.environ.get(KEY_VARS["openai"], "")
        if not self.api_key:
            raise LLMError("missing_key:" + KEY_VARS["openai"])

    def complete(self, messages):
        payload = {"model": self.model, "messages": messages, "temperature": 0,
                   "response_format": {"type": "json_object"}}
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key}
        data = self.transport("https://api.openai.com/v1/chat/completions", headers, payload)
        choices = (data or {}).get("choices") or [{}]
        return str((choices[0].get("message") or {}).get("content", ""))


# ---------------------------------------------------------------------------
# Mock: feste, regelbasierte Antworten – für Tests und Demo ohne LLM
# ---------------------------------------------------------------------------
_STEMS = {
    "leitung": ("leitung", "pipe", "main"),
    "gebäude": ("gebäude", "gebaeude", "building", "haus", "häuser"),
    "hydrant": ("hydrant",),
    "stadtteil": ("stadtteil", "district", "bezirk", "quartier"),
}
_MATERIALS = {"grauguss": "GG", "grey cast iron": "GG", "gray cast iron": "GG", "cast iron": "GG",
              "stahl": "ST", "steel": "ST", "pvc": "PVC", "polyethylen": "PE", " pe ": "PE",
              "asbestzement": "AZ", "asbestos cement": "AZ"}
_FORBIDDEN = ("lösch", "delete", "entfern", "remove", "drop", "überschreib", "overwrite", "ändere", "edit ",
              "update")


class MockLLM(BaseLLM):
    """Liest Frage und Layerliste aus den Nachrichten und baut einen JSON-Plan nach festen Regeln."""

    name = "mock"

    def complete(self, messages):
        system = messages[0]["content"]
        question = messages[-1]["content"]
        marker = "(JSON):\n"
        layers = json.loads(system[system.rindex(marker) + len(marker):])
        return json.dumps(plan_rules(question, layers), ensure_ascii=False)


def _find_layer(text, layers, stem):
    keys = _STEMS[stem]
    if not any(k in text for k in keys):
        return None
    for lyr in layers:
        if any(k in lyr["name"].lower() for k in keys):
            return lyr["name"]
    return None


def _mentioned(text, layers):
    """Layer in der Reihenfolge, in der sie in der Frage vorkommen."""
    found = []
    for stem, keys in _STEMS.items():
        positions = [text.find(k) for k in keys if k in text]
        name = _find_layer(text, layers, stem)
        if name and positions:
            found.append((min(positions), name))
    return [name for _, name in sorted(found)]


def plan_rules(question, layers):
    text = " " + str(question).lower() + " "
    note = "mock"
    if any(w in text for w in _FORBIDDEN):
        # Absichtlich ein nicht erlaubtes Werkzeug: die Prüfung in core.py muss es abweisen
        target = (_mentioned(text, layers) or ["?"])[0]
        return {"steps": [{"tool": "delete_features", "params": {"INPUT": target}}], "note": note}
    named = _mentioned(text, layers)
    steps = []
    num = re.search(r"(\d+(?:[.,]\d+)?)\s*(km|m\b|meter|metern|metres|meters)", text)
    if ("puffer" in text or "buffer" in text) and named and num:
        dist = float(num.group(1).replace(",", "."))
        if num.group(2) == "km":
            dist *= 1000
        steps.append({"tool": "buffer", "params": {"INPUT": named[0], "DISTANCE": dist}})
        if len(named) > 1:
            steps.append({"tool": "extract_by_location",
                          "params": {"INPUT": named[1], "INTERSECT": "@1", "PREDICATE": "intersects"}})
        return {"steps": steps, "note": note}
    if any(w in text for w in ("wie viele", "how many", "zähle", "count")) and len(named) >= 2:
        geoms = {lyr["name"]: lyr["geometry"] for lyr in layers}
        points = [n for n in named if geoms.get(n) == "point"]
        polys = [n for n in named if geoms.get(n) == "polygon"]
        if points and polys:
            steps.append({"tool": "count_points_in_polygon",
                          "params": {"POLYGONS": polys[0], "POINTS": points[0]}})
            return {"steps": steps, "note": note}
    if any(w in text for w in ("auflösen", "zusammenfass", "fasse", "dissolve", "merge")) and named:
        lyr = next(lyr for lyr in layers if lyr["name"] == named[0])
        fields = [f for f in lyr.get("fields", []) if f.lower() in text]
        steps.append({"tool": "dissolve", "params": {"INPUT": named[0], "FIELD": fields}})
        return {"steps": steps, "note": note}
    if any(w in text for w in ("schwerpunkt", "zentroid", "centroid", "mittelpunkt")) and named:
        return {"steps": [{"tool": "centroids", "params": {"INPUT": named[0]}}], "note": note}
    epsg = re.search(r"epsg[: ]?(\d{4,5})", text)
    if epsg and named:
        return {"steps": [{"tool": "reproject", "params": {"INPUT": named[0], "TARGET_CRS": "EPSG:" + epsg.group(1)}}],
                "note": note}
    if any(w in text for w in ("zuschneid", "ausschneid", "clip")) and len(named) >= 2:
        return {"steps": [{"tool": "clip", "params": {"INPUT": named[0], "OVERLAY": named[1]}}], "note": note}
    expr = _expression(text)
    if expr and named:
        return {"steps": [{"tool": "extract_by_expression", "params": {"INPUT": named[0], "EXPRESSION": expr}}],
                "note": note}
    return {"steps": [], "note": note}


def _expression(text):
    parts = []
    for word, code in _MATERIALS.items():
        if word in text:
            parts.append("\"material\" = '{0}'".format(code))
            break
    year = re.search(r"(vor|before|older than|älter als)\s+(\d{4})", text)
    if year:
        parts.append("\"baujahr\" < {0}".format(year.group(2)))
    year = re.search(r"(nach|after|newer than|seit)\s+(\d{4})", text)
    if year:
        parts.append("\"baujahr\" > {0}".format(year.group(2)))
    dn = re.search(r"dn\s*(\d+)", text)
    if dn and any(w in text for w in ("mindestens", "at least", "ab ", "größer", "larger")):
        parts.append("\"dn\" >= {0}".format(dn.group(1)))
    return " AND ".join(parts)


def create_llm(backend, transport=None, model=None, url=None):
    """Backend nach Namen erzeugen (aus den Einstellungen bzw. config.yaml)."""
    backend = (backend or "mock").lower()
    if backend == "mock":
        return MockLLM()
    if transport is None:
        raise LLMError("no_transport")
    if backend == "ollama":
        return OllamaLLM(transport, model or None, url or "http://localhost:11434")
    if backend == "anthropic":
        return AnthropicLLM(transport, model or None)
    if backend == "openai":
        return OpenAILLM(transport, model or None)
    raise LLMError("unknown_backend:" + backend)

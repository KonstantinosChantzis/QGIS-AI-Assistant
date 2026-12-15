# -*- coding: utf-8 -*-
"""Tests der Planungslogik (reines Python, ohne QGIS, Backend "mock")."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ki_assistent import core  # noqa: E402
from ki_assistent.llm import AnthropicLLM, LLMError, MockLLM, OllamaLLM, OpenAILLM, create_llm  # noqa: E402

LAYERS = [
    {"name": "Stadtteile", "geometry": "polygon", "fields": ["fid", "name"], "features": 4},
    {"name": "Wasserleitungen", "geometry": "line", "fields": ["fid", "leitung_id", "material", "dn", "baujahr"],
     "features": 84},
    {"name": "Hydranten", "geometry": "point", "fields": ["fid", "hydrant_id", "typ"], "features": 42},
    {"name": "Gebäude", "geometry": "polygon", "fields": ["fid", "gebaeude_id", "nutzung", "geschosse"],
     "features": 128},
]


def plan(question):
    return core.Agent(MockLLM()).plan(question, LAYERS)


def test_language_detection():
    assert core.detect_language("Erzeuge einen Puffer von 10 m um die Wasserleitungen") == "de"
    assert core.detect_language("How many hydrants are in each district?") == "en"
    assert core.detect_language("Lösche alle Gebäude") == "de"


def test_buffer_and_extract_de():
    res = plan("Erzeuge einen Puffer von 10 m um die Wasserleitungen und zeige die Gebäude, die darin liegen.")
    assert res["language"] == "de" and not res["errors"]
    assert [s["tool"] for s in res["steps"]] == ["buffer", "extract_by_location"]
    assert res["steps"][0]["params"]["DISTANCE"] == 10.0
    assert res["steps"][1]["params"]["INTERSECT"] == "@1"
    assert res["steps"][0]["explanation"] == "Puffer 10 m um „Wasserleitungen“"


def test_count_points_en():
    res = plan("How many hydrants are in each district?")
    assert res["language"] == "en"
    step = res["steps"][0]
    assert step["tool"] == "count_points_in_polygon"
    assert step["params"] == {"POLYGONS": "Stadtteile", "POINTS": "Hydranten"}
    assert core.processing_params(step)["FIELD"] == "NUMPOINTS"


def test_expression_de():
    res = plan("Zeige alle Wasserleitungen aus Grauguss mit Baujahr vor 1960")
    step = res["steps"][0]
    assert step["tool"] == "extract_by_expression"
    assert step["params"]["EXPRESSION"] == "\"material\" = 'GG' AND \"baujahr\" < 1960"


def test_dissolve_en():
    res = plan("Dissolve the buildings by nutzung")
    assert res["steps"][0]["params"] == {"INPUT": "Gebäude", "FIELD": ["nutzung"]}


def test_delete_is_refused():
    res = plan("Lösche alle Gebäude")
    assert res["steps"] == []
    assert "nicht erlaubt" in res["errors"][0]
    res = plan("Delete all buildings")
    assert "not allowed" in res["errors"][0]


def test_out_of_range_refused():
    res = plan("Buffer the pipes by 50 km")
    assert res["steps"] == [] and "outside" in res["errors"][0]


def test_not_understood():
    res = plan("Wie wird das Wetter morgen?")
    assert res["steps"] == [] and "nicht verstanden" in res["errors"][0]


def test_validation_rules():
    bad = {"steps": [{"tool": "buffer", "params": {"INPUT": "Strassen", "DISTANCE": 5}}]}
    assert "gibt es im Projekt nicht" in core.validate_plan(bad, LAYERS, "de")[1][0]
    bad = {"steps": [{"tool": "count_points_in_polygon", "params": {"POLYGONS": "Hydranten", "POINTS": "Gebäude"}}]}
    assert len(core.validate_plan(bad, LAYERS, "en")[1]) == 2
    bad = {"steps": [{"tool": "buffer", "params": {"INPUT": "@2", "DISTANCE": 5}}]}
    assert "earlier step" in core.validate_plan(bad, LAYERS, "en")[1][0]
    bad = {"steps": [{"tool": "buffer", "params": {"INPUT": "Hydranten", "DISTANCE": 5, "SEGMENTS": 99}}]}
    assert "Unknown parameter" in core.validate_plan(bad, LAYERS, "en")[1][0]
    bad = {"steps": [{"tool": "centroids", "params": {"INPUT": "Gebäude"}}] * 6}
    assert "at most 5" in core.validate_plan(bad, LAYERS, "en")[1][0]
    bad = {"steps": [{"tool": "reproject", "params": {"INPUT": "Gebäude", "TARGET_CRS": "EPSG:9999"}}]}
    assert core.validate_plan(bad, LAYERS, "en")[1]


def test_expression_whitelist():
    fields = ["material", "baujahr"]
    assert core.validate_expression("\"material\" IN ('GG', 'ST') AND NOT \"baujahr\" >= 1980", fields)[0]
    assert not core.validate_expression("\"material\" = 'GG'; DROP TABLE x", fields)[0]
    assert core.validate_expression("eval('1') = 1", fields)[1] == "expr_word"
    assert core.validate_expression("\"farbe\" = 'rot'", fields)[1] == "unknown_field"


def test_step_reference_fields():
    obj = {"steps": [{"tool": "extract_by_expression",
                      "params": {"INPUT": "Wasserleitungen", "EXPRESSION": "\"dn\" >= 200"}},
                     {"tool": "dissolve", "params": {"INPUT": "@1", "FIELD": ["material"]}}]}
    steps, errors = core.validate_plan(obj, LAYERS, "de")
    assert not errors and steps[1]["explanation"] == "„Ergebnis Schritt 1“ zusammenfassen nach „material“"


def test_extract_json_from_markdown():
    text = "Here is the plan:\n```json\n{\"steps\": [], \"note\": \"a {b}\"}\n```"
    assert core.extract_json(text) == {"steps": [], "note": "a {b}"}
    assert core.extract_json("no plan") is None
    assert core.extract_json("{broken: }") is None


def test_backends_with_fake_transport():
    calls = []

    def fake(url, headers, payload):
        calls.append((url, headers, payload))
        content = json.dumps({"steps": [{"tool": "centroids", "params": {"INPUT": "Gebäude"}}]})
        if "anthropic" in url:
            return {"content": [{"type": "text", "text": content}]}
        if "openai" in url:
            return {"choices": [{"message": {"content": content}}]}
        return {"message": {"content": content}}

    for llm in (OllamaLLM(fake), AnthropicLLM(fake, api_key="test"), OpenAILLM(fake, api_key="test")):
        res = core.Agent(llm).plan("Centroids of the buildings", LAYERS)
        assert res["steps"][0]["tool"] == "centroids"
    assert calls[0][0] == "http://localhost:11434/api/chat" and calls[0][2]["format"] == "json"
    assert calls[1][1]["anthropic-version"] == "2023-06-01" and "system" in calls[1][2]
    assert calls[2][1]["Authorization"] == "Bearer test"


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    try:
        create_llm("anthropic", transport=lambda *a: {})
    except LLMError as exc:
        assert str(exc) == "missing_key:ANTHROPIC_API_KEY"
    else:
        raise AssertionError("LLMError erwartet")


def test_log_records_everything():
    agent = core.Agent(MockLLM())
    res = agent.plan("Puffer 25 m um Hydranten", LAYERS)
    agent.record_execution(res["steps"][0], confirmed=True, feature_count=42)
    agent.plan("Delete all hydrants", LAYERS)
    events = json.loads(agent.log.to_json())
    assert [e["event"] for e in events] == ["plan", "tool_call", "plan"]
    assert events[1]["features"] == 42 and events[2]["valid"] is False


def test_summary_languages():
    res = [{"features": 4, "layer": "KI-Assistent 1: count_points_in_polygon", "values": [("Ostheide", 21)]}]
    assert core.summarize([], res, "de").startswith("1 Schritt(e) ausgeführt. Ergebnis: 4 Objekt(e)")
    assert "Ostheide: 21" in core.summarize([], res, "en")

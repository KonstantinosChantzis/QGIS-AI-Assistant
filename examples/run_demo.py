# -*- coding: utf-8 -*-
"""Planung ohne QGIS ausprobieren (Konsole). Zeigt den geprüften Plan, führt nichts aus.

Beispiele:
  python examples/run_demo.py --backend mock "How many hydrants are in each district?"
  python examples/run_demo.py --backend ollama --model qwen2.5:7b "Puffer 10 m um die Wasserleitungen"
  python examples/run_demo.py --config config.yaml "Zeige alle Leitungen aus Grauguss vor 1960"
"""

import argparse
import json
import os
import sys
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

from ki_assistent import core  # noqa: E402
from ki_assistent.llm import create_llm  # noqa: E402


def urllib_transport(url, headers, payload):
    """HTTP-POST nur an http/https-Adressen."""
    if not url.startswith(("http://", "https://")):
        raise ValueError("Nur http/https erlaubt: " + url)
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:  # nosec B310 (Schema oben geprüft)
        return json.loads(resp.read().decode("utf-8"))


def load_config(path):
    if not path:
        return {}
    import yaml
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--config", default="")
    ap.add_argument("--backend", default="")
    ap.add_argument("--model", default="")
    args = ap.parse_args()
    cfg = load_config(args.config)
    backend = args.backend or cfg.get("backend", "mock")
    llm = create_llm(backend, urllib_transport, args.model or cfg.get("model"), cfg.get("ollama_url"))
    with open(os.path.join(REPO, "examples", "projekt_kontext.json"), encoding="utf-8") as fh:
        layers = json.load(fh)
    agent = core.Agent(llm)
    res = agent.plan(args.question, layers)
    print(res["message"])
    for step in res["steps"]:
        print("  {0}. {1}  [{2}]".format(step["index"], step["explanation"], step["alg"]))
        print("     " + json.dumps(core.processing_params(step), ensure_ascii=False))


if __name__ == "__main__":
    main()

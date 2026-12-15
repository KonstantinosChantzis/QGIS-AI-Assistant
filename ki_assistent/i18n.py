# -*- coding: utf-8 -*-
"""Übersetzung: Texte stehen deutsch im Code, Englisch kommt aus dem Wörterbuch.

Die Sprache der Oberfläche richtet sich nach der QGIS-Sprache (de → Deutsch,
sonst Englisch). Antworten des Agenten richten sich dagegen nach der Sprache
der Frage (siehe core.detect_language) und nutzen tr_lang().
"""

_LANG = {"value": "en"}

EN = {
    # Oberfläche
    "KI-Assistent": "AI Assistant",
    "Chat": "Chat",
    "Frage oder Auftrag eingeben …": "Enter a question or task …",
    "Senden": "Send",
    "Plan ausführen": "Run plan",
    "Plan verwerfen": "Discard plan",
    "Ergebnis exportieren …": "Export result …",
    "Protokoll exportieren …": "Export log …",
    "Einstellungen": "Settings",
    "KI-Backend:": "AI backend:",
    "Modell:": "Model:",
    "Server-URL (Ollama):": "Server URL (Ollama):",
    "Kontext-Layer (optional):": "Context layer (optional):",
    "Nr.": "No.",
    "Beschreibung": "Description",
    "Werkzeug": "Tool",
    "Parameter": "Parameters",
    "Status": "Status",
    "Objekte": "Features",
    "geplant": "planned",
    "fertig": "done",
    "Fehler": "error",
    "Du": "You",
    "Assistent": "Assistant",
    "Plan mit {n} Schritt(en). Bitte prüfen und mit „Plan ausführen“ bestätigen.":
        "Plan with {n} step(s). Please review and confirm with “Run plan”.",
    "Wirklich ausführen? Es werden {n} Processing-Algorithmen gestartet. "
    "Die Quelldaten bleiben unverändert, Ergebnisse kommen als temporäre Layer.":
        "Run now? {n} Processing algorithms will be started. "
        "The source data stays unchanged, results are added as temporary layers.",
    "Bestätigung": "Confirmation",
    "Kein Ergebnislayer vorhanden.": "No result layer available.",
    "Ergebnis gespeichert: {path}": "Result saved: {path}",
    "Export fehlgeschlagen: {msg}": "Export failed: {msg}",
    "Protokoll gespeichert: {path}": "Log saved: {path}",
    "Plan verworfen.": "Plan discarded.",
    "Bitte zuerst eine Frage eingeben.": "Please enter a question first.",
    "Verbindung zum KI-Backend fehlgeschlagen: {msg}": "Connection to the AI backend failed: {msg}",
    "Schritt {i} fehlgeschlagen: {msg}": "Step {i} failed: {msg}",
    "Für „{backend}“ fehlt die Umgebungsvariable {var}.":
        "The environment variable {var} is missing for “{backend}”.",
    "Doppelklick auf eine Zeile zoomt auf das Ergebnis.": "Double-click a row to zoom to the result.",
    "GeoPackage (*.gpkg)": "GeoPackage (*.gpkg)",
    "JSON (*.json)": "JSON (*.json)",
    "Ergebnis exportieren": "Export result",
    "Protokoll exportieren": "Export log",
    "KI-Assistent – Ergebnis": "AI Assistant – result",
}


def set_language(locale_name):
    """Sprache aus der QGIS-Locale setzen (z. B. 'de_DE' → Deutsch)."""
    _LANG["value"] = "de" if str(locale_name or "").lower().startswith("de") else "en"


def language():
    return _LANG["value"]


def tr_lang(text, lang, **kwargs):
    """Text in einer bestimmten Sprache ('de' oder 'en')."""
    out = text if lang == "de" else EN.get(text, text)
    return out.format(**kwargs) if kwargs else out


def tr(text, **kwargs):
    """Text in der Sprache der Oberfläche."""
    return tr_lang(text, _LANG["value"], **kwargs)

# -*- coding: utf-8 -*-
"""Vorschaubilder aus den Testdaten und den Beispielausgaben des QGIS-Tests.

- images/00_testergebnis_vorschau.png: Karte Beispiel 1 (Puffer 10 m, Gebäude darin) + Hydranten je Stadtteil
- images/01_ablauf.png: Ablauf Frage → Plan → Prüfung → Bestätigung → Processing → Protokoll
Start: python scripts/vorschau_erzeugen.py (Python mit GDAL und Matplotlib)
"""

import json
import os

import matplotlib
from matplotlib.patches import FancyBboxPatch, PathPatch, Polygon as MplPolygon
from matplotlib.path import Path
from osgeo import ogr

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ogr.UseExceptions()
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GPKG = os.path.join(REPO, "testdata", "ki_assistent_testdaten.gpkg")
X0, Y0 = 361000.0, 5700000.0
plt.rcParams["font.family"] = "DejaVu Sans"


def read(ds, name):
    lyr = ds.GetLayerByName(name)
    return [(f.items(), f.GetGeometryRef().Clone()) for f in lyr]


def rings(geom):
    if geom.GetGeometryName() == "MULTIPOLYGON":
        for i in range(geom.GetGeometryCount()):
            yield from rings(geom.GetGeometryRef(i))
        return
    ring = geom.GetGeometryRef(0)
    yield [(ring.GetX(i) - X0, ring.GetY(i) - Y0) for i in range(ring.GetPointCount())]


def polygon_path(geom):
    """Matplotlib-Pfad mit Löchern (Innenringe) für (Multi-)Polygone."""
    verts, codes = [], []
    parts = [geom.GetGeometryRef(i) for i in range(geom.GetGeometryCount())] \
        if geom.GetGeometryName() == "MULTIPOLYGON" else [geom]
    for part in parts:
        for k in range(part.GetGeometryCount()):
            ring = part.GetGeometryRef(k)
            pts = [(ring.GetX(i) - X0, ring.GetY(i) - Y0) for i in range(ring.GetPointCount())]
            verts.extend(pts)
            codes.extend([Path.MOVETO] + [Path.LINETO] * (len(pts) - 2) + [Path.CLOSEPOLY])
    return Path(verts, codes)


def main():
    ds = ogr.Open(GPKG)
    districts = read(ds, "Stadtteile")
    pipes = read(ds, "Wasserleitungen")
    buildings = read(ds, "Gebäude")
    with open(os.path.join(REPO, "examples", "beispielausgaben.json"), encoding="utf-8") as fh:
        examples = json.load(fh)

    # Beispiel 1 mit OGR nachrechnen (Kontrolle des QGIS-Ergebnisses)
    buffers = [g.Buffer(10.0, 5) for _, g in pipes]
    union = buffers[0]
    for b in buffers[1:]:
        union = union.Union(b)
    inside = [g for _, g in buildings if g.Intersects(union)]
    qgis_count = examples[0]["results"][-1]["features"]
    assert len(inside) == qgis_count, (len(inside), qgis_count)
    counts = dict(examples[1]["results"][0]["values"])

    fig = plt.figure(figsize=(13, 7.2), dpi=150)
    fig.text(0.04, 0.95, "KI-Assistent in QGIS – Testergebnis mit synthetischen Daten",
             fontsize=17, fontweight="bold", ha="left", va="top")
    fig.text(0.04, 0.905, "Frage → geprüfter Plan → Bestätigung → Processing-Ergebnis (Backend „mock“, QGIS 3.34)",
             fontsize=11, color="#555555", ha="left", va="top")

    ax = fig.add_axes([0.03, 0.05, 0.55, 0.76])
    for _, g in districts:
        for r in rings(g):
            ax.add_patch(MplPolygon(r, closed=True, fill=False, ec="#9AA5B1", lw=1.0, ls="--"))
    ax.add_patch(PathPatch(polygon_path(union), fc="#9CC9E8", ec="none", alpha=0.55))
    for _, g in pipes:
        ax.plot([g.GetX(0) - X0, g.GetX(1) - X0], [g.GetY(0) - Y0, g.GetY(1) - Y0], color="#1F5FA8", lw=1.2)
    for _, g in buildings:
        hit = g.Intersects(union)
        for r in rings(g):
            ax.add_patch(MplPolygon(r, closed=True, fc="#E4572E" if hit else "#D5D8DC",
                                    ec="#8C2D12" if hit else "#A6ACAF", lw=0.6))
    ax.set_xlim(-40, 2040)
    ax.set_ylim(-40, 2040)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("„Puffer 10 m um die Wasserleitungen – welche Gebäude liegen darin?“",
                 fontsize=11.5, loc="left", fontweight="bold", pad=14)
    ax.text(0, -95, "■ {0} von {1} Gebäuden im Puffer   ▬ {2} Leitungsabschnitte   ░ Puffer 10 m".format(
        len(inside), len(buildings), len(pipes)), fontsize=10, color="#333333")

    bx = fig.add_axes([0.64, 0.47, 0.32, 0.33])
    names = list(counts.keys())
    vals = [counts[n] for n in names]
    bars = bx.barh(names[::-1], vals[::-1], color="#2E7D5B")
    for bar, val in zip(bars, vals[::-1]):
        bx.text(bar.get_width() + 0.4, bar.get_y() + bar.get_height() / 2, str(val), va="center", fontsize=10)
    bx.set_title("„How many hydrants are in each district?“", fontsize=11.5, loc="left", fontweight="bold")
    bx.spines[["top", "right"]].set_visible(False)
    bx.set_xlim(0, max(vals) * 1.2)
    bx.tick_params(labelsize=10)
    bx.set_xlabel("Hydranten je Stadtteil (Summe {0})".format(sum(vals)), fontsize=10)

    tx = fig.add_axes([0.64, 0.05, 0.33, 0.33])
    tx.axis("off")
    rows = []
    for ex in examples:
        if ex["valid"]:
            res = "{0} Objekte".format(ex["results"][-1]["features"])
        else:
            res = "abgewiesen"
        rows.append((ex["question"][:44] + ("…" if len(ex["question"]) > 44 else ""), res))
    tx.set_title("6 Testfragen (DE/EN)", fontsize=11.5, loc="left", fontweight="bold")
    for i, (q, r) in enumerate(rows):
        y = 0.92 - i * 0.165
        tx.text(0.0, y, q, fontsize=9.2, va="center")
        tx.text(1.0, y, r, fontsize=9.2, va="center", ha="right", fontweight="bold",
                color="#B03A2E" if r == "abgewiesen" else "#2E7D5B")
    fig.savefig(os.path.join(REPO, "images", "00_testergebnis_vorschau.png"))
    plt.close(fig)

    # Ablaufdiagramm
    fig = plt.figure(figsize=(13, 3.6), dpi=150)
    fig.text(0.03, 0.92, "Ablauf des KI-Assistenten", fontsize=16, fontweight="bold", ha="left", va="top")
    ax = fig.add_axes([0.02, 0.05, 0.96, 0.72])
    ax.set_xlim(0, 6)
    ax.set_ylim(0, 1)
    ax.axis("off")
    boxes = [("Frage", "DE oder EN\nSprache erkennen"), ("KI plant", "JSON-Plan: ollama, claude,\nopenai oder mock"),
             ("Prüfung", "Whitelist 8 Werkzeuge\nLayer · Felder · Bereiche"),
             ("Bestätigung", "Nutzer prüft Plan\nund bestätigt"), ("Processing", "Ergebnis als\ntemporärer Layer"),
             ("Protokoll", "alle Pläne und\nWerkzeugaufrufe (JSON)")]
    for i, (head, sub) in enumerate(boxes):
        color = "#1F3864" if i != 2 else "#B03A2E"
        ax.add_patch(FancyBboxPatch((i + 0.08, 0.15), 0.84, 0.7, boxstyle="round,pad=0.02,rounding_size=0.06",
                                    fc="white", ec=color, lw=2))
        ax.text(i + 0.5, 0.64, head, ha="center", va="center", fontsize=12.5, fontweight="bold", color=color)
        ax.text(i + 0.5, 0.36, sub, ha="center", va="center", fontsize=9.2, color="#333333")
        if i < len(boxes) - 1:
            ax.annotate("", xy=(i + 1.08, 0.5), xytext=(i + 0.92, 0.5),
                        arrowprops=dict(arrowstyle="-|>", color="#555555", lw=1.6))
    fig.savefig(os.path.join(REPO, "images", "01_ablauf.png"))
    plt.close(fig)
    print("OK", len(inside), counts)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""Erzeugt fiktive Testdaten (EPSG:25832, Raum Essen) für den KI-Assistenten.

Layer in testdata/ki_assistent_testdaten.gpkg:
- Stadtteile (4 Flächen), Hydranten (Punkte), Wasserleitungen (Linien), Gebäude (Flächen).
Alle Daten sind synthetisch (fester Zufallsstartwert 78), keine echten Netz- oder Personendaten.
Start: python scripts/testdaten_erzeugen.py (Python mit GDAL, z. B. die QGIS-Python-Konsole/OSGeo4W-Shell)
"""

import os
import random

from osgeo import ogr, osr

ogr.UseExceptions()
osr.UseExceptions()

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "testdata", "ki_assistent_testdaten.gpkg")
X0, Y0 = 361000.0, 5700000.0  # Südwestecke des Testgebiets (fiktiv, Raum Essen)


def layer(ds, name, geom_type, fields):
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(25832)
    lyr = ds.CreateLayer(name, srs, geom_type)
    for fname, ftype in fields:
        lyr.CreateField(ogr.FieldDefn(fname, ftype))
    return lyr


def add(lyr, wkt, **attrs):
    feat = ogr.Feature(lyr.GetLayerDefn())
    for key, value in attrs.items():
        feat.SetField(key, value)
    feat.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
    lyr.CreateFeature(feat)


def rect(x, y, w, h):
    return "POLYGON(({0} {1},{2} {1},{2} {3},{0} {3},{0} {1}))".format(x, y, x + w, y + h)


def main():
    rnd = random.Random(78)
    if os.path.exists(OUT):
        os.remove(OUT)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(OUT)

    # Stadtteile: 2 × 2 Flächen je 1000 m × 1000 m (fiktive Namen)
    st = layer(ds, "Stadtteile", ogr.wkbPolygon, [("name", ogr.OFTString)])
    names = [("Nordfeld", 0, 1), ("Ostheide", 1, 1), ("Südwiesen", 0, 0), ("Westbruch", 1, 0)]
    for name, i, j in names:
        add(st, rect(X0 + i * 1000, Y0 + j * 1000, 1000, 1000), name=name)

    # Wasserleitungen entlang eines Straßenrasters (alle 250 m), Abschnitte von 250 m
    wl = layer(ds, "Wasserleitungen", ogr.wkbLineString,
               [("leitung_id", ogr.OFTString), ("material", ogr.OFTString), ("dn", ogr.OFTInteger),
                ("baujahr", ogr.OFTInteger)])
    materials = [("GG", 1938, 1975), ("ST", 1955, 1985), ("AZ", 1960, 1980), ("PVC", 1970, 1995),
                 ("PE", 1990, 2024)]
    nr = 0
    for k in range(1, 8):
        pos = k * 250
        for s in range(8):
            for horizontal in (True, False):
                if rnd.random() < 0.35:
                    continue
                if horizontal:
                    wkt = "LINESTRING({0} {1},{2} {1})".format(X0 + s * 250, Y0 + pos, X0 + (s + 1) * 250)
                else:
                    wkt = "LINESTRING({0} {1},{0} {2})".format(X0 + pos, Y0 + s * 250, Y0 + (s + 1) * 250)
                mat, y_from, y_to = rnd.choice(materials)
                nr += 1
                add(wl, wkt, leitung_id="WL-{0:03d}".format(nr), material=mat,
                    dn=rnd.choice([80, 100, 150, 200, 300]), baujahr=rnd.randint(y_from, y_to))

    # Hydranten: zufällig, im Nordosten dichter
    hy = layer(ds, "Hydranten", ogr.wkbPoint, [("hydrant_id", ogr.OFTString), ("typ", ogr.OFTString)])
    for n in range(1, 43):
        if n <= 18:
            x, y = X0 + 1000 + rnd.uniform(20, 980), Y0 + 1000 + rnd.uniform(20, 980)
        else:
            x, y = X0 + rnd.uniform(20, 1980), Y0 + rnd.uniform(20, 1980)
        add(hy, "POINT({0:.2f} {1:.2f})".format(x, y), hydrant_id="H-{0:03d}".format(n),
            typ=rnd.choice(["Überflur", "Unterflur"]))

    # Gebäude: Blöcke zwischen den Straßen, Abstand zur Straßenmitte zufällig 4–30 m
    gb = layer(ds, "Gebäude", ogr.wkbPolygon,
               [("gebaeude_id", ogr.OFTString), ("nutzung", ogr.OFTString), ("geschosse", ogr.OFTInteger)])
    n = 0
    for i in range(8):
        for j in range(8):
            for _ in range(2):
                w, h = rnd.uniform(12, 30), rnd.uniform(10, 22)
                off_x, off_y = rnd.uniform(4, 30), rnd.uniform(4, 30)
                if rnd.random() < 0.5:
                    x = X0 + i * 250 + off_x
                else:
                    x = X0 + (i + 1) * 250 - off_x - w
                y = Y0 + j * 250 + off_y + rnd.uniform(0, 180)
                y = min(y, Y0 + (j + 1) * 250 - h - 4)
                n += 1
                add(gb, rect(round(x, 2), round(y, 2), round(w, 2), round(h, 2)),
                    gebaeude_id="G-{0:03d}".format(n),
                    nutzung=rnd.choice(["Wohnen", "Wohnen", "Wohnen", "Gewerbe", "Öffentlich"]),
                    geschosse=rnd.randint(1, 6))
    ds = None
    print("Testdaten geschrieben:", OUT, "| Leitungen:", nr, "| Gebäude:", n)


if __name__ == "__main__":
    main()

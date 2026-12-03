"""Build the study zone and river overlays the form draws on its maps (geo/<event>.geojson).

Study zone: the outline from the event's public Google My Maps page (students can't open
My Maps with their Penn State Google accounts). River: the same NHD layers, names and
bounding box as events/2024marshallFlood/scripts/prefill_2026-11-28/river2.py, so the form's
"Measure from pin" gives the distances already in the workbooks.

Run: uv run --with requests --with shapely python tools/build_geo.py   (the recon server must be running)
"""
import json, os, re, sys, urllib.request
import requests
from shapely.geometry import shape, mapping, box

def clip(geom, bbox, pad=0.02):
    """Clip to the bbox plus pad (about 2 km), so the cut edges sit far from every building,
    and round to 6 decimals (about 10 cm)."""
    g = shape(geom).intersection(box(bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad))
    if g.is_empty: return None
    def rnd(c):
        return [rnd(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 6), round(c[1], 6)]
    m = mapping(g)
    if m["type"] == "GeometryCollection": return None
    return {"type": m["type"], "coordinates": rnd(m["coordinates"])}

NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer"
UA = {"User-Agent": "recon-dashboard-geo"}
EV = {
    "marshall": dict(mid="1uVtbNWDZn2-hwoZvSlFk9tOSy9jiap4", names=["French Broad River"]),
    "montpelier": dict(mid="1wTG_xRYHYRtS3wgUw0-jmxyHfpOvLgg", names=["Winooski River", "North Branch Winooski River"]),
}
OUT = os.path.join(os.path.dirname(__file__), "..", "geo")

def study_zone(mid):
    html = requests.get("https://www.google.com/maps/d/viewer", params={"mid": mid}, headers=UA, timeout=60).text
    raw = re.search(r'var _pageData = "(.*?)";</script>', html, re.S).group(1)
    data = json.loads(json.loads('"' + raw + '"'))
    rings = []
    def walk(x):
        # a ring is a list of [[lat, lon]] pairs
        if isinstance(x, list) and len(x) >= 3 and all(isinstance(p, list) and len(p) == 1 and isinstance(p[0], list)
                and len(p[0]) == 2 and all(isinstance(v, (int, float)) for v in p[0]) for p in x):
            rings.append([[p[0][1], p[0][0]] for p in x])
            return
        if isinstance(x, list):
            for y in x: walk(y)
    walk(data)
    if not rings: sys.exit(f"no study zone polygon found for {mid}")
    feats = []
    for r in rings:
        if r[0] != r[-1]: r = r + [r[0]]
        feats.append({"type": "Feature", "properties": {"kind": "study_zone"}, "geometry": {"type": "Polygon", "coordinates": [r]}})
    return feats

def nhd(layer, bbox, where):
    r = requests.get(f"{NHD}/{layer}/query", params={"where": where, "geometry": ",".join(map(str, bbox)),
        "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326, "spatialRel": "esriSpatialRelIntersects",
        "outFields": "GNIS_NAME,FTYPE", "f": "geojson"}, headers=UA, timeout=120)
    r.raise_for_status()
    return r.json().get("features", [])

def main():
    code = json.load(open(os.path.expanduser("~/.config/recon-entry/config.json")))["lab_code"]
    for ev, cfg in EV.items():
        req = urllib.request.Request(f"http://localhost:8787/api/{ev}/rows", headers={"X-Lab-Code": code})
        rows = json.load(urllib.request.urlopen(req))["rows"]
        pts = []
        for r in rows:
            try: pts.append((float(r["longitude"]), float(r["latitude"])))
            except (TypeError, ValueError, KeyError): pass
        lo, la = [p[0] for p in pts], [p[1] for p in pts]
        bbox = [min(lo) - 0.01, min(la) - 0.01, max(lo) + 0.01, max(la) + 0.01]
        names = " OR ".join(f"GNIS_NAME='{n}'" for n in cfg["names"])
        fl = nhd(6, bbox, names)
        ar = nhd(9, bbox, f"({names}) OR FTYPE=460")
        feats = study_zone(cfg["mid"])
        for kind, lst in (("river_centerline", fl), ("river_area", ar)):
            for f in lst:
                g = clip(f["geometry"], bbox)
                if g: feats.append({"type": "Feature", "properties": {"kind": kind, "name": f["properties"].get("GNIS_NAME")}, "geometry": g})
        out = {"type": "FeatureCollection", "bbox": bbox,
               "source": "Study zone from the event's Google My Maps; river from USGS NHD (hydro.nationalmap.gov) layers 6 and 9",
               "features": feats}
        with open(os.path.join(OUT, f"{ev}.geojson"), "w") as fh: json.dump(out, fh, separators=(",", ":"))
        print(ev, "zones", sum(1 for f in feats if f["properties"]["kind"] == "study_zone"), "centerlines", sum(1 for f in feats if f["properties"]["kind"] == "river_centerline"), "areas", sum(1 for f in feats if f["properties"]["kind"] == "river_area"),
              os.path.getsize(os.path.join(OUT, f"{ev}.geojson")), "bytes")

main()

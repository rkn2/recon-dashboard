"""Build the NWS EF contours the St. Louis form draws on its Satellite Map (geo/stlouis.geojson).

The contours are the EF0-EF5 polygons NWS drew in the Damage Assessment Toolkit (DAT, layer 2)
for the 16 May 2025 tornado, the same ones server/nws_join.py uses to fill nws_ef_zone.
No server needed.

Run: uv run --with requests python tools/build_ef_contours.py
"""
import json, os
import requests

POLYS = ("https://services.dat.noaa.gov/arcgis/rest/services/nws_damageassessmenttoolkit/"
         "DamageViewer/FeatureServer/2/query")
START, END = "2025-05-16", "2025-05-18"
BBOX = [-91.0, 38.3, -89.6, 39.0]   # St. Louis metro, both sides of the river
OUT = os.path.join(os.path.dirname(__file__), "..", "geo", "stlouis.geojson")


def rnd(c):
    return [rnd(x) for x in c] if isinstance(c[0], list) else [round(c[0], 6), round(c[1], 6)]


def main():
    r = requests.get(POLYS, params={
        "where": f"stormdate >= DATE '{START}' AND stormdate < DATE '{END}'",
        "geometry": ",".join(map(str, BBOX)), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
        "spatialRel": "esriSpatialRelIntersects", "outFields": "objectid,efscale", "f": "geojson"},
        headers={"User-Agent": "recon-dashboard-geo"}, timeout=60)
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise SystemExit(f"DAT polygon query failed: {j['error']}")
    if j.get("exceededTransferLimit") or j.get("properties", {}).get("exceededTransferLimit"):
        raise SystemExit("DAT polygon query hit the record limit")
    feats = []
    for f in j["features"]:
        ef = str(f["properties"].get("efscale") or "")
        if not (ef[:2] == "EF" and ef[2:].isdigit()):
            print("skipping polygon with efscale", repr(ef))
            continue
        g = f["geometry"]
        feats.append({"type": "Feature", "properties": {"kind": "ef_contour", "ef": int(ef[2:]),
                      "objectid": f["properties"].get("objectid")},
                      "geometry": {"type": g["type"], "coordinates": rnd(g["coordinates"])}})
    if not feats:
        raise SystemExit("no EF polygons found, nothing written")
    feats.sort(key=lambda f: f["properties"]["ef"])   # draw weakest first so stronger zones sit on top
    out = {"type": "FeatureCollection",
           "source": f"NWS Damage Assessment Toolkit EF contours (layer 2), storms {START} to {END}",
           "features": feats}
    with open(OUT, "w") as fh:
        json.dump(out, fh, separators=(",", ":"))
    print("EF polygons:", [f["properties"]["ef"] for f in feats], os.path.getsize(OUT), "bytes")


main()

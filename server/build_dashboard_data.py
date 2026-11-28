#!/usr/bin/env python3
"""Refresh dashboard-data.js (read by index.html) from the live workbooks.

Read-only. Reads every dataset in ~/.config/recon-entry/config.json through
recon_entry's Graph access and writes, per site, each student's buildings
(first name as typed in the workbook), how many have an Overall Status
(the form's "finished" test) and the map points.

The page is public, so only first names, addresses, coordinates and a few
building attributes go in. Run from the repo root:

    uv run --with requests --with msal python server/build_dashboard_data.py
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import recon_entry as R  # noqa: E402

CFG = json.load(open(os.path.expanduser("~/.config/recon-entry/config.json")))
R.CFG.update(CFG)

# Workbook column names differ between the tornado and flood sheets.
COLS = {
    "stlouis": {"who": "completed_by", "addr": "complete_address"},
    "marshall": {"who": "completed_by", "addr": "complete address"},
    "montpelier": {"who": "Name", "addr": "complete address"},
}


def s(v):
    return str(v).strip() if v is not None else ""


def num(v):
    try:
        return round(float(v), 6)
    except (TypeError, ValueError):
        return None


def build(key, cfg):
    ds = R.Dataset(key, cfg)
    c = COLS[key]
    rows = ds.all_rows()
    by = defaultdict(lambda: {"total": 0, "done": 0})
    pts = []
    unnamed = 0
    for r in rows:
        who = s(r.get(c["who"]))
        who = who[:1].upper() + who[1:]  # "kaya" and "Kaya" are one student
        # rows with nothing but formulas or prefilled public data are not entries
        if not who:
            if s(r.get("status_u")) or s(r.get(c["addr"])):
                unnamed += 1
            continue
        done = bool(s(r.get("status_u")))
        by[who]["total"] += 1
        by[who]["done"] += int(done)
        la, lo = num(r.get("latitude")), num(r.get("longitude"))
        if la is None or lo is None or not (-90 < la < 90 and -180 < lo < 180):
            continue
        p = {"s": who, "a": s(r.get(c["addr"])), "la": la, "lo": lo,
             "oc": s(r.get("occupany_u")), "yr": s(r.get("year_built_u")),
             "st": s(r.get("number_stories")), "ct": s(r.get("construction_type_u")),
             "ds": s(r.get("status_u"))}
        pts.append({k: v for k, v in p.items() if v not in ("", None)})
    students = dict(sorted(by.items(), key=lambda kv: (-kv[1]["total"], kv[0])))
    return {"students": students, "unnamed": unnamed, "points": pts}


def main():
    out = {"built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sites": {}}
    for key, cfg in CFG["datasets"].items():
        if key not in COLS:
            continue
        out["sites"][key] = build(key, cfg)
        st = out["sites"][key]["students"]
        print(key, sum(v["total"] for v in st.values()), "rows,",
              {k: f'{v["done"]}/{v["total"]}' for k, v in st.items()},
              "unnamed", out["sites"][key]["unnamed"])
    dest = HERE.parent / "dashboard-data.js"
    dest.write_text("// Built by server/build_dashboard_data.py. Do not edit by hand.\n"
                    "window.DASH = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(dest)


if __name__ == "__main__":
    main()

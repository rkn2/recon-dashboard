#!/usr/bin/env python3
"""Refresh dashboard-data.js (read by index.html) from the live workbooks.

Read-only. Uses recon_entry.site_summary, the same code behind the public
/api/public/summary viewer, with student first names kept for the lab page.

The page is public, so only first names, addresses, coordinates and a few
building attributes go in. Run from the repo root:

    uv run --with requests --with msal python server/build_dashboard_data.py
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import recon_entry as R  # noqa: E402


def main():
    R.CFG.update(json.load(open(os.path.expanduser("~/.config/recon-entry/config.json"))))
    out = {"built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sites": {}}
    for key, cfg in R.CFG["datasets"].items():
        site = R.site_summary(R.Dataset(key, cfg), names=True)
        out["sites"][key] = site
        print(key, f'{site["done"]}/{site["total"]}',
              {k: f'{v["done"]}/{v["total"]}' for k, v in site["students"].items()})
    dest = HERE.parent / "dashboard-data.js"
    dest.write_text("// Built by server/build_dashboard_data.py. Do not edit by hand.\n"
                    "window.DASH = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(dest)


if __name__ == "__main__":
    main()

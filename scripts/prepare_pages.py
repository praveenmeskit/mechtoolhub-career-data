#!/usr/bin/env python3
"""Stage public JSON and a human-readable health page for GitHub Pages."""
import argparse
import html
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def stage(src, destination):
    data=json.loads(src.read_text(encoding='utf-8'))
    if not isinstance(data.get("meta"),dict) or not isinstance(data.get("listings"),list):
        raise ValueError("Invalid directory format")
    destination.mkdir(parents=True,exist_ok=True)
    (destination/"careers.json").write_text(json.dumps(data,ensure_ascii=False,separators=(",",":")),encoding='utf-8')
    meta=data["meta"]
    esc=lambda v:html.escape(str(v))
    intern=sum(x.get("kind")=="internships" for x in data["listings"])
    jobs=sum(x.get("kind")=="jobs" for x in data["listings"])
    status={"initial_snapshot":"Initial snapshot","updated":"All sources refreshed","partial":"Some sources unavailable","failed":"No sources refreshed"}.get(meta.get("status"),"Check feed")
    date=meta.get("lastDailyRun") or meta.get("snapshotDate")
    (destination/"index.html").write_text(f"""<!doctype html><html lang="en"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MechToolHub career data</title>
<style>body{{background:#f2f8fa;color:#17384c;font:18px/1.6 Arial,sans-serif;margin:0;padding:24px}}main{{max-width:720px;margin:40px auto;background:#fff;border:1px solid #cddfe7;border-radius:20px;padding:30px}}h1{{line-height:1.15;color:#14715a}}.count{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}.count div{{background:#eaf5f2;padding:16px;border-radius:12px}}strong{{font-size:30px;display:block}}a{{color:#126caa;font-weight:bold}}code{{overflow-wrap:anywhere}}</style>
<main><h1>MechToolHub career data</h1><p>This repository supplies the public internship and job directory used by MechToolHub. Website hosting and calculators are separate.</p>
<p><b>Status:</b> {esc(status)}<br><b>Last collection:</b> {esc(date or "Not run")}<br><b>Sources refreshed:</b> {esc(meta.get("successfulSources",0))} of {esc(meta.get("sourceCount",0))}</p><div class="count"><div><strong>{intern}</strong>Internships</div><div><strong>{jobs}</strong>Jobs</div></div><p><a href="careers.json">Open career data (JSON)</a></p><p>Verify application dates and eligibility with the original source. No personal applications or credentials are collected here.</p></main></html>""",encoding='utf-8')
    (destination/".nojekyll").touch()
    return intern,jobs
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,default=ROOT/"data/careers.json");p.add_argument("--output",type=Path,default=ROOT/"_site");a=p.parse_args()
    print("Staged internships, jobs:",stage(a.source,a.output))

#!/usr/bin/env python3
"""Free, keyless refresh using public employer posting APIs; no scraping."""
import argparse
import concurrent.futures
import datetime as dt
import html
import json
import re
import sys
import time
from urllib.error import HTTPError, URLError
from pathlib import Path
from urllib.parse import urlsplit, urlencode, quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TODAY = dt.datetime.now(IST).date().isoformat()
NOW = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
INTERN = re.compile(r"\b(intern(?:ship)?|apprentice(?:ship)?|co[- ]?op|industrial placement|student placement)\b", re.I)
MECH = re.compile(r"\b(mechanic(?:al|s)?|mechatronic[s]?|manufactur(?:ing|e)|production|robotic[s]?|thermal|HVAC|refrigeration|plumbing|piping|turbine|machining|CAD|CAM|CAE|CFD|FEA|tooling|vehicle|automotive|welding|metrology|homologation|maintenance|reliability|industrial engineering|process engineer|quality engineer|quality assurance|quality control|materials engineer|equipment engineer|field engineer|design engineer|service engineer|commissioning engineer|graduate engineer trainee|diploma engineer trainee|aerospace)\b", re.I)
NOISE = re.compile(r"\b(software|sales|marketing|accountant|finance|nurse|recruiter|human resources|HR|data scientist|web developer|IT support|customer support|project coordinator)\b", re.I)
STRONG = re.compile(r"\b(mechanical|mechatronics|manufacturing|robotics|thermal|HVAC|CFD|FEA|machining|automotive|piping|equipment|production|industrial|tooling)\b", re.I)
INDIA = re.compile(r"\b(india|bengaluru|bangalore|mumbai|pune|chennai|hyderabad|noida|gurugram|gurgaon|jaipur|ahmedabad|vadodara|kolkata|delhi|coimbatore|mysore|mysuru|surat|hosur|manesar|faridabad|mathura|sanand|tiruchirappalli|trivandrum|kochi|rajkot|nashik|jamshedpur)\b", re.I)
ENTRY = re.compile(r"\b(graduate|trainee|junior|associate|entry[- ]level|engineer i|engineer 1|fresher|early career)\b", re.I)
SENIOR = re.compile(r"\b(senior|sr\.?|staff|principal|manager|lead|director|head|specialist|expert|experienced)\b", re.I)
TAG_RULES = [
    ("Design / CAD",r"design|cad|tooling|product development|fea"),
    ("Manufacturing",r"manufactur|production|machining|weld|process|assembly"),
    ("Thermal / Fluids",r"thermal|hvac|fluid|refrigerat|piping|plumbing|cfd"),
    ("Automation / Robotics",r"robot|automation|mechatronic|control"),
    ("Automotive / Mobility",r"vehicle|automotive|mobility|homologation"),
    ("Quality / Maintenance",r"quality|maintenance|reliability|metrology|inspection"),
    ("Energy / Sustainability",r"energy|turbine|renewable|sustainab"),
    ("Materials / Research",r"material|research|laboratory|test"),
]
HOSTS={"greenhouse":"boards-api.greenhouse.io","lever":"api.lever.co","smartrecruiters":"api.smartrecruiters.com"}

def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", str(value or ""))).split())

def iso_date(value):
    try:
        if isinstance(value,(int,float)):
            return dt.datetime.fromtimestamp(value/1000,dt.timezone.utc).date().isoformat()
        return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except (ValueError,TypeError,OverflowError,OSError):
        return None

def allowed(url):
    if not isinstance(url,str): return False
    try:
        p=urlsplit(url)
        return p.scheme=="https" and bool(p.hostname) and not p.username and not p.password
    except ValueError: return False

def discipline(title, dept=""):
    text=title+" "+dept
    if not MECH.search(text) or (NOISE.search(title) and not STRONG.search(title)): return None
    for name, pattern in TAG_RULES:
        if re.search(pattern,text,re.I): return name
    return "Mechanical / General"

def region(loc, country=""):
    if str(country).upper() in ("IN","IND","INDIA") or INDIA.search(loc): return "India"
    if loc=="Location not specified": return "Unspecified"
    if re.search(r"\bremote\b",loc,re.I) and not re.search(r"[;,]",loc): return "Remote / check region"
    return "International"

def normalized(s, rec, previous=None, today=TODAY):
    typ=s["provider"]
    if typ=="greenhouse":
        title=clean(rec.get("title")); loc=clean((rec.get("location") or {}).get("name")); dept=" ".join(clean(j.get("name")) for j in (rec.get("departments") or []) if isinstance(j,dict))
        url=rec.get("absolute_url"); key=rec.get("id"); posted=None; updated=iso_date(rec.get("updated_at")); country=""
    elif typ=="lever":
        title=clean(rec.get("text")); c=rec.get("categories") or {}; loc=clean(c.get("location") or ", ".join(c.get("allLocations",[]))); dept=clean(c.get("team"))+" "+clean(c.get("department"))
        url=rec.get("hostedUrl"); key=rec.get("id"); posted=iso_date(rec.get("createdAt")); updated=None; country=clean(rec.get("country"))
    elif typ=="smartrecruiters":
        title=clean(rec.get("name")); c=rec.get("location") or {}; country=clean(c.get("country")); loc=", ".join(dict.fromkeys(clean(c.get(k)) for k in ("city","region","country") if c.get(k))); dept=clean((rec.get("department") or {}).get("label"))+" "+clean((rec.get("function") or {}).get("label"))
        key=rec.get("id"); posted=iso_date(rec.get("releasedDate")); updated=None
        url=rec.get("postingUrl") or rec.get("jobAdUrl") or ("https://jobs.smartrecruiters.com/"+quote(s["board"],safe="")+"/"+quote(str(key),safe=""))
    else: return None
    if not title or key is None or not allowed(url): return None
    tag=discipline(title,dept) or (previous or {}).get("category")
    if not tag: return None
    typ2="internships" if INTERN.search(title+" "+clean((rec.get("typeOfEmployment") or {}).get("label"))) else "jobs"
    loc=loc or (previous or {}).get("location") or "Location not specified"
    level="Internship / apprenticeship" if typ2=="internships" else "Graduate / entry level" if ENTRY.search(title) else "Experienced / senior" if SENIOR.search(title) else "Check experience requirements"
    description=f"{s['company']} has published this {tag.lower()} {'placement' if typ2=='internships' else 'role'}. Review the original posting for responsibilities, qualifications and application details."
    return {"id":s["id"]+":"+str(key),"sourceId":s["id"],"kind":typ2,"title":title,"company":s["company"],"location":loc,"region":region(loc,country),"category":tag,"level":level,"description":description,"url":url,"deadline":None,"deadlineNote":"","posted":posted,"updated":updated,"lastChecked":today,"lastSeen":today,"status":"feed","source":s["provider"]}

def get_json(url):
    if urlsplit(url).hostname not in HOSTS.values(): raise ValueError("unexpected API host")
    req=Request(url,headers={"Accept":"application/json","User-Agent":"MechToolHub-career-directory/5.1 (public posting links)"})
    for attempt in range(2):
        try:
            with urlopen(req,timeout=25) as resp:
                data=resp.read(15_000_001)
                if len(data)>15_000_000: raise ValueError("API response too large")
            return json.loads(data)
        except HTTPError as e:
            if attempt or e.code not in (429,500,502,503,504): raise
            try: wait=float(e.headers.get("Retry-After","3"))
            except (ValueError,TypeError): raise
            if wait>25: raise  # respect lengthy provider rate limits; mark source unavailable
            time.sleep(max(2,wait))
        except (URLError,TimeoutError):
            if attempt: raise
            time.sleep(2)


def fetch_board(s):
    token=quote(s["board"],safe="")
    if s["provider"]=="greenhouse":
        raw=get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs")
        if not isinstance(raw,dict) or not isinstance(raw.get("jobs"),list): raise ValueError("unexpected Greenhouse response")
        return raw["jobs"]
    if s["provider"]=="lever":
        # The public postings endpoint supports skip/limit.
        items=[]
        for offset in range(0,5000,100):
            rows=get_json(f"https://api.lever.co/v0/postings/{token}?"+urlencode({"mode":"json","skip":offset,"limit":100}))
            if not isinstance(rows,list): raise ValueError("unexpected Lever response")
            items.extend(rows)
            if len(rows)<100: return items
        raise ValueError("Lever pagination exceeded safety limit")
    if s["provider"]=="smartrecruiters":
        # Search per keyword to limit calls to large employers; every result page is requested.
        items={}
        for term in s.get("queries",["mechanical","manufacturing","engineer intern","apprentice","HVAC"]):
            for offset in range(0,2000,100):
                raw=get_json(f"https://api.smartrecruiters.com/v1/companies/{token}/postings?"+urlencode({"q":term,"limit":100,"offset":offset}))
                if not isinstance(raw,dict) or not isinstance(raw.get("content"),list): raise ValueError("unexpected SmartRecruiters response")
                rows=raw["content"]
                for r in rows:
                    if isinstance(r,dict) and r.get("id"): items[r["id"]]=r
                if len(rows)<100 or offset+len(rows)>=raw.get("totalFound",10**9): break
            else: raise ValueError("SmartRecruiters pagination exceeded safety limit")
        return list(items.values())
    raise ValueError("unknown provider")

def canonical_url(url):
    p=urlsplit(url)
    return p.hostname.lower()+p.path.rstrip("/").lower()

def keep(r,today=TODAY):
    if r.get("deadline"):
        if r["deadline"]<today: return False
        if r.get("sourceId","").startswith("manual:"): return True
    age=(dt.date.fromisoformat(today)-dt.date.fromisoformat(r.get("lastSeen") or r.get("lastChecked") or today)).days
    return age<=14

def merge(prior,sources,results,today=TODAY):
    old=prior.get("listings",[]); output=[]; reports=[]
    by_id={r["id"]:r for r in old}; by_url={canonical_url(r["url"]):r for r in old if allowed(r.get("url"))}
    for s,(rows,error) in zip(sources,results):
        if error:
            reports.append({"id":s["id"],"company":s["company"],"status":"unavailable","count":0})
            output.extend({**r,"status":"stale"} for r in old if r.get("sourceId")==s["id"] and keep(r,today))
        else:
            valid=[]
            for rec in rows:
                if not isinstance(rec,dict): continue
                key=rec.get("id")
                prior_item=by_id.get(s["id"]+":"+str(key))
                try: r=normalized(s,rec,prior_item,today)
                except (AttributeError,ValueError,TypeError,KeyError): continue
                if not r: continue
                prev=prior_item or by_url.get(canonical_url(r["url"]))
                if prev:
                    # Preserve explicitly researched deadlines and descriptive facts, never infer a closing date.
                    for k in ("deadline","deadlineNote","description","level","category","document"):
                        if prev.get(k): r[k]=prev[k]
                if keep(r,today): valid.append(r)
            output.extend(valid)
            reports.append({"id":s["id"],"company":s["company"],"status":"ok","count":len(valid)})
    configured={s["id"] for s in sources}
    output.extend(r for r in old if r.get("sourceId") not in configured and keep(r,today))
    dedup={}
    for r in output:
        key=canonical_url(r["url"])
        if key not in dedup or r["status"]=="feed": dedup[key]=r
    output=sorted(dedup.values(),key=lambda r:(r["region"]!="India",r["kind"],r["company"].casefold(),r["title"].casefold(),r["location"]))
    ok=sum(r["status"]=="ok" for r in reports)
    return {"meta":{"version":"5.1","snapshotDate":prior.get("meta",{}).get("snapshotDate",today),"lastDailyRun":NOW,"lastSuccessfulRun":NOW if ok else prior.get("meta",{}).get("lastSuccessfulRun"),"status":"updated" if ok==len(reports) else "partial" if ok else "failed","sourceCount":len(reports),"successfulSources":ok,"reports":reports},"listings":output}

def write_data(data):
    # Data repository only. Do not generate or change Netlify website files.
    path=ROOT/"data/careers.json"
    raw=json.dumps(data,ensure_ascii=False,indent=2)
    tmp=path.with_suffix(".json.tmp")
    tmp.write_text(raw+"\n",encoding="utf-8")
    tmp.replace(path)

def main():
    p=argparse.ArgumentParser();p.add_argument("--fixture",type=Path,help="Offline test input (never writes production data)");a=p.parse_args()
    sources=json.loads((ROOT/"scripts/career_sources.json").read_text())
    prior=json.loads((ROOT/"data/careers.json").read_text())
    if a.fixture:
        samples=json.loads(a.fixture.read_text())
        result=merge(prior,sources,[(samples.get(s["id"],[]),None) for s in sources]); print(json.dumps(result["meta"],indent=2));return
    def run(s):
        try: return fetch_board(s),None
        except Exception as e:
            print(f"{s['id']}: {type(e).__name__}: {e}",file=sys.stderr); return [],str(e)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(run,sources))
    data=merge(prior,sources,results);write_data(data)
    print(f"Published {len(data['listings'])} listings; {data['meta']['successfulSources']}/{len(sources)} sources refreshed.")
if __name__=="__main__": main()

#!/usr/bin/env python3
"""Keyless India career directory, using documented public employer posting APIs only."""
import argparse
import concurrent.futures
import datetime as dt
import html
import json
import re
import sys
import time
import threading
from urllib.error import HTTPError, URLError
from pathlib import Path
from urllib.parse import urlsplit, urlencode, quote
from urllib.request import Request, HTTPRedirectHandler, build_opener

ROOT = Path(__file__).resolve().parents[1]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TODAY = dt.datetime.now(IST).date().isoformat()
NOW = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
INTERN = re.compile(r"\b(?:interns?|internships?|apprentices?|apprenticeships?|co[- ]?op|industrial placement|student placement|industrial training|industrial trainee|summer trainee|student trainee)\b", re.I)
ENTRY = re.compile(r"\b(?:graduate|trainee|junior|associate|entry[- ]level|engineer i|engineer 1|fresher|early career|diploma|technician trainee)\b", re.I)
SENIOR = re.compile(r"\b(?:senior|sr\.?|staff|principal|manager|lead|director|head|specialist|expert|experienced)\b", re.I)
# Explicit physical-engineering signals; generic terms (e.g., QA, design, engineer)
# require technical context from the department or published job description.
STRONG = re.compile(r"\b(?:mechanic(?:al|s)?|mechatronic[s]?|fitter|turner|toolmaker|draughtsman|draughtsperson|manufactur(?:ing|e)|machin(?:ing|ist|ery)|mechanisation|mechanization|robotic[s]?|thermal|HVAC|MEP|PHE|refrigeration|plumbing|piping|pipe|turbine|CAD|CAM|CAE|CFD|FEA|FEM|tooling|automotive|vehicle|welding|fabrication|metrology|homologation|aerospace|aeronautical|hydraulic[s]?|pneumatic[s]?|thermodynamic[s]?|CNC|3D[- ]?print(?:ing)?|additive manufacturing|injection mould(?:ing)?|injection mold(?:ing)?|sheet metal|industrial engineering|industrial automation|mechanical maintenance|pressure vessel|heat exchanger|boiler|rotating equipment|static equipment|NDT|fluid power|mechanical engg|plant 3D|solidworks|creo|catia|ansys|revit mep|GD&T)\b", re.I)
DETAIL_EVIDENCE = re.compile(r"\b(?:mechanical (?:engineering|design|systems?|engg|components?|hardware|equipment|assembl(?:y|ies))|mechatronics|manufacturing (?:engineering|process(?:es)?|equipment|operations?)|automotive engineering|aerospace engineering|industrial engineering|machining|CNC|CAD|CAE|CFD|FEA|HVAC|MEP|piping|weld(?:ing)?|fabrication|robotic (?:systems?|hardware)|thermodynamics|3D[- ]?print(?:ing)?|injection moulding|injection molding|sheet metal|tooling|mechanical drawings|agricultural machinery|mechanisation|mechanization|hydraulics|pneumatics|heat exchanger|pressure vessel|SolidWorks|CATIA|Creo|ANSYS|metrology|NDT|GD&T|physical prototypes?|plant maintenance)\b",re.I)
GENERIC = re.compile(r"\b(?:engineer(?:ing)?|designer|drafter|draftsman|technician|technologist|trainee|interns?|internships?|apprentices?|apprenticeships?|fitter|operator|inspection|maintenance|reliability|quality|production|process|hardware|commissioning|validation|simulation|industrialization|industrialisation|product development|research|R&D|project manager|plant|tool|workshop|shopfloor|supplier development|test|GET|DET|Draughtsman|Draughtsperson)\b", re.I)
NOISE = re.compile(r"\b(?:software|sales|marketing|accountant|finance|legal|nurse|recruiter|human resources|HR|data scientist|data engineer|web developer|IT support|customer support|content|video|copywriter|graphic design|UI|UX|frontend|backend|full[- ]stack|cybersecurity|cloud engineer|devops|business analyst|product manager|administration|administrative|account manager|machine learning|AI evaluator|QA automation|electrical engineer|electronics engineer|firmware engineer|chemical engineer|civil engineer)\b", re.I)
# A clearly named mechanical/physical-engineering position may be multidisciplinary.
EXPLICIT = re.compile(r"\b(?:mechanical|mechatronics|manufacturing|HVAC|piping|CAD|CFD|FEA|automotive|aerospace|robotics|machining|industrial automation|welding|fabrication)\b", re.I)
INDIA_LOC = re.compile(r"\b(?:india|bengaluru|bangalore|mumbai|bombay|pune|chennai|madras|hyderabad|noida|gurugram|gurgaon|jaipur|ahmedabad|vadodara|baroda|kolkata|calcutta|delhi|coimbatore|mysore|mysuru|surat|hosur|manesar|faridabad|mathura|sanand|tiruchirappalli|trichy|trivandrum|thiruvananthapuram|kochi|cochin|rajkot|nashik|jamshedpur|jammu|srinagar|sonipat|sonepat|gandhinagar|gandhidham|bharuch|anand|halol|aurangabad|chhatrapati sambhajinagar|nagpur|indore|bhopal|ludhiana|chandigarh|mohali|lucknow|kanpur|varanasi|patna|bhubaneswar|cuttack|rourkela|raipur|bhilai|ranchi|guwahati|visakhapatnam|vizag|vijayawada|tirupati|belagavi|belgaum|hubli|dharwad|mangaluru|mangalore|tumakuru|tumkur|bommasandra|hoskote|sriperumbudur|pithampur|bhiwadi|neemrana|alwar|panipat|rewari|bawal|bahadurgarh|rohtak|haridwar|dehradun|rudrapur|puducherry|pondicherry|kerala|karnataka|maharashtra|gujarat|rajasthan|haryana|punjab|uttar pradesh|madhya pradesh|tamil nadu|telangana|andhra pradesh|odisha|orissa|west bengal|uttarakhand|himachal pradesh|chhattisgarh|jharkhand|bihar|assam|goa|sikkim|tripura|manipur|mizoram|meghalaya|nagaland|arunachal pradesh)\b", re.I)
FOREIGN_LOC = re.compile(r"\b(?:united states|usa|united kingdom|uk|pakistan|saudi arabia|uae|dubai|qatar|kuwait|oman|bahrain|singapore|malaysia|vietnam|thailand|germany|france|sweden|canada|australia|new zealand|sri lanka|bangladesh|china|japan|south korea|netherlands|new york|indiana|ohio|texas|california)\b", re.I)
# Explicit overseas job destination in title rather than employer's recruiting office.
OVERSEAS_TITLE = re.compile(r"(?:\(|\[|\s[-–—]\s|\b(?:based|located)\s+in\s+)(?:saudi arabia|uae|dubai|qatar|kuwait|oman|bahrain|united states|usa|uk|united kingdom|singapore|malaysia|germany|canada|australia)\b", re.I)
TAG_RULES = [
    ("Design / CAD",r"\b(?:design|cad|cae|fea|fem|draft(?:er|ing)|tooling|solidworks|catia|creo|ansys|product development)\b"),
    ("Manufacturing",r"manufactur|production|machin|weld|fabricat|process|assembly|3d[- ]?print|industrialization|industrialisation|cnc|fitter|shopfloor"),
    ("Thermal / Fluids",r"thermal|hvac|fluid|refrigerat|piping|plumbing|\bmep\b|\bphe\b|cfd|boiler|heat exchanger|pump|hydraulic"),
    ("Automation / Robotics",r"robot|automation|mechatronic"),
    ("Automotive / Mobility",r"vehicle|automotive|mobility|homologation|aerospace|aeronautical"),
    ("Quality / Maintenance",r"quality|maintenance|reliability|metrology|inspection|validation|\bndt\b"),
    ("Energy / Sustainability",r"energy|turbine|renewable|sustainab|power plant"),
    ("Materials / Research",r"material|research|laboratory|test|simulation"),
]
HOSTS={"greenhouse":"boards-api.greenhouse.io","lever":"api.lever.co","smartrecruiters":"api.smartrecruiters.com","ashby":"api.ashbyhq.com","workable":"www.workable.com"}
API_HOSTS=set(HOSTS.values())|{"apply.workable.com","workable.com"}

def clean(value):
    if not isinstance(value,(str,int,float)): return ""
    # Unescape before stripping escaped markup; normalize but never publish full job descriptions.
    return " ".join(re.sub(r"<[^>]+>"," ",html.unescape(str(value))).split())

def obj(value):
    return value if isinstance(value,dict) else {}

def as_list(value):
    return value if isinstance(value,list) else []

def join(*values):
    return ", ".join(dict.fromkeys(clean(v) for v in values if clean(v)))

def iso_date(value):
    try:
        if isinstance(value,(int,float)):
            return dt.datetime.fromtimestamp(value/1000,dt.timezone.utc).date().isoformat()
        return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except (ValueError,TypeError,OverflowError,OSError): return None

def allowed(url):
    if not isinstance(url,str): return False
    try:
        u=urlsplit(url)
        return u.scheme=="https" and bool(u.hostname) and not u.username and not u.password and len(url)<=2048
    except ValueError: return False

def is_india(loc,country=""):
    # A structured country supplied by an employer is stronger than city-name inference.
    c=clean(country).upper()
    if c: return c in ("IN","IND","INDIA","REPUBLIC OF INDIA")
    if not loc or not INDIA_LOC.search(loc): return False
    if FOREIGN_LOC.search(loc) and not re.search(r"\bIndia\b",loc,re.I): return False
    if re.search(r",\s*(?:US|GB|CA|AU|AE|SA|SG|MY|PK|CN|JP|DE|FR)\s*$",loc,re.I) and not re.search(r"\bIndia\b",loc,re.I): return False
    return True

def india_location(pairs):
    for loc,country in pairs:
        loc=clean(loc)
        if is_india(loc,country):
            if not loc: return "India (city not specified)"
            if clean(country) and not re.search(r"\bIndia\b",loc,re.I) and not INDIA_LOC.search(loc):
                return join(loc,"India")
            return loc
    return None

def discipline(title,dept="",description=""):
    if re.search(r"\b(?:software|frontend|backend|full[- ]stack|firmware|machine learning|AI evaluator)\b",title,re.I) and not re.search(r"\b(?:mechanical|mechatronics|manufacturing|CAD|CAE|CFD|FEA|HVAC|piping|machining|tooling)\b",title,re.I):
        return None
    if NOISE.search(title) and not EXPLICIT.search(title):
        return None
    # A generic design, test, quality, process, hardware, graduate/trainee or intern
    # role qualifies only with mechanical-domain evidence, never just "engineer".
    title_or_dept=title+" "+dept
    direct=STRONG.search(title_or_dept)
    qualified=GENERIC.search(title) and DETAIL_EVIDENCE.search(description)
    # Multidisciplinary placements sometimes list branches as single words.
    if INTERN.search(title) and re.search(r"\b(?:field|discipline|degree|branch|students|interns)\b.{0,150}\bmechanical\b",description,re.I):
        qualified=True
    if not (direct or qualified): return None
    # If the title identifies a nontechnical position, the employer's department alone is not sufficient.
    if not GENERIC.search(title) and not STRONG.search(title): return None
    for source in (title,dept,description):
        for name,pattern in TAG_RULES:
            if re.search(pattern,source,re.I): return name
    return "Mechanical / General"

def level_for(title,kind,experience=""):
    if kind=="internships": return "Internship / apprenticeship"
    if SENIOR.search(title) or re.search(r"\b(?:mid[- ]senior|senior|executive|director)\b",experience,re.I): return "Experienced / senior"
    if re.search(r"\b(?:entry level|associate|internship)\b",experience,re.I) or ENTRY.search(title): return "Graduate / entry level"
    return "Check experience requirements"

def smart_fields(rec):
    d=obj(rec.get("department")); f=obj(rec.get("function")); employment=obj(rec.get("typeOfEmployment")); exp=obj(rec.get("experienceLevel"))
    dept=join(d.get("label"),f.get("label"))
    sections=obj(obj(rec.get("jobAd")).get("sections"))
    body=join(obj(sections.get("jobDescription")).get("text"),obj(sections.get("qualifications")).get("text"))
    return dept,body,clean(employment.get("label")),clean(exp.get("label"))

def normalized(s,rec,previous=None,today=TODAY):
    typ=s["provider"]; dept=body=employment=experience=""; posted=updated=None; pairs=[]
    if typ=="greenhouse":
        title=clean(rec.get("title")); pairs=[(obj(rec.get("location")).get("name"),"")]
        dept=join(*[obj(j).get("name") for j in as_list(rec.get("departments"))])
        body=clean(rec.get("content")); url=rec.get("absolute_url"); key=rec.get("id"); updated=iso_date(rec.get("updated_at"))
    elif typ=="lever":
        title=clean(rec.get("text")); c=obj(rec.get("categories")); dept=join(c.get("team"),c.get("department")); employment=clean(c.get("commitment"))
        body=join(rec.get("descriptionPlain"),rec.get("additionalPlain"),*[obj(x).get("content") for x in as_list(rec.get("lists"))])
        country=rec.get("country"); pairs=[(c.get("location"),country)]+[(x,"") for x in as_list(c.get("allLocations")) if x!=c.get("location")]
        url=rec.get("hostedUrl"); key=rec.get("id"); posted=iso_date(rec.get("createdAt"))
    elif typ=="smartrecruiters":
        title=clean(rec.get("name")); c=obj(rec.get("location")); country=c.get("country")
        pairs=[(join(c.get("city"),c.get("region"),"India" if clean(country).upper() in ("IN","IND","INDIA") else country),country)]
        dept,body,employment,experience=smart_fields(rec)
        key=rec.get("id"); posted=iso_date(rec.get("releasedDate"))
        url=rec.get("postingUrl") or rec.get("jobAdUrl") or ("https://jobs.smartrecruiters.com/"+quote(s["board"],safe="")+"/"+quote(str(key),safe=""))
    elif typ=="ashby":
        if rec.get("isListed") is False: return None
        title=clean(rec.get("title")); dept=join(rec.get("department"),rec.get("team")); employment=clean(rec.get("employmentType")); body=clean(rec.get("descriptionPlain") or rec.get("descriptionHtml"))
        a=obj(obj(rec.get("address")).get("postalAddress")); pairs=[(rec.get("location") or join(a.get("addressLocality"),a.get("addressRegion"),a.get("addressCountry")),a.get("addressCountry"))]
        for item in as_list(rec.get("secondaryLocations")):
            x=obj(item); a=obj(x.get("address")); pairs.append((x.get("location") or join(a.get("addressLocality"),a.get("addressRegion"),a.get("addressCountry")),a.get("addressCountry")))
        url=rec.get("jobUrl"); key=rec.get("id") or (urlsplit(url).path.rstrip("/").split("/")[-1] if allowed(url) else None); posted=iso_date(rec.get("publishedAt"))
    elif typ=="workable":
        if rec.get("state") in ("draft","archived","closed","internal","confidential"): return None
        title=clean(rec.get("title")); dept=join(rec.get("department"),rec.get("function")); employment=clean(rec.get("employment_type")); experience=clean(rec.get("experience")); body=join(rec.get("description"),rec.get("full_description"),rec.get("requirements"))
        c=obj(rec.get("location")); country=rec.get("country") or c.get("country_code") or c.get("country_name") or c.get("country")
        loc=join(rec.get("city") or c.get("city"),rec.get("state") or c.get("region"),country) or clean(rec.get("location"))
        pairs=[(loc,country)]
        for item in as_list(rec.get("locations")):
            a=obj(item); code=a.get("country_code") or a.get("country_name") or a.get("country")
            pairs.append((join(a.get("city"),a.get("region") or a.get("state_code"),a.get("country_name") or code),code))
        key=rec.get("shortcode") or rec.get("code") or rec.get("id")
        url=next((v for v in (rec.get("shortlink"),rec.get("application_url"),rec.get("url")) if allowed(v)),None)
        if not url and key: url=f"https://apply.workable.com/{quote(s['board'],safe='')}/j/{quote(str(key),safe='')}/"
        posted=iso_date(rec.get("published_on"))
    else: return None
    if not title or key is None or not allowed(url) or OVERSEAS_TITLE.search(title): return None
    loc=india_location(pairs)
    if not loc: return None
    tag=discipline(title,dept,body)
    # Details may have timed out or been budgeted; preserve a still-listed, previously
    # classified exact posting only if its title is unchanged and its location remains India.
    if not tag and rec.get("_detail_unavailable") and previous and previous.get("title")==title and previous.get("region")=="India":
        tag=previous.get("category")
    if not tag: return None
    typ2="internships" if INTERN.search(title+" "+employment) else "jobs"
    level=level_for(title,typ2,experience)
    description=f"{s['company']} lists this {tag.lower()} {'placement' if typ2=='internships' else 'role'} in India. Review the employer posting for responsibilities, requirements and application information."
    return {"id":s["id"]+":"+str(key),"sourceId":s["id"],"kind":typ2,"title":title,"company":s["company"],"location":loc,"region":"India","category":tag,"level":level,"description":description,"url":url,"deadline":None,"deadlineNote":"","posted":posted,"updated":updated,"lastChecked":today,"lastSeen":today,"status":"feed","source":typ}

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        p=urlsplit(newurl)
        if p.scheme!="https" or p.hostname not in API_HOSTS or p.username or p.password: raise ValueError("unexpected API redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
# Limit request starts per provider across worker threads; avoid bursts.
HOST_LOCK=threading.Lock()
NEXT_START={}
def throttle(host):
    gap=1.0 if host in {"www.workable.com","apply.workable.com","workable.com"} else 0.25
    with HOST_LOCK:
        wait=max(0.0,NEXT_START.get(host,0)-time.monotonic())
        NEXT_START[host]=time.monotonic()+wait+gap
    if wait: time.sleep(wait)
OPENER=build_opener(SafeRedirect())
def get_json(url,detail=False):
    p=urlsplit(url)
    if p.scheme!="https" or p.hostname not in API_HOSTS: raise ValueError("unexpected API host")
    req=Request(url,headers={"Accept":"application/json","User-Agent":"MechToolHub-career-directory/5.4 (public posting links)"})
    for attempt in range(1 if detail else 2):
        try:
            throttle(p.hostname)
            with OPENER.open(req,timeout=9 if detail else 20) as resp:
                data=resp.read(20_000_001)
                if len(data)>20_000_000: raise ValueError("API response too large")
            return json.loads(data)
        except HTTPError as e:
            if detail or attempt or e.code not in (429,500,502,503,504): raise
            try: wait=float(e.headers.get("Retry-After","3"))
            except (ValueError,TypeError): raise
            if wait>20: raise
            time.sleep(max(2,wait))
        except (URLError,TimeoutError):
            if detail or attempt: raise
            time.sleep(2)

def fetch_smart(s,token):
    # The documented country filter targets all India postings, not just five queries.
    url=f"https://api.smartrecruiters.com/v1/companies/{token}/postings"
    rows=[]; ids=set(); offset=0; country="in"
    while offset<10000:
        raw=get_json(url+"?"+urlencode({"country":country,"limit":100,"offset":offset}))
        if not isinstance(raw,dict) or not isinstance(raw.get("content"),list): raise ValueError("unexpected SmartRecruiters response")
        batch=raw["content"]
        if not batch and offset==0 and country=="in":
            # Both case variants appear in the provider's examples; try uppercase once for a zero result.
            country="IN"; continue
        total=raw.get("totalFound")
        if not batch:
            if isinstance(total,int) and offset<total: raise ValueError("incomplete posting page")
            break
        before=len(ids)
        for rec in batch:
            if isinstance(rec,dict) and rec.get("id") is not None and str(rec["id"]) not in ids:
                ids.add(str(rec["id"])); rows.append(rec)
        if len(ids)==before: raise ValueError("repeated SmartRecruiters page")
        offset+=len(batch)
        if isinstance(total,int) and offset>=total: break
        if not isinstance(total,int) and len(batch)<100: break
    else: raise ValueError("SmartRecruiters pagination exceeded safety limit")
    # Prioritise unknown internships and trainee roles for details. Cap per employer
    # and time to avoid excessive requests on public APIs and the existing 25m workflow.
    candidates=[]
    for rec in rows:
        title=clean(rec.get("name")); c=obj(rec.get("location")); dept,body,employment,experience=smart_fields(rec)
        if is_india(join(c.get("city"),c.get("region")),c.get("country")) and not discipline(title,dept,body) and GENERIC.search(title) and not (NOISE.search(title) and not EXPLICIT.search(title)):
            rec["_detail_unavailable"]=True; candidates.append(rec)
    candidates.sort(key=lambda r:(not bool(INTERN.search(clean(r.get("name"))+" "+smart_fields(r)[2])),not bool(ENTRY.search(clean(r.get("name")))), -int((iso_date(r.get("releasedDate")) or "1900-01-01").replace("-",""))))
    start=time.monotonic()
    for rec in candidates[:24]:
        if time.monotonic()-start>40: break
        try:
            detail=get_json(url+"/"+quote(str(rec["id"]),safe=""),detail=True)
            if isinstance(detail,dict) and isinstance(detail.get("jobAd"),dict):
                rec["jobAd"]=detail["jobAd"]
                for field in ("typeOfEmployment","experienceLevel","department","function"):
                    if detail.get(field): rec[field]=detail[field]
                rec.pop("_detail_unavailable",None)
        except (HTTPError,URLError,TimeoutError,ValueError) as e:
            if isinstance(e,HTTPError) and e.code==404: continue
            # Do not keep hammering a temporarily unavailable or rate-limited detail endpoint.
            break
    return rows

def fetch_board(s):
    token=quote(s["board"],safe="")
    if s["provider"]=="greenhouse":
        url=f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs"
        try: raw=get_json(url+"?content=true")
        except ValueError as e:
            if "too large" not in str(e): raise
            raw=get_json(url)
        if not isinstance(raw,dict) or not isinstance(raw.get("jobs"),list): raise ValueError("unexpected Greenhouse response")
        return raw["jobs"]
    if s["provider"]=="lever":
        items=[]; ids=set()
        for offset in range(0,5000,100):
            rows=get_json(f"https://api.lever.co/v0/postings/{token}?"+urlencode({"mode":"json","skip":offset,"limit":100}))
            if not isinstance(rows,list): raise ValueError("unexpected Lever response")
            if not rows: return items
            before=len(ids)
            for rec in rows:
                if isinstance(rec,dict) and rec.get("id") not in ids:
                    ids.add(rec.get("id")); items.append(rec)
            if len(ids)==before: raise ValueError("repeated Lever page")
            if len(rows)<100: return items
        raise ValueError("Lever pagination exceeded safety limit")
    if s["provider"]=="smartrecruiters": return fetch_smart(s,token)
    if s["provider"]=="ashby":
        raw=get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}")
        if not isinstance(raw,dict) or not isinstance(raw.get("jobs"),list): raise ValueError("unexpected Ashby response")
        return [r for r in raw["jobs"] if isinstance(r,dict) and r.get("isListed") is not False]
    if s["provider"]=="workable":
        raw=get_json(f"https://www.workable.com/api/accounts/{token}?details=true")
        if not isinstance(raw,dict) or not isinstance(raw.get("jobs"),list): raise ValueError("unexpected Workable response")
        return raw["jobs"]
    raise ValueError("unknown provider")

def canonical_url(url):
    p=urlsplit(url)
    return p.hostname.lower()+p.path.rstrip("/").lower()

def keep(r,today=TODAY):
    if r.get("deadline"):
        if r["deadline"]<today: return False
        if r.get("sourceId","").startswith("manual:"): return True
    last=r.get("lastSeen") or r.get("lastChecked") or today
    try: return (dt.date.fromisoformat(today)-dt.date.fromisoformat(last)).days<=14
    except (ValueError,TypeError): return False

def old_india(r):
    if r.get("region")!="India" or not r.get("location") or re.match(r"location(?:\s+not specified|\s*:\s*check)",r["location"],re.I): return False
    if r.get("source")=="smartrecruiters":
        code=re.search(r",\s*([a-z]{2})\s*$",r["location"],re.I)
        if code and code[1].upper()!="IN":return False
    return not OVERSEAS_TITLE.search(r.get("title",""))

def merge(prior,sources,results,today=TODAY):
    old=[r for r in prior.get("listings",[]) if isinstance(r,dict) and allowed(r.get("url")) and old_india(r)]
    output=[]; reports=[]; by_id={r["id"]:r for r in old}; by_url={canonical_url(r["url"]):r for r in old}
    for s,(rows,error) in zip(sources,results):
        if error:
            cached=[{**r,"status":"stale"} for r in old if r.get("sourceId")==s["id"] and keep(r,today)]
            reports.append({"id":s["id"],"company":s["company"],"status":"unavailable","count":len(cached)})
            output.extend(cached)
        else:
            valid=[]
            for rec in rows:
                if not isinstance(rec,dict): continue
                key=rec.get("id") or rec.get("shortcode") or rec.get("code")
                prior_item=by_id.get(s["id"]+":"+str(key))
                try: r=normalized(s,rec,prior_item,today)
                except (AttributeError,ValueError,TypeError,KeyError): continue
                if not r: continue
                prev=by_id.get(r["id"]) or by_url.get(canonical_url(r["url"]))
                if prev:
                    # Only preserve explicit verified dates and manually researched descriptions;
                    # do not preserve obsolete classifications from prior automated runs.
                    for k in ("deadline","deadlineNote","document"):
                        if prev.get(k): r[k]=prev[k]
                    if prev.get("status")=="snapshot" and prev.get("description"): r["description"]=prev["description"]
                if keep(r,today): valid.append(r)
            output.extend(valid)
            reports.append({"id":s["id"],"company":s["company"],"status":"ok","count":len(valid)})
    configured={s["id"] for s in sources}
    output.extend(r for r in old if r.get("sourceId") not in configured and keep(r,today))
    dedup={}
    for r in output:
        key=canonical_url(r["url"])
        if r.get("source")=="smartrecruiters" and r.get("id","").startswith("smartrecruiters:"):
            key="smartrecruiters:"+r["id"].rsplit(":",1)[-1]
        if key not in dedup or r["status"]=="feed": dedup[key]=r
    output=sorted(dedup.values(),key=lambda r:(r["kind"],r.get("deadline") or "9999-12-31",r["company"].casefold(),r["title"].casefold(),r["location"]))
    ok=sum(r["status"]=="ok" for r in reports)
    return {"meta":{"version":"5.4","snapshotDate":prior.get("meta",{}).get("snapshotDate",today),"lastDailyRun":NOW,"lastSuccessfulRun":NOW if ok else prior.get("meta",{}).get("lastSuccessfulRun"),"status":"updated" if ok==len(reports) else "partial" if ok else "failed","sourceCount":len(reports),"successfulSources":ok,"reports":reports,"indiaInternships":sum(r["kind"]=="internships" for r in output),"indiaJobs":sum(r["kind"]=="jobs" for r in output)},"listings":output}

def write_data(data):
    path=ROOT/"data/careers.json";tmp=path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");tmp.replace(path)

def main():
    p=argparse.ArgumentParser();p.add_argument("--fixture",type=Path,help="Offline test input (never writes production data)");a=p.parse_args()
    sources=json.loads((ROOT/"scripts/career_sources.json").read_text())
    prior=json.loads((ROOT/"data/careers.json").read_text())
    if a.fixture:
        samples=json.loads(a.fixture.read_text())
        result=merge(prior,sources,[(samples.get(s["id"],[]),None) for s in sources]);print(json.dumps(result["meta"],indent=2));return
    def run(s):
        try: return fetch_board(s),None
        except Exception as e:
            print(f"{s['id']}: {type(e).__name__}: {e}",file=sys.stderr);return [],str(e)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(run,sources))
    data=merge(prior,sources,results);write_data(data)
    m=data["meta"]
    print(f"Published {m['indiaInternships']} India internships and {m['indiaJobs']} India jobs; {m['successfulSources']}/{len(sources)} sources refreshed.")
if __name__=="__main__": main()

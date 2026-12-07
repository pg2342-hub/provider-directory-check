"""Exploration: what the Humana Plan-Net server exposes (plans, networks, search params). Writes out/explore/."""
import json, os, sys, urllib.parse
from pdc.http import get_json

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://fhir.humana.com/api"
OUT = "out/explore"
os.makedirs(OUT, exist_ok=True)

def save(name, obj):
    json.dump(obj, open(os.path.join(OUT, name), "w"), indent=1)

def get(path, **p):
    url = BASE + "/" + path + ("?" + urllib.parse.urlencode(p) if p else "")
    try:
        return get_json(url, timeout=90)
    except Exception as e:
        return {"_error": str(e), "_url": url}

cap = get("metadata")
rest = cap.get("rest", [{}])[0] if "rest" in cap else {}
save("capability_search_params.json", {r["type"]: [s["name"] for s in r.get("searchParam", [])] for r in rest.get("resource", [])})
ip = get("InsurancePlan", _count=50, name="Gold Plus")
save("insuranceplan_goldplus.json", ip)
summ = []
for e in ip.get("entry", []):
    r = e["resource"]
    summ.append({"id": r["id"], "name": r.get("name"), "ident": [i.get("value") for i in r.get("identifier", [])],
                 "network": [n.get("reference") for n in r.get("network", [])],
                 "coverageArea": [c.get("reference") for c in r.get("coverageArea", [])][:5],
                 "plan_network": [n.get("reference") for p in r.get("plan", []) for n in p.get("network", [])][:5]})
save("goldplus_summary.json", summ)
pr = get("PractitionerRole", _count=3)
save("practitionerrole_sample.json", pr)
loc = get("Location", _count=3, **{"address-postalcode": "33607"})
save("location_33607.json", loc)
loc2 = get("Location", _count=3, **{"address-city": "Tampa"})
save("location_tampa.json", loc2)
org = get("Organization", _count=5, type="ntwk")
save("network_orgs.json", org)
print(json.dumps({"plans": len(summ), "pr_total": pr.get("total"), "loc_zip_total": loc.get("total"),
                  "loc_city_total": loc2.get("total"), "net_total": org.get("total"),
                  "errors": [x.get("_error") for x in (ip, pr, loc, loc2, org) if "_error" in x]}, indent=1))

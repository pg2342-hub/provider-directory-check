import json, os, collections, urllib.parse
from pdc.http import get_json
BASE = "https://fhir.humana.com/api"
OUT = "out/explore"
def get(path, **p):
    url = BASE + "/" + path + ("?" + urllib.parse.urlencode(p, doseq=True) if p else "")
    try:
        return get_json(url, timeout=120)
    except Exception as e:
        return {"_error": str(e), "_url": url}
res = {}
ip = get("InsurancePlan", _count=20)
res["ip_first"] = [{"id": e["resource"]["id"], "name": e["resource"].get("name"),
                    "ident": [i.get("value") for i in e["resource"].get("identifier", [])],
                    "type": e["resource"].get("type"),
                    "network": e["resource"].get("network"),
                    "coverageArea": e["resource"].get("coverageArea"),
                    "plan": e["resource"].get("plan")} for e in ip.get("entry", [])][:4]
ip2 = get("InsurancePlan", **{"name:contains": "Gold Plus", "_count": 50})
res["ip_goldplus_total"] = ip2.get("total"); res["ip_goldplus_err"] = ip2.get("_error")
res["ip_goldplus"] = [(e["resource"].get("name"), [i.get("value") for i in e["resource"].get("identifier", [])],
                       [n.get("display") or n.get("reference") for n in e["resource"].get("network", [])])
                      for e in ip2.get("entry", [])]
ipfl = get("InsurancePlan", **{"address-state": "FL", "_count": 5})
res["ip_fl_total"] = ipfl.get("total"); res["ip_fl_err"] = ipfl.get("_error")
loc = get("Location", **{"address-postalcode": "33607", "_count": 50})
lids = [e["resource"]["id"] for e in loc.get("entry", [])][:20]
pr = get("PractitionerRole", location=",".join("Location/" + x for x in lids), _count=100, _include="PractitionerRole:practitioner")
res["pr_total_20locs"] = pr.get("total"); res["pr_err"] = pr.get("_error")
nets = collections.Counter(); spec = 0; n = 0; prs = []; practs = []
for e in pr.get("entry", []):
    r = e["resource"]
    if r["resourceType"] == "PractitionerRole":
        n += 1
        for x in r.get("extension", []):
            if x["url"].endswith("network-reference"):
                nets[x["valueReference"].get("display")] += 1
        spec += 1 if r.get("specialty") else 0
        if len(prs) < 2 and r.get("specialty"): prs.append(r)
    elif r["resourceType"] == "Practitioner" and len(practs) < 2:
        practs.append(r)
res["roles_on_page"] = n; res["with_specialty"] = spec; res["networks_on_page"] = nets.most_common(40)
res["role_examples"] = prs; res["pract_examples"] = practs
json.dump(res, open(os.path.join(OUT, "explore2.json"), "w"), indent=1)
print("ok")

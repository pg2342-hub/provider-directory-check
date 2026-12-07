"""Rebuild out/queue.json and out/summary.json from the saved pull and Claude verdicts, with no network calls."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pdc import checks, report

ls = json.load(open("out/listings.json"))
nv = json.load(open("out/nppes.json"))
judged = json.load(open("out/judged.json"))
old = json.load(open("out/summary.json"))
meta = {k: old[k] for k in ("source", "zips", "city", "state", "label", "network", "pulled_on")}
flags, amb, unconf = checks.run(ls, nv)
meta["listings_sent_to_claude"] = len(amb)
q, s = report.build(ls, flags, judged, meta, unconf)
json.dump(q, open("out/queue.json", "w"), indent=1)
json.dump(s, open("out/summary.json", "w"), indent=1)
print(json.dumps({k: s[k] for k in ("flagged_listings", "high_severity_listings", "queued_medium_or_high", "behavioral_flagged", "by_code")}, indent=1))

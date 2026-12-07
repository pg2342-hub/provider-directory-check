"""Merge code flags and Claude verdicts into the review queue and the demo summary."""
import json
from collections import Counter
from .checks import priority
from .taxonomy import is_behavioral

FIELD_CODE = {"address": ("ADDRESS_DIFFERS", 2), "name": ("NAME_DIFFERS", 3), "specialty": ("SPECIALTY_DIFFERS", 2)}


def build(listings, flags, judged, meta):
    by_id = {l["listing_id"]: l for l in listings}
    jres = (judged or {}).get("results", {})
    verdicts = Counter()
    for r in jres.values():
        verdicts[(r["field"], r["verdict"])] += 1
        if r["verdict"] == "likely_wrong":
            code, sev = FIELD_CODE[r["field"]]
            flags.setdefault(r["listing_id"], []).append({"code": code, "sev": sev, "why": r["reason"], "by": "claude"})
        elif r["verdict"] == "unclear":
            flags.setdefault(r["listing_id"], []).append({"code": r["field"].upper() + "_UNCLEAR", "sev": 1, "why": r["reason"], "by": "claude"})
    queue = []
    for lid, fl in flags.items():
        if not fl:
            continue
        l = by_id[lid]
        queue.append({"listing_id": lid, "npi": l["npi"], "name": l["name"]["text"],
                      "specialty": (l["specialty_text"] or l["taxonomy"] or [""])[0],
                      "behavioral": is_behavioral(l["taxonomy"], l["specialty_text"]),
                      "address": f"{l['address']['line']}, {l['address']['city']} {l['address']['state']} {l['address']['zip']}",
                      "phone": l["phone"], "flags": fl, "priority": priority(l, fl)})
    queue.sort(key=lambda q: -q["priority"])
    bh_total = sum(1 for l in listings if is_behavioral(l["taxonomy"], l["specialty_text"]))
    codes = Counter(f["code"] for q in queue for f in q["flags"])
    summary = {**meta,
               "listings": len(listings),
               "clinicians": len({l["npi"] for l in listings if l["npi"]}),
               "flagged_listings": len(queue),
               "high_severity_listings": sum(1 for q in queue if max(f["sev"] for f in q["flags"]) >= 3),
               "behavioral_listings": bh_total,
               "behavioral_flagged": sum(1 for q in queue if q["behavioral"]),
               "by_code": dict(codes.most_common()),
               "claude_reviewed": len(jres),
               "claude_verdicts": {f"{k[0]}:{k[1]}": v for k, v in verdicts.items()},
               "claude_usage": (judged or {}).get("usage")}
    return queue, summary

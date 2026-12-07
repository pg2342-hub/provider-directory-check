"""Merge code flags and Claude verdicts into the review queue and the demo summary."""
import json
from collections import Counter
from .checks import priority
from .taxonomy import is_behavioral

FIELD_CODE = {"location": ("LIKELY_MOVED", 3), "name": ("NAME_DIFFERS", 2), "specialty": ("WRONG_SPECIALTY", 3)}


def _toll_free(phone):
    d = "".join(c for c in (phone or "") if c.isdigit())[-10:]
    return d[:3] in ("800", "833", "844", "855", "866", "877", "888")


def build(listings, flags, judged, meta, unconfirmed=()):
    by_id = {l["listing_id"]: l for l in listings}
    jres = (judged or {}).get("results", {})
    verdicts = Counter()
    for r in jres.values():
        verdicts[(r["field"], r["verdict"])] += 1
        for lid in r["listing_ids"]:
            if r["verdict"] == "likely_wrong" and r["field"] == "location" and _toll_free(by_id[lid]["phone"]):
                flags.setdefault(lid, []).append({"code": "LOCATION_UNCLEAR", "sev": 1, "by": "claude",
                    "why": r["reason"] + " The listing's phone is a toll-free number, which often means a telehealth group, so call before removing it."})
            elif r["verdict"] == "likely_wrong":
                code, sev = FIELD_CODE[r["field"]]
                flags.setdefault(lid, []).append({"code": code, "sev": sev, "why": r["reason"], "by": "claude"})
            elif r["verdict"] == "unclear":
                flags.setdefault(lid, []).append({"code": r["field"].upper() + "_UNCLEAR", "sev": 1, "why": r["reason"], "by": "claude"})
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
               "registry_unconfirmed_same_state": len(unconfirmed),
               "claude_questions": len(jres),
               "queued_medium_or_high": sum(1 for q in queue if max(f["sev"] for f in q["flags"]) >= 2),
               "claude_listings_covered": sum(len(r["listing_ids"]) for r in jres.values()),
               "claude_verdicts": {f"{k[0]}:{k[1]}": v for k, v in verdicts.items()},
               "claude_usage": (judged or {}).get("usage")}
    return queue, summary

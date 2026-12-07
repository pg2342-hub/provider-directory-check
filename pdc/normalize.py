"""Turn FHIR Plan-Net resources into flat listings, and NPPES records into comparable fields."""
import re

NPI_SYSTEM = "http://hl7.org/fhir/sid/us-npi"


def digits(s):
    return re.sub(r"\D", "", s or "")


def norm_phone(s):
    d = digits(s)
    return d[-10:] if len(d) >= 10 else d


STREET_ABBR = {"street": "st", "avenue": "ave", "av": "ave", "boulevard": "blvd", "road": "rd",
               "drive": "dr", "place": "pl", "lane": "ln", "court": "ct", "parkway": "pkwy",
               "highway": "hwy", "suite": "ste", "floor": "fl", "east": "e", "west": "w",
               "north": "n", "south": "s", "first": "1st", "second": "2nd", "third": "3rd",
               "fourth": "4th", "fifth": "5th", "sixth": "6th", "seventh": "7th",
               "eighth": "8th", "ninth": "9th", "tenth": "10th", "plaza": "plz", "square": "sq",
               "terrace": "ter", "center": "ctr", "building": "bldg", "room": "rm"}


def norm_street(s):
    s = (s or "").lower()
    s = re.sub(r"[.,#]", " ", s)
    toks = [STREET_ABBR.get(t, t) for t in s.split()]
    # drop unit designators and what follows (suite numbers vary between sources)
    out = []
    for t in toks:
        if t in ("ste", "fl", "rm", "unit", "apt"):
            break
        out.append(t)
    return " ".join(out)


def street_key(line, zip5):
    """House number + first street word + zip: tolerant to suite and suffix noise."""
    n = norm_street(line).split()
    if not n:
        return None
    num = n[0] if n[0][0].isdigit() else ""
    rest = [t for t in n[1:] if t not in ("e", "w", "n", "s")]
    return f"{num}|{rest[0] if rest else ''}|{(zip5 or '')[:5]}"


def npi_of(res):
    for i in res.get("identifier", []):
        if i.get("system") == NPI_SYSTEM or "npi" in (i.get("system") or "").lower():
            v = digits(i.get("value"))
            if len(v) == 10:
                return v
    return None


def _codes(cc_list):
    codes, text = [], []
    for cc in cc_list or []:
        for c in cc.get("coding", []):
            if c.get("code"):
                codes.append(c["code"])
            if c.get("display"):
                text.append(c["display"])
        if cc.get("text"):
            text.append(cc["text"])
    return codes, text


def _phone(telecom):
    for t in telecom or []:
        if t.get("system") == "phone" and t.get("value"):
            return norm_phone(t["value"])
    return ""


def _name(pract):
    for n in pract.get("name", []):
        given = [g for g in n.get("given", []) if g]
        return {"first": given[0].lower() if given else "", "last": (n.get("family") or "").lower(),
                "text": n.get("text") or f"{' '.join(given)} {n.get('family', '')}".strip()}
    return {"first": "", "last": "", "text": ""}


def _accepting(role):
    for ext in role.get("extension", []):
        if "newpatients" in (ext.get("url") or "").lower():
            for sub in ext.get("extension", []):
                cc = sub.get("valueCodeableConcept")
                if cc:
                    for c in cc.get("coding", []):
                        return c.get("code")
    return None


def listings(roles, practs, locations):
    out = []
    for r in roles:
        pid = (r.get("practitioner") or {}).get("reference", "").split("/")[-1]
        p = practs.get(pid, {})
        npi = npi_of(p) or npi_of(r)
        codes, text = _codes(r.get("specialty"))
        for lref in r.get("location", []) or [{}]:
            lid = lref.get("reference", "").split("/")[-1]
            loc = locations.get(lid)
            if loc is None:
                continue
            a = loc.get("address", {}) or {}
            line = " ".join(a.get("line", []))
            z = digits(a.get("postalCode"))[:5]
            out.append({
                "listing_id": f"{r['id']}@{lid}",
                "role_id": r["id"], "practitioner_id": pid, "location_id": lid,
                "npi": npi, "name": _name(p),
                "taxonomy": codes, "specialty_text": text,
                "address": {"line": line, "city": a.get("city", ""), "state": a.get("state", ""), "zip": z},
                "street_key": street_key(line, z),
                "phone": _phone(r.get("telecom")) or _phone(loc.get("telecom")),
                "accepting_new": _accepting(r),
                "active": r.get("active", True),
                "network": next((x.get("valueReference", {}).get("display") for x in r.get("extension", [])
                                 if (x.get("url") or "").endswith("network-reference")), None),
                "organization": (r.get("organization") or {}).get("display"),
            })
    return out


def nppes_view(rec):
    """Reduce an NPPES API v2.1 result to what the checks compare."""
    if not rec:
        return None
    basic = rec.get("basic", {})
    addrs = []
    for a in rec.get("addresses", []):
        if a.get("address_purpose") == "LOCATION":
            addrs.append(a)
    addrs += rec.get("practiceLocations", [])
    return {
        "npi": str(rec.get("number")),
        "status": basic.get("status", "A"),
        "deactivated": bool(basic.get("deactivation_date")) and not basic.get("reactivation_date"),
        "deactivation_date": basic.get("deactivation_date"),
        "first": (basic.get("first_name") or "").lower(), "last": (basic.get("last_name") or "").lower(),
        "other_last": [(o.get("last_name") or "").lower() for o in rec.get("other_names", [])],
        "taxonomies": [t.get("code") for t in rec.get("taxonomies", []) if t.get("code")],
        "taxonomy_desc": [t.get("desc") for t in rec.get("taxonomies", []) if t.get("desc")],
        "locations": [{"line": " ".join(x for x in [a.get("address_1"), a.get("address_2")] if x),
                       "city": a.get("city", ""), "state": a.get("state", ""),
                       "zip": digits(a.get("postal_code"))[:5],
                       "key": street_key(a.get("address_1"), digits(a.get("postal_code"))[:5]),
                       "phone": norm_phone(a.get("telephone_number"))} for a in addrs],
        "last_updated": basic.get("last_updated"),
        "enumeration_type": rec.get("enumeration_type"),
    }

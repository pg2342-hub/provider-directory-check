"""Rule checks in code. Each listing gets zero or more flags with evidence.

Severity: 3 = a member would likely be sent somewhere wrong, 2 = likely wrong detail,
1 = worth a look. Claude only sees the cases code cannot settle (see judge.py).
"""
from collections import defaultdict
from .taxonomy import is_behavioral, family

SPRAWL_MIN = 6  # distinct street addresses for one clinician inside the checked area


def _name_state(l, n):
    if not l["name"]["last"] or not n["last"]:
        return "unknown"
    lf, ll = l["name"]["first"], l["name"]["last"]
    if ll.split(" ")[0] == n["first"] and (lf.split(" ")[0] == n["last"].split(" ")[0] or lf.split(" ")[0] == n["last"].split("-")[0]):
        return "swapped"
    last_ok = l["name"]["last"] == n["last"] or l["name"]["last"] in n["other_last"] \
        or l["name"]["last"].split("-")[0] == n["last"].split("-")[0]
    first_ok = (l["name"]["first"][:1] == n["first"][:1]) if l["name"]["first"] and n["first"] else True
    if last_ok and first_ok:
        return "match"
    if last_ok or first_ok:
        return "partial"
    return "mismatch"


def run(listings, nppes):
    flags = defaultdict(list)
    ambiguous = []  # (listing_id, question kind)
    unconfirmed = set()

    by_npi = defaultdict(list)
    for l in listings:
        if l["npi"]:
            by_npi[l["npi"]].append(l)

    for l in listings:
        lid = l["listing_id"]
        if not l["npi"]:
            flags[lid].append({"code": "NO_NPI", "sev": 2, "why": "Listing has no NPI, so it cannot be matched to the national registry."})
            continue
        rec = nppes.get(l["npi"])
        if rec is None:
            flags[lid].append({"code": "NPI_NOT_FOUND", "sev": 3, "why": f"NPI {l['npi']} is not in the NPPES registry, which also leaves out deactivated NPIs."})
            continue
        if "_error" in (rec or {}):
            continue
        n = rec
        if n["deactivated"]:
            flags[lid].append({"code": "NPI_DEACTIVATED", "sev": 3,
                               "why": f"NPPES shows this NPI deactivated on {n['deactivation_date']}."})
        if n["enumeration_type"] == "NPI-2":
            flags[lid].append({"code": "ORG_NPI_ON_CLINICIAN", "sev": 1,
                               "why": "The clinician listing carries an organization NPI, not a personal one."})
        ns = _name_state(l, n)
        shown_last = l["name"]["text"].split(",")[0].strip().lower()
        if ns == "swapped" and shown_last == n["last"].lower():
            flags[lid].append({"code": "NAME_FIELDS_SWAPPED", "sev": 2,
                               "why": f"The name members read, '{l['name']['text']}', is right, but the directory's structured fields file the family name as '{l['name']['last'].title()}'. A search on the family-name field will miss this clinician."})
        elif ns == "swapped":
            flags[lid].append({"code": "NAME_SWAPPED", "sev": 3,
                               "why": f"First and last name are reversed: the directory files '{l['name']['text']}' under the last name '{l['name']['last'].title()}', but NPPES lists {n['first'].title()} {n['last'].title()}. A member searching by last name will not find this clinician."})
        elif ns == "mismatch":
            flags[lid].append({"code": "NAME_MISMATCH", "sev": 3,
                               "why": f"Directory name '{l['name']['text']}' does not match NPPES '{n['first'].title()} {n['last'].title()}'."})
        elif ns == "partial":
            ambiguous.append((lid, "name"))

        # specialty
        if l["taxonomy"] and n["taxonomies"]:
            if not set(l["taxonomy"]) & set(n["taxonomies"]):
                if not {family(c) for c in l["taxonomy"]} & {family(c) for c in n["taxonomies"]}:
                    ambiguous.append((lid, "specialty"))
        elif not l["taxonomy"] and l["specialty_text"] and n["taxonomy_desc"]:
            ambiguous.append((lid, "specialty"))

        # location and phone against every NPPES practice location
        keys = {x["key"] for x in n["locations"] if x["key"]}
        phones = {x["phone"] for x in n["locations"] if x["phone"]}
        states = {x["state"] for x in n["locations"]}
        addr_hit = l["street_key"] in keys
        phone_hit = l["phone"] in phones if l["phone"] else False
        if not addr_hit and not phone_hit:
            if l["address"]["state"] and states and l["address"]["state"] not in states:
                ambiguous.append((lid, "location"))  # registry says they practice in another state
            else:
                unconfirmed.add(lid)  # same area, other site: common for group practices, not queued

    # one clinician at many places
    for npi, ls in by_npi.items():
        sites = {l["street_key"] for l in ls if l["street_key"]}
        if len(sites) >= SPRAWL_MIN:
            for l in ls:
                flags[l["listing_id"]].append({"code": "MANY_SITES", "sev": 2,
                                               "why": f"Same clinician listed at {len(sites)} different addresses in this area; few clinicians see patients at that many sites."})
        # duplicates: same site, conflicting details
        by_site = defaultdict(list)
        for l in ls:
            by_site[l["street_key"]].append(l)
        for site, group in by_site.items():
            if len(group) > 1 and len({g["phone"] for g in group}) > 1:
                for g in group:
                    flags[g["listing_id"]].append({"code": "DUPLICATE_CONFLICT", "sev": 1,
                                                   "why": f"{len(group)} listings for the same clinician at the same address with different phone numbers."})
    return flags, ambiguous, unconfirmed


def priority(listing, flag_list):
    if not flag_list:
        return 0
    base = max(f["sev"] for f in flag_list) * 10 + len(flag_list)
    if is_behavioral(listing["taxonomy"], listing["specialty_text"]):
        base += 5
    if (listing.get("accepting_new") or "").lower() in ("newpt", "yes", "accepting"):
        base += 3
    return base

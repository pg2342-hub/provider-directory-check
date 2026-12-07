"""Pull one plan network's listings from a public Da Vinci PDex Plan-Net (FHIR R4) directory.

A "listing" is one PractitionerRole: a clinician, at a location, with a specialty and phone,
as the plan shows it to members.
"""
import urllib.parse
from .http import get_json


def _pages(base, path, params, cache, max_pages=400):
    url = base.rstrip("/") + "/" + path + "?" + urllib.parse.urlencode(params, doseq=True)
    n = 0
    while url and n < max_pages:
        b = get_json(url, cache_dir=cache)
        yield b
        url = next((l["url"] for l in b.get("link", []) if l.get("relation") == "next"), None)
        if url and url.startswith("/"):
            p = urllib.parse.urlparse(base)
            url = f"{p.scheme}://{p.netloc}{url}"
        n += 1


def _ref_id(ref):
    return (ref or {}).get("reference", "").split("/")[-1]


def pull(base, zips, cache, network=None, page_size=100):
    """Return (roles, practitioners, locations) for locations in the given ZIP codes."""
    locations = {}
    for z in zips:
        for b in _pages(base, "Location", {"address-postalcode": z, "_count": page_size}, cache):
            for e in b.get("entry", []):
                r = e.get("resource", {})
                if r.get("resourceType") == "Location":
                    locations[r["id"]] = r
    roles, practs = {}, {}
    ids = list(locations)
    for i in range(0, len(ids), 20):
        params = {"location": ",".join("Location/" + x for x in ids[i:i + 20]),
                  "_include": "PractitionerRole:practitioner", "_count": page_size}
        if network:
            params["network"] = network
        for b in _pages(base, "PractitionerRole", params, cache):
            for e in b.get("entry", []):
                r = e.get("resource", {})
                t = r.get("resourceType")
                if t == "PractitionerRole":
                    roles[r["id"]] = r
                elif t == "Practitioner":
                    practs[r["id"]] = r
    # fetch any practitioner the server did not _include
    for r in roles.values():
        pid = _ref_id(r.get("practitioner"))
        if pid and pid not in practs:
            try:
                practs[pid] = get_json(base.rstrip("/") + "/Practitioner/" + pid, cache_dir=cache)
            except Exception:
                pass
    return list(roles.values()), practs, locations

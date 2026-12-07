"""Look up each NPI in the public NPPES NPI Registry API (v2.1), cached on disk."""
import time
from .http import get_json

API = "https://npiregistry.cms.hhs.gov/api/?version=2.1&number={npi}"


def lookup(npis, cache, pause=0.15):
    out = {}
    for n in sorted(set(x for x in npis if x)):
        try:
            d = get_json(API.format(npi=n), cache_dir=cache)
        except Exception as e:  # keep going; record the miss
            out[n] = {"_error": str(e)}
            continue
        res = d.get("results") or []
        out[n] = res[0] if res else None
        time.sleep(pause)
    return out

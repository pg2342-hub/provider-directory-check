"""Claude reads only the cases code could not settle, through the Message Batches API.

One cached system prompt; each request carries a single listing and its NPPES record.
The model that judges the shipped result is never downgraded.
"""
import json, os, time

MODEL = os.environ.get("JUDGE_MODEL", "claude-opus-5-5")

SYSTEM = """You review one row of a Medicare Advantage plan's provider directory for a directory operations team.
You get the directory listing and the clinician's record from the national NPI registry (NPPES).
Code already flagged this row because one field could not be settled automatically: the field is named in the request.

Decide whether the directory is likely WRONG on that field, or whether the two sources describe the same thing.
- location: the registry lists every practice location of this clinician in a different state from the directory listing. If the registry record was updated recently (look at last_updated) and shows only an out-of-state practice, the clinician has likely moved and the listing is likely wrong. If the registry record is many years old, say unclear: the registry may simply be stale, and the office should be called.
- name: nicknames, middle names used as first names, hyphenated or married last names are the same person.
- specialty: compare what the clinician is licensed and registered as (registry taxonomies and the credential after the name, such as MD, LCSW, LMHC, APRN, PA-C) with the specialty members are shown. Same profession at a different level of detail is the same (a hand surgeon registered under plastic surgery; a urologist registered only as the generic "Specialist" code). A different profession is likely wrong: a licensed mental health counselor shown as a massage therapist, a physician assistant shown as a physician specialty, a psychiatrist shown as a counselor.

Reply with JSON only: {"verdict": "likely_wrong" | "same" | "unclear", "reason": "<one plain sentence a directory analyst can act on>"}"""


def _req(cid, field, listing, nppes):
    user = json.dumps({"field": field, "directory_listing": {
        "name": listing["name"]["text"], "specialty_codes": listing["taxonomy"],
        "specialty_text": listing["specialty_text"], "address": listing["address"], "phone": listing["phone"]},
        "nppes": {k: nppes[k] for k in ("first", "last", "other_last", "taxonomies", "taxonomy_desc", "locations", "last_updated")}})
    return {"custom_id": cid, "params": {
        "model": MODEL, "max_tokens": 200,
        "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": user}]}}


def parse(text):
    try:
        s = text[text.index("{"): text.rindex("}") + 1]
        d = json.loads(s)
        if d.get("verdict") in ("likely_wrong", "same", "unclear"):
            return d
    except Exception:
        pass
    return {"verdict": "unclear", "reason": "Model reply could not be read."}


def _key(field, l):
    if field == "name":
        return (l["npi"], field, l["name"]["text"])
    if field == "specialty":
        return (l["npi"], field, tuple(l["taxonomy"]), tuple(l["specialty_text"]))
    return (l["npi"], field, l["address"]["state"])


def run(ambiguous, by_id, nppes, out_path, poll=30):
    """ambiguous: list of (listing_id, field). Identical questions are asked once and the answer
    applies to every listing that shares them. Reuses out_path if present."""
    if os.path.exists(out_path):
        with open(out_path) as f:
            return json.load(f)
    import anthropic
    client = anthropic.Anthropic()
    reqs, index, seen = [], {}, {}
    for lid, field in ambiguous:
        l = by_id[lid]
        k = _key(field, l)
        if k in seen:
            index[seen[k]][0].append(lid)
            continue
        cid = f"q{len(reqs)}"
        seen[k] = cid
        index[cid] = ([lid], field)
        reqs.append(_req(cid, field, l, nppes[l["npi"]]))
    if not reqs:
        return {}
    batch = client.messages.batches.create(requests=reqs)
    while True:
        b = client.messages.batches.retrieve(batch.id)
        if b.processing_status == "ended":
            break
        time.sleep(poll)
    results = {}
    usage = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}
    for r in client.messages.batches.results(batch.id):
        lids, field = index[r.custom_id]
        if r.result.type == "succeeded":
            m = r.result.message
            txt = "".join(c.text for c in m.content if c.type == "text")
            v = parse(txt)
            u = m.usage
            usage["input"] += u.input_tokens
            usage["output"] += u.output_tokens
            usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
            usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
        else:
            v = {"verdict": "unclear", "reason": f"Batch request {r.result.type}."}
        results[r.custom_id] = {"listing_ids": lids, "field": field, **v}
    out = {"model": MODEL, "batch_id": batch.id, "usage": usage, "results": results}
    with open(out_path, "w") as f:
        json.dump(out, f, indent=1)
    return out

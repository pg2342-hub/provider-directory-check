"""End to end: pull directory -> NPPES -> code checks -> Claude on ambiguous rows -> queue.

python run.py --base <Plan-Net FHIR base> --zips 10016,10017 --label "..." [--network Organization/x] [--no-judge]
"""
import argparse, json, os, datetime
from pdc import fhir, nppes as np_, normalize, checks, judge, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--zips", default="")
    ap.add_argument("--city")
    ap.add_argument("--state")
    ap.add_argument("--label", default="")
    ap.add_argument("--network")
    ap.add_argument("--out", default="out")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--max-judge", type=int, default=600)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    zips = [z.strip() for z in a.zips.split(",") if z.strip()]
    roles, practs, locs = fhir.pull(a.base, cache="data/fhir", zips=zips, city=a.city, state=a.state,
                                    network_display=a.network)
    ls = normalize.listings(roles, practs, locs)
    raw = np_.lookup([l["npi"] for l in ls], cache="data/nppes")
    nv = {k: (normalize.nppes_view(v) if v and "_error" not in v else v) for k, v in raw.items()}
    flags, amb, unconf = checks.run(ls, nv)
    by_id = {l["listing_id"]: l for l in ls}
    amb = amb[: a.max_judge]
    judged = None if a.no_judge else judge.run(amb, by_id, nv, os.path.join(a.out, "judged.json"))
    meta = {"source": a.base, "zips": zips, "city": a.city, "state": a.state, "label": a.label, "network": a.network,
            "pulled_on": datetime.date.today().isoformat(), "ambiguous_sent_to_claude": len(amb)}
    q, s = report.build(ls, flags, judged, meta, unconf)
    json.dump(ls, open(os.path.join(a.out, "listings.json"), "w"))
    json.dump(nv, open(os.path.join(a.out, "nppes.json"), "w"))
    json.dump(q, open(os.path.join(a.out, "queue.json"), "w"), indent=1)
    json.dump(s, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main()

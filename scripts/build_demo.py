"""Build docs/index.html from out/summary.json, out/queue.json and out/judged.json.

    python scripts/build_demo.py && python scripts/demo_chrome.py docs/index.html --repo provider-directory-check
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "provider-directory-check"
OUT = ROOT / "out"

GROUPS = [  # key, label, one line, codes
    ("specialty", "Wrong specialty", "Members are shown a different profession from the one the clinician is licensed as.",
     {"WRONG_SPECIALTY"}),
    ("moved", "Likely moved away", "The registry shows practice only in another state, and the listing has a local phone.",
     {"LIKELY_MOVED"}),
    ("name", "Name filed wrong", "First and last name reversed, or a name the registry does not match.",
     {"NAME_SWAPPED", "NAME_FIELDS_SWAPPED", "NAME_MISMATCH", "NAME_DIFFERS"}),
    ("dupe", "Two phone numbers", "The same clinician at the same address, listed twice with different phones.",
     {"DUPLICATE_CONFLICT"}),
    ("npi", "Missing or unknown NPI", "No NPI on the listing, or one the national registry does not have.",
     {"NO_NPI", "NPI_NOT_FOUND", "NPI_DEACTIVATED", "ORG_NPI_ON_CLINICIAN"}),
    ("call", "Needs a call", "The two sources disagree and the records alone cannot settle it.",
     {"SPECIALTY_UNCLEAR", "NAME_UNCLEAR", "LOCATION_UNCLEAR", "MANY_SITES"}),
]
CODE_GROUP = {c: g[0] for g in GROUPS for c in g[3]}
SEV = {3: "High", 2: "Medium", 1: "Low"}
CODE_LABEL = {
    "WRONG_SPECIALTY": "Wrong specialty", "LIKELY_MOVED": "Likely moved", "NAME_SWAPPED": "Name reversed", "NAME_FIELDS_SWAPPED": "Name fields swapped",
    "NAME_MISMATCH": "Name mismatch", "NAME_DIFFERS": "Name differs", "DUPLICATE_CONFLICT": "Two phones",
    "NO_NPI": "No NPI", "NPI_NOT_FOUND": "NPI not found", "NPI_DEACTIVATED": "NPI deactivated",
    "ORG_NPI_ON_CLINICIAN": "Group NPI", "SPECIALTY_UNCLEAR": "Specialty unclear", "NAME_UNCLEAR": "Name unclear",
    "LOCATION_UNCLEAR": "Location unclear", "MANY_SITES": "Many sites",
}

e = html.escape


def fmt(n: int) -> str:
    return f"{n:,}"


def phone(p: str) -> str:
    d = re.sub(r"\D", "", p or "")
    return f"({d[:3]}) {d[3:6]}-{d[6:10]}" if len(d) == 10 else (p or "")


def no_dashes(s: str) -> str:
    return s.replace("—", ", ").replace("–", " to ")


def main() -> None:
    s = json.loads((OUT / "summary.json").read_text())
    q = json.loads((OUT / "queue.json").read_text())
    j = json.loads((OUT / "judged.json").read_text())

    # numbers for the board, for all listings and for behavioral health only
    def counts(rows):
        c = Counter()
        for r in rows:
            for g in {CODE_GROUP[f["code"]] for f in r["flags"]}:
                c[g] += 1
        return c

    bh = [r for r in q if r["behavioral"]]
    states = {
        "all": {"listings": s["listings"], "flagged": len(q),
                "high": sum(1 for r in q if max(f["sev"] for f in r["flags"]) >= 3), "groups": counts(q)},
        "bh": {"listings": s["behavioral_listings"], "flagged": len(bh),
               "high": sum(1 for r in bh if max(f["sev"] for f in r["flags"]) >= 3), "groups": counts(bh)},
    }

    # funnel: listings, needed a second look (code flag or a question for Claude), in the queue, high severity
    claude_ids = {lid for r in j["results"].values() for lid in r["listing_ids"]}
    code_ids = {r["listing_id"] for r in q if any(f.get("by") != "claude" for f in r["flags"])}
    second = len(claude_ids | code_ids)
    verdicts = Counter(r["verdict"] for r in j["results"].values())
    usage = j.get("usage") or {}
    cost = (usage.get("input", 0) * 2 + usage.get("cache_read", 0) * 0.2 + usage.get("cache_write", 0) * 2.5
            + usage.get("output", 0) * 10) / 1e6  # Opus 5.5, Batches (half price)
    n_q = len(j["results"])

    fun = [("Listings in the network", s["listings"]), ("Needed a second look", second),
           ("In the review queue", len(q)), ("High severity", states["all"]["high"])]
    W, H, top = 720, 64, max(v for _, v in fun)
    svg = [f'<svg class="funnel" viewBox="0 0 {W} {len(fun) * H}" role="img" '
           f'aria-label="Funnel from {fmt(fun[0][1])} listings to {fmt(fun[-1][1])} high severity">']
    for i, (label, v) in enumerate(fun):
        w = max(6, round(v / top * W))
        y = i * H
        fill = "var(--ink)" if i == len(fun) - 1 else ("var(--green)" if i == 2 else "#dcdcd6")
        svg.append(f'<rect x="0" y="{y + 26}" width="{w}" height="26" rx="5" fill="{fill}"/>')
        svg.append(f'<text x="0" y="{y + 18}" class="fl">{e(label)}</text>')
        svg.append(f'<text x="{W}" y="{y + 18}" class="fv" text-anchor="end">{fmt(v)}'
                   f'<tspan class="fp"> &#160;{v / top * 100:.1f}%</tspan></text>')
    svg.append("</svg>")

    def tiles(key):
        st = states[key]
        out = []
        for g, label, line, _ in GROUPS:
            n = st["groups"].get(g, 0)
            out.append(f'<button type="button" class="tile" data-g="{g}" aria-pressed="false">'
                       f'<b>{n}</b><span class="tl">{e(label)}</span><span class="td">{e(line)}</span></button>')
        return "".join(out)

    rows = []
    for i, r in enumerate(q, 1):
        groups = sorted({CODE_GROUP[f["code"]] for f in r["flags"]})
        sev = max(f["sev"] for f in r["flags"])
        issues = "".join(
            f'<div class="iss"><span class="tag">{e(CODE_LABEL.get(f["code"], f["code"]))}</span>'
            f'<span class="by">{"Claude" if f.get("by") == "claude" else "Code"}</span>'
            f'<p>{e(no_dashes(f["why"]))}</p></div>' for f in r["flags"])
        rows.append(
            f'<tr id="r{i}" data-bh="{int(r["behavioral"])}" data-sev="{sev}" data-g="{" ".join(groups)}">'
            f'<td class="n">{i}</td>'
            f'<td class="who"><b>{e(r["name"])}</b><span>{e(r["specialty"])}</span>'
            f'<span>{e(r["address"])}</span><span class="n">NPI {e(r["npi"] or "none")} · {e(phone(r["phone"]))}</span></td>'
            f'<td>{issues}</td>'
            f'<td><span class="sev sev-{SEV[sev].lower()}">{SEV[sev]}</span></td></tr>')

    page = (ROOT / "scripts" / "_starter.html").read_text()
    css_end = page.index("/* ---- page-specific rules go here ---- */")
    base_css = page[page.index("<style>") + 7: css_end]
    data = {k: {kk: (dict(vv) if isinstance(vv, Counter) else vv) for kk, vv in v.items()} for k, v in states.items()}

    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Provider directory check</title>
<meta name="description" content="Checked {fmt(s['listings'])} listings in a Medicare Advantage HMO network against the national NPI registry; {len(q)} went to a review queue, {states['all']['high']} of them high severity.">
<style>{base_css}
/* ---- page-specific rules ---- */
[hidden]{{display:none!important}}
.state{{padding:18px 24px 0}}
.state .seg{{margin:0}}
.sumbar{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;padding:18px 24px 6px}}
.sumbar div b{{display:block;font:300 44px/1 var(--serif);font-variant-numeric:tabular-nums}}
.sumbar div span{{display:block;color:var(--ink-2);font-size:14px;margin-top:6px}}
.board{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;padding:16px 24px 22px}}
.tile{{all:unset;box-sizing:border-box;cursor:pointer;display:block;padding:14px 16px;border:1px solid var(--rule);border-radius:12px;background:var(--paper);transition:border-color .2s,transform .2s var(--ease)}}
.tile:hover{{transform:translateY(-2px)}}
.tile:focus-visible{{outline:2px solid var(--ink);outline-offset:2px}}
.tile b{{font:300 30px/1 var(--serif);font-variant-numeric:tabular-nums}}
.tile .tl{{display:block;font-weight:500;margin-top:6px;font-size:15px}}
.tile .td{{display:block;color:var(--ink-2);font-size:13px;line-height:1.4;margin-top:4px}}
.tile[aria-pressed=true]{{border-color:var(--ink);background:var(--green-wash)}}
.vfoot{{padding:12px 24px;border-top:1px solid var(--rule);color:var(--ink-2);font-size:13px}}
.funnel{{width:100%;height:auto;display:block;margin:8px 0 0}}
.funnel .fl{{font:500 14px var(--sans);fill:var(--ink)}}
.funnel .fv{{font:300 20px var(--serif);fill:var(--ink);font-variant-numeric:tabular-nums}}
.funnel .fp{{font:400 12px var(--mono);fill:var(--ink-2)}}
.who b{{display:block;font-weight:500}}
.who span{{display:block;font-size:13px;color:var(--ink-2);line-height:1.45}}
.iss+.iss{{margin-top:12px}}
.iss p{{margin:6px 0 0;font-size:14px;max-width:34em}}
.iss .by{{font:400 12px var(--mono);color:var(--ink-2);margin-left:8px}}
.sev-high{{background:var(--ink);color:var(--paper);border-color:var(--ink)}}
.sev-medium{{border-color:var(--ink)}}
#queue td{{vertical-align:top}}
.qbar{{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;margin-bottom:12px}}
.qbar .seg{{margin:0}}
.qcount{{color:var(--ink-2);font-size:14px}}
.clear{{all:unset;cursor:pointer;font-size:14px;text-decoration:underline;color:var(--ink-2)}}
.steps{{counter-reset:s;list-style:none;padding:0;margin:0;display:grid;gap:14px;max-width:44em}}
.steps li{{counter-increment:s;padding-left:40px;position:relative}}
.steps li::before{{content:counter(s);position:absolute;left:0;top:-2px;width:26px;height:26px;border-radius:50%;border:1px solid var(--rule);display:grid;place-items:center;font:400 13px var(--mono)}}
.more{{margin-top:12px}}
@media (max-width:1000px){{.board{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media (max-width:640px){{.sumbar{{padding:16px 18px 4px;gap:10px}}.sumbar div b{{font-size:32px}}.board{{padding:14px 18px 18px;grid-template-columns:minmax(0,1fr)}}.state{{padding:16px 18px 0}}
 #queue tr[hidden]{{display:none}}#queue thead{{display:none}}#queue tr{{display:block;padding:14px 0;border-bottom:1px solid var(--rule-soft)}}#queue td{{display:block;border:0;padding:4px 0}}#queue td.n{{display:none}}}}
</style></head><body><main>

<div class="head">
<h1>Provider directory check</h1>
<p class="lead">Reads a Medicare Advantage plan's public provider directory, checks every listing against the national NPI registry, and sends the likely errors to a review queue with the evidence. Code settles what it can; Claude reads only the cases code cannot settle. Nothing in the directory changes without a person.</p>
</div>

<section class="verdict" aria-labelledby="verdict-h">
  <div class="vhead"><h2 id="verdict-h">One HMO network, Tampa, pulled {e(s['pulled_on'])}</h2><p>Queue rule: <b>only listings with evidence of an error</b></p></div>
  <div class="state"><div class="seg" role="radiogroup" aria-label="Which listings">
    <button type="button" role="radio" aria-checked="true" data-s="all">Every listing</button>
    <button type="button" role="radio" aria-checked="false" data-s="bh">Behavioral health only</button></div></div>
  <div class="sumbar">
    <div><b id="m-listings">{fmt(s['listings'])}</b><span>listings checked</span></div>
    <div><b id="m-flagged">{len(q)}</b><span>in the review queue</span></div>
    <div><b id="m-high">{states['all']['high']}</b><span>high severity</span></div>
  </div>
  <div class="board" id="board">{tiles('all')}</div>
  <div class="vfoot">Select an issue to see those listings in the queue below.</div>
</section>

<div class="layout">
<div class="content">
  <h2 id="why">Why it matters</h2>
  <p class="point">Starting with the 2027 plan year, Medicare Plan Finder shows each plan's provider directory, so people compare networks while they choose a plan. Plans attest the directory is accurate, and CMS checks NPI, name and type against the national registry and geocodes addresses, but those checks do not test whether the clinician is still at the address or licensed for the specialty shown. Behavioral health is where it hurts most: a 2023 Senate Finance Committee secret-shopper study of Medicare Advantage mental health listings found a third were inaccurate or did not answer, and callers got an appointment only 18% of the time. This build ranks those listings first.</p>

  <h2 id="funnel-h">From {fmt(s['listings'])} listings to {states['all']['high']} urgent fixes</h2>
  {''.join(svg)}
  <p class="note">Each bar is drawn to scale. Claude read {fmt(n_q)} distinct questions covering {fmt(s['claude_listings_covered'])} listings and cleared {verdicts.get('same', 0)} of them as the same clinician, specialty or place, which kept them out of the queue. Every Claude call behind this page, including two re-runs while I fixed the prompt, cost ${cost:.2f} on Opus 5.5 through the Batches API.</p>

  <h2 id="queue-h">Review queue</h2>
  <div class="qbar">
    <div class="seg" role="radiogroup" aria-label="Severity">
      <button type="button" role="radio" aria-checked="true" data-v="0">All</button>
      <button type="button" role="radio" aria-checked="false" data-v="3">High severity</button>
    </div>
    <span class="qcount" id="qcount"></span>
    <button type="button" class="clear" id="clear" hidden>Show every issue</button>
  </div>
  <div class="scroll"><table class="t" id="queue"><thead><tr><th>#</th><th>Listing as members see it</th><th>What looks wrong, and why</th><th>Severity</th></tr></thead>
  <tbody>{''.join(rows)}</tbody></table></div>
  <button type="button" class="pill more" id="more">Show all rows</button>

  <h2 id="how">How it works</h2>
  <ol class="steps">
    <li>Pull the network from the plan's public Plan-Net FHIR API: locations in the city, the practitioner roles at each location that are in the network, and the practitioners behind them.</li>
    <li>Look up every NPI in NPPES and run code checks: missing or unknown NPI, reversed or mismatched names, the same clinician listed twice at one address with different phones.</li>
    <li>Send only the disagreements code cannot settle (a specialty that might be a different profession, a clinician whose registry record shows another state, a name that only partly matches) to Claude through the Batches API, asking each question once per clinician even when the clinician has several listings.</li>
    <li>Rank the queue (behavioral health and accepting new patients first) and show each fix with its evidence. A directory analyst confirms or calls; nothing is written back.</li>
  </ol>

  <h2 id="limits">What it does not settle</h2>
  <p class="point">{fmt(s['registry_unconfirmed_same_state'])} listings show an address and phone in Florida that the registry does not list. Clinicians often skip updating NPPES, so these are counted, not queued; they are the list for a phone or outreach sweep. Claude's verdicts come from the two records only, and the {states['all']['groups'].get('call', 0)} listings marked Needs a call are exactly that.</p>
</div>

<aside class="side" aria-label="About this build">
  <nav aria-label="On this page"><a href="#why">Why it matters</a><a href="#funnel-h">The funnel</a><a href="#queue-h">Review queue</a><a href="#how">How it works</a><a href="#limits">What it does not settle</a></nav>
  <div><h3>Data</h3><p>Nothing is synthetic. Listings come from Humana's public Plan-Net FHIR API (network "{e(s['network'])}", locations in Tampa, FL), which CMS requires plans to publish; clinician records come from the CMS NPPES registry. Both were pulled on {e(s['pulled_on'])}. Names and addresses appear as published. Verdicts are this tool's reading of the two records, not confirmed by calls.</p></div>
  <div><h3>Run it yourself</h3><p>Python 3.12, standard library plus the anthropic SDK for the Claude step.</p><pre>python run.py --base https://fhir.humana.com/api \\
  --city Tampa --state FL \\
  --network "FL Medicare HMO27"</pre><p>Add <code>--no-judge</code> to run the code checks only.</p></div>
  <div><a class="pill" href="https://github.com/pg2342-hub/{REPO}">Code on GitHub</a></div>
</aside>
</div>
</main>
<script>
const STATES={json.dumps(data)};
const GROUPS={json.dumps([g[0] for g in GROUPS])};
let st='all',grp=null,minSev=0,showAll=false;const LIMIT=25;
const rows=[...document.querySelectorAll('#queue tbody tr')];
function fmt(n){{return n.toLocaleString('en-US')}}
function render(){{
 const S=STATES[st];
 document.getElementById('m-listings').textContent=fmt(S.listings);
 document.getElementById('m-flagged').textContent=fmt(S.flagged);
 document.getElementById('m-high').textContent=fmt(S.high);
 document.querySelectorAll('.tile').forEach(t=>{{t.querySelector('b').textContent=S.groups[t.dataset.g]||0;t.setAttribute('aria-pressed',String(t.dataset.g===grp))}});
 let shown=0,match=0;
 rows.forEach(r=>{{
  const ok=(st==='all'||r.dataset.bh==='1')&&(!grp||r.dataset.g.split(' ').includes(grp))&&(+r.dataset.sev>=minSev);
  if(ok)match++;
  r.hidden=!(ok&&(showAll||shown<LIMIT));if(!r.hidden)shown++;
 }});
 document.getElementById('qcount').textContent=shown<match?`Showing ${{shown}} of ${{match}} listings`:`${{match}} listings`;
 document.getElementById('more').hidden=shown>=match;
 document.getElementById('clear').hidden=!grp;
}}
document.querySelectorAll('.state .seg button').forEach(b=>b.addEventListener('click',()=>{{
 document.querySelectorAll('.state .seg button').forEach(x=>x.setAttribute('aria-checked',String(x===b)));st=b.dataset.s;render()}}));
document.querySelectorAll('.qbar .seg button').forEach(b=>b.addEventListener('click',()=>{{
 document.querySelectorAll('.qbar .seg button').forEach(x=>x.setAttribute('aria-checked',String(x===b)));minSev=+b.dataset.v;render()}}));
document.querySelectorAll('.tile').forEach(t=>t.addEventListener('click',()=>{{
 grp=grp===t.dataset.g?null:t.dataset.g;render();if(grp)document.getElementById('queue-h').scrollIntoView({{behavior:'smooth'}})}}));
document.getElementById('clear').addEventListener('click',()=>{{grp=null;render()}});
document.getElementById('more').addEventListener('click',()=>{{showAll=true;render()}});
render();
</script></body></html>
"""
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(body)
    (ROOT / "docs" / ".nojekyll").write_text("")
    print("wrote", out, len(body))


if __name__ == "__main__":
    main()

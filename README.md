# provider-directory-check

Checks a Medicare Advantage plan's public provider directory against the national NPI registry and puts likely errors in a review queue with the evidence.

Demo page: https://pranavgudise.dev/provider-directory-check/

## What it does

1. **Pull** one network from a plan's public Plan-Net FHIR API (no sign-in): the locations in a city, the practitioner roles at those locations that belong to the network, and the practitioners behind them.
2. **Look up** every NPI in NPPES, the CMS national registry.
3. **Check in code** what code can settle: missing or unknown NPI, deactivated NPI, a group NPI on a clinician, reversed or mismatched names, the same clinician twice at one address with different phones, one clinician at too many sites.
4. **Ask Claude** (Opus 5.5, Message Batches API, JSON schema output) only the disagreements code cannot settle: a specialty that may be a different profession, a clinician whose registry record shows practice only in another state, a name that only partly matches. Identical questions are asked once per clinician.
5. **Rank** a review queue (behavioral health and accepting-new-patients listings first). Nothing is written back to the directory.

## Result on real data (pulled 2026-12-07)

One Medicare HMO network in Tampa, FL: see `out/summary.json` for the counts and `out/queue.json` for every queued listing with its reason. The demo page is generated from those files.

Listings whose Florida address and phone are not in NPPES are counted (`registry_unconfirmed_same_state`) but not queued, because clinicians often skip updating the registry; they are the list for a phone sweep.

## Run it

```
pip install anthropic                     # only needed for the Claude step
export ANTHROPIC_API_KEY=...
python run.py --base https://fhir.humana.com/api --city Tampa --state FL --network "FL Medicare HMO27" --label "Tampa, FL"
python run.py ... --no-judge              # code checks only
python -m pytest tests
python scripts/build_demo.py && python scripts/demo_chrome.py docs/index.html --repo provider-directory-check
```

HTTP responses are cached under `data/`, and `out/judged.json` is reused: a rerun asks Claude again only questions whose earlier reply could not be read. In this repo the runs happen in GitHub Actions (`.github/workflows/run.yml`, triggered by editing `.github/triggers/run.txt`).

## Data

Listings come from Humana's public Plan-Net FHIR API, which CMS requires Medicare Advantage plans to publish; clinician records come from the NPPES NPI Registry API. Nothing is synthetic. Verdicts are the tool's reading of two public records and are not confirmed by calls.

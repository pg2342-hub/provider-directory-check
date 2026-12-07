"""Small HTTP helper with retries and an on-disk cache (stdlib only)."""
import hashlib, json, os, time, urllib.request, urllib.error

UA = "provider-directory-check/0.1 (public-data research)"


def get_json(url, cache_dir=None, retries=4, timeout=60, headers=None):
    path = None
    if cache_dir:
        os.makedirs(cache_dir, exist_ok=True)
        path = os.path.join(cache_dir, hashlib.sha1(url.encode()).hexdigest() + ".json")
        if os.path.exists(path):
            with open(path) as f:
                return json.load(f)
    h = {"User-Agent": UA, "Accept": "application/fhir+json, application/json"}
    h.update(headers or {})
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            if path:
                with open(path, "w") as f:
                    json.dump(data, f)
            return data
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last = e
            code = getattr(e, "code", None)
            if code in (400, 401, 403, 404):
                raise
            time.sleep(2 ** i)
    raise last

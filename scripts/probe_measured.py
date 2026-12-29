"""Temporary: prints how the ministry's API names the Bucharest stations and values. Never prints the account."""
import base64, gzip, json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from air import core
u, p = os.environ.get("CALITATEAER_USER"), os.environ.get("CALITATEAER_PASSWORD")
if not (u and p):
    sys.exit("secrets not set yet")
import urllib.error
def ask(user, pw, enc="utf-8"):
    q = urllib.request.Request("https://calitateaer.ro:8443/airquality/simplified/data/recent/availableIntervals",
                               headers={"Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode(enc)).decode()})
    try:
        with urllib.request.urlopen(q, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return f"{e.code} {json.loads(e.read() or '{}').get('message')}"
# Yes/no facts about the shape of the two secrets, never their content.
for name, v in (("user", u), ("password", p)):
    print(name, {"space or newline at the ends": v != v.strip(), "space or newline inside": any(c.isspace() for c in v.strip()),
                 "non-ascii": not v.isascii(), "is a link": "://" in v, "quoted": v.strip()[:1] in "\"'"})
print("same value twice:", u == p)
tries = {"as saved": (u, p), "hash for at": (u.replace("@", "#"), p), "trimmed": (u.strip(), p.strip()), "swapped": (p.strip(), u.strip())}
good = None
for name, t in tries.items():
    if name != "as saved" and t == (u, p):
        continue
    r = ask(*t); print(name, "->", r)
    if r == 200:
        good = t; break
if not good:
    sys.exit("the account is refused")
AUTH = "Basic " + base64.b64encode(":".join(good).encode()).decode()

def get(path):
    q = urllib.request.Request("https://calitateaer.ro:8443/airquality/simplified" + path, headers={"Authorization": AUTH, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(q, timeout=60) as r:
        b = r.read()
        print("GET", path, r.status, {k: v for k, v in r.headers.items() if "limit" in k.lower()})
        return json.loads(gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b)

iv = get("/data/recent/availableIntervals"); print(iv)
cfg = get("/config/all?lastReceivedVersion=-1")["userConfiguration"]
print("version", cfg["version"], cfg.get("language"))
found = []
def walk(n):
    for l in n.get("locations") or []:
        for s in core.SETTINGS["stations"]:
            if l.get("latitude") and core.distance_km({"lat": l["latitude"], "lon": l["longitude"]}, s) < 1:
                found.append((n["id"], n["code"], l, s))
    for m in n.get("subNetworks") or []:
        walk(m)
for n in cfg["networks"]:
    walk(n)
for nid, nc, l, s in found:
    print("\nSTATION", s["id"], "<-", nid, nc, l["id"], l["code"], l["name"], l.get("endDate"), l.get("emissionSourceType"))
    for m in l.get("measurementValues") or []:
        print("  ", {k: m.get(k) for k in ("id", "name", "measurementValueType", "measurementValueSubtype", "intervalBetweenValues", "measurementName", "parameter", "measurementUnit")})
code = min(iv, key=lambda k: (len(k), k))
for _, _, l, s in found[:2]:
    d = get(f"/data/recent/location?locationId={l['id']}&intervalCode={code}")
    print(json.dumps(d, ensure_ascii=False)[:5000])
print("general indexes", json.dumps(cfg.get("specificQualityIndexes"), ensure_ascii=False)[:3000])

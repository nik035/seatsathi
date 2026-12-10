"""Builds the search-engine pages of SeatSathi into the site folder.

    python scripts/build_seo.py _site            # live: reads Firestore
    python scripts/build_seo.py _site --data f.json   # local test with sample data

Why: the app itself lives behind "#/" links, which search engines treat as one page.
This script writes real, crawlable pages from the public listing data:

  /libraries/                      all cities
  /libraries/<city>/               "library in Jaipur"
  /libraries/<city>/<area>/        "library in Malviya Nagar, Jaipur"
  /library/<name-area-city>/       one page per library (schema.org Library)
  /library-near-me/                "library near me for self study"
  /for-library-owners/             owner landing page
  /current-affairs/<place>/        "Jaipur news today", "Rajasthan current affairs"
  404.html, sitemap.xml, robots.txt, seo/data.json, and static content in index.html

Runs in the GitHub Action after the news fetch. Standard library only.
"""
import html, json, math, re, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = (ROOT / "js" / "config.js").read_text(encoding="utf-8")
IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime.now(IST)
TODAY = NOW.strftime("%Y-%m-%d")


# ───────────────────────── config ─────────────────────────
def cfg_str(name, default=""):
    m = re.search(rf'{name}\s*[:=]\s*"([^"]*)"', CONFIG)
    return m.group(1) if m else default


def cfg_list(name):
    m = re.search(rf"export const {name}\s*=\s*\[(.*?)\];", CONFIG, re.S)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def cfg_obj(name):
    m = re.search(rf"export const {name}\s*=\s*(\{{.*?\}});", CONFIG, re.S)
    try:
        return json.loads(m.group(1)) if m else {}
    except ValueError:
        return {}


API_KEY = cfg_str("apiKey")
PROJECT = cfg_str("projectId")
SITE_URL = cfg_str("SITE_URL", "https://nik035.github.io/seatsathi").rstrip("/")
BASE = urllib.parse.urlparse(SITE_URL).path.rstrip("/") + "/"          # "/seatsathi/"
GSV = cfg_str("GOOGLE_SITE_VERIFICATION")
CONTACT = cfg_str("CONTACT_EMAIL")
CITIES = cfg_list("NEWS_CITIES")
STATES = cfg_list("NEWS_STATES")
TOPICS = cfg_list("NEWS_TOPICS")
HUBS = cfg_obj("SEO_HUBS")

CITY_ALIASES = {"bangalore": "Bengaluru", "allahabad": "Prayagraj", "gurgaon": "Gurugram", "new delhi": "Delhi",
                "bombay": "Mumbai", "calcutta": "Kolkata", "banaras": "Varanasi", "benares": "Varanasi",
                "madras": "Chennai", "cawnpore": "Kanpur", "greater noida": "Noida"}
CITY_STATE = {
    **{c: "Rajasthan" for c in ["Jaipur", "Kota", "Jodhpur", "Udaipur", "Ajmer", "Bikaner"]},
    **{c: "Uttar Pradesh" for c in ["Lucknow", "Prayagraj", "Varanasi", "Kanpur", "Gorakhpur", "Agra", "Noida"]},
    "Delhi": "Delhi NCR", "Gurugram": "Haryana", "Mumbai": "Maharashtra", "Pune": "Maharashtra",
    "Patna": "Bihar", "Indore": "Madhya Pradesh", "Bhopal": "Madhya Pradesh", "Dehradun": "Uttarakhand",
    "Ranchi": "Jharkhand", "Ahmedabad": "Gujarat", "Chandigarh": "Punjab", "Bhubaneswar": "Odisha",
    "Bengaluru": "Karnataka", "Hyderabad": "Telangana", "Chennai": "Tamil Nadu", "Kolkata": "West Bengal",
    "Guwahati": "Assam",
}
CENTROIDS = {
    "Jaipur": (26.9124, 75.7873), "Lucknow": (26.8467, 80.9462), "Delhi": (28.6139, 77.2090),
    "Mumbai": (19.0760, 72.8777), "Kota": (25.2138, 75.8648), "Patna": (25.5941, 85.1376),
    "Prayagraj": (25.4358, 81.8463), "Indore": (22.7196, 75.8577), "Bhopal": (23.2599, 77.4126),
    "Varanasi": (25.3176, 82.9739), "Kanpur": (26.4499, 80.3319), "Bengaluru": (12.9716, 77.5946),
    "Hyderabad": (17.3850, 78.4867), "Chennai": (13.0827, 80.2707), "Kolkata": (22.5726, 88.3639),
    "Pune": (18.5204, 73.8567), "Ahmedabad": (23.0225, 72.5714), "Chandigarh": (30.7333, 76.7794),
    "Dehradun": (30.3165, 78.0322), "Jodhpur": (26.2389, 73.0243), "Udaipur": (24.5854, 73.7125),
    "Ajmer": (26.4499, 74.6399), "Bikaner": (28.0229, 73.3119), "Gorakhpur": (26.7606, 83.3732),
    "Agra": (27.1767, 78.0081), "Noida": (28.5355, 77.3910), "Gurugram": (28.4595, 77.0266),
    "Ranchi": (23.3441, 85.3096), "Bhubaneswar": (20.2961, 85.8245), "Guwahati": (26.1445, 91.7362),
}
POPULAR = ["Delhi", "Jaipur", "Lucknow", "Patna", "Indore", "Kota", "Prayagraj", "Bhopal", "Kanpur", "Varanasi"]


# ───────────────────────── helpers ─────────────────────────
e = lambda s: html.escape(str(s if s is not None else ""), quote=True)


def slug(s):
    s = str(s).lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "x"


def norm_place(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip(" ,.")
    if not s:
        return ""
    if s.lower() in CITY_ALIASES:
        return CITY_ALIASES[s.lower()]
    return " ".join(w if (w.isupper() and len(w) <= 4) else w[:1].upper() + w[1:].lower() for w in s.split(" "))


def inr(n):
    n = int(round(float(n or 0)))
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    return "₹" + s


def km(a, b):
    if not a or not b or a[0] is None or b[0] is None:
        return None
    r = math.pi / 180
    dlat, dlng = (b[0] - a[0]) * r, (b[1] - a[1]) * r
    h = math.sin(dlat / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin(dlng / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def fmt_km(d):
    return "" if d is None else (f"{round(d * 1000)} m" if d < 1 else f"{d:.1f} km")


def median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def human_list(items, n=4):
    items = list(items)
    if not items:
        return ""
    if len(items) > n:
        return ", ".join(items[:n]) + f" and {len(items) - n} more"
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def url(path):
    return SITE_URL + "/" + path.lstrip("/")


def href(path):
    return BASE + path.lstrip("/")


def app(route):
    return BASE + "#/" + route.lstrip("#/")


# ───────────────────────── Firestore (public data only) ─────────────────────────
def decode(v):
    if "stringValue" in v: return v["stringValue"]
    if "integerValue" in v: return int(v["integerValue"])
    if "doubleValue" in v: return float(v["doubleValue"])
    if "booleanValue" in v: return v["booleanValue"]
    if "timestampValue" in v: return v["timestampValue"]
    if "nullValue" in v: return None
    if "mapValue" in v: return {k: decode(x) for k, x in v["mapValue"].get("fields", {}).items()}
    if "arrayValue" in v: return [decode(x) for x in v["arrayValue"].get("values", [])]
    return None


def http_json(u, body=None, timeout=25):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(u, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def fs_base():
    return f"https://firestore.googleapis.com/v1/projects/{PROJECT}/databases/(default)/documents"


def fs_list(col):
    out, token = [], ""
    while True:
        q = f"{fs_base()}/{col}?pageSize=300&key={API_KEY}" + (f"&pageToken={token}" if token else "")
        j = http_json(q)
        for d in j.get("documents", []):
            out.append({"id": d["name"].rsplit("/", 1)[1], **{k: decode(v) for k, v in d.get("fields", {}).items()}})
        token = j.get("nextPageToken")
        if not token:
            return out


def fs_seat_counts():
    body = {"structuredQuery": {"from": [{"collectionId": "seats", "allDescendants": True}],
                                "select": {"fields": [{"fieldPath": "state"}]}}}
    counts = {}
    for row in http_json(f"{fs_base()}:runQuery?key={API_KEY}", body, timeout=40):
        name = row.get("document", {}).get("name", "")
        m = re.search(r"/libraries/([^/]+)/seats/", name)
        if m:
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    return counts


def load_live():
    libs = fs_list("libraries")
    seats = fs_seat_counts()
    reviews = fs_list("reviews")
    return libs, seats, reviews


def load_previous():
    try:
        with urllib.request.urlopen(url("seo/data.json"), timeout=15) as r:
            return json.loads(r.read())
    except Exception:
        return None


# ───────────────────────── data model ─────────────────────────
def build_model(libs, seats, reviews):
    by_lib = {}
    for r in reviews:
        if r.get("libraryId") and isinstance(r.get("rating"), (int, float)):
            by_lib.setdefault(r["libraryId"], []).append(r)
    out, used = [], set()
    for l in libs:
        if l.get("status") not in (None, "active") or not l.get("name") or not l.get("city"):
            continue
        city, area = norm_place(l.get("city")), norm_place(l.get("area"))
        plans = [p for p in (l.get("plans") or []) if isinstance(p, dict) and (p.get("price") or 0) > 0]
        prices = [int(p["price"]) for p in plans]
        total = int(l.get("totalSeats") or 0)
        taken = min(total, seats.get(l["id"], 0))
        rs = sorted(by_lib.get(l["id"], []), key=lambda r: str(r.get("createdAt") or ""), reverse=True)
        s = slug(f"{l['name']} {area} {city}")
        if s in used:
            s = f"{s}-{l['id'][:5].lower()}"
        used.add(s)
        facs = [f for f in (l.get("facilities") or []) if isinstance(f, str)]
        photos = [{"url": ph["url"], "thumb": ph.get("thumb") or ph["url"]} for ph in (l.get("photos") or [])
                  if isinstance(ph, dict) and str(ph.get("url", "")).startswith("https://")][:8]
        g = l.get("gbp") if isinstance(l.get("gbp"), dict) else None
        gbp = {"mapsUri": g.get("mapsUri") or "", "googleRating": g.get("googleRating"), "googleReviews": g.get("googleReviews") or 0} if g else None
        out.append({
            "id": l["id"], "name": l["name"].strip(), "city": city, "area": area,
            "address": l.get("address") or f"{area}, {city}", "lat": l.get("lat"), "lng": l.get("lng"),
            "phone": l.get("phone") or "", "hours": l.get("hours") or "", "about": l.get("about") or "",
            "plans": [{"name": p.get("name", ""), "hours": p.get("hours", ""), "price": int(p["price"])} for p in plans],
            "facilities": facs, "totalSeats": total, "taken": taken, "free": max(0, total - taken),
            "minPrice": min(prices) if prices else None, "maxPrice": max(prices) if prices else None,
            "open24": "Open 24×7" in facs or bool(re.search(r"24\s*[x×*/]\s*7|24\s*h", l.get("hours") or "", re.I)),
            "ac": "AC" in facs, "girls": "Separate girls' section" in facs,
            "rating": round(sum(r["rating"] for r in rs) / len(rs), 1) if rs else None, "ratingCount": len(rs),
            "reviews": [{"name": r.get("name", ""), "rating": r["rating"], "text": r.get("text", "")} for r in rs[:6]],
            "path": f"library/{s}/", "photos": photos, "gbp": gbp,
        })
    return out


# ───────────────────────── layout ─────────────────────────
BRAND_SVG = ('<svg width="26" height="26" viewBox="0 0 32 32" aria-hidden="true"><rect x="3" y="12" width="26" height="5" rx="1.5" fill="currentColor"/>'
             '<rect x="6" y="17" width="3" height="11" rx="1" fill="currentColor"/><rect x="23" y="17" width="3" height="11" rx="1" fill="currentColor"/>'
             '<path d="M20 12V5.5a1.5 1.5 0 0 1 2.4-1.2l3 2.3" stroke="currentColor" stroke-width="2.2" fill="none" stroke-linecap="round"/>'
             '<circle cx="26.5" cy="8" r="2.5" fill="#d9a441"/></svg>')

HEAD_COMMON = f"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#2e6a4e">
<link rel="icon" href="{BASE}icon.svg" type="image/svg+xml">
<link rel="manifest" href="{BASE}manifest.webmanifest">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{BASE}css/style.css">""" + (f'\n<meta name="google-site-verification" content="{e(GSV)}">' if GSV else "")


def fit_title(t, limit=66):
    """Keep titles within what Google shows: drop the brand suffix first, then trailing clauses."""
    if len(t) > limit and t.endswith(" | SeatSathi"):
        t = t[: -len(" | SeatSathi")]
    while len(t) > limit and " – " in t:
        t = t.rsplit(" – ", 1)[0]
    return t


def clip(d, limit=158):
    d = re.sub(r"\s+", " ", d).strip()
    if len(d) <= limit:
        return d
    cut = d[: limit - 1].rsplit(" ", 1)[0].rstrip(",.;:–-")
    return cut + "…"


def seo_head(title, desc, path, robots="index,follow", jsonld=(), og_type="website", og_image=None):
    title, desc = fit_title(title), clip(desc)
    canon = url(path)
    ld = "".join(f'\n<script type="application/ld+json">{json.dumps(j, ensure_ascii=False, separators=(",", ":"))}</script>' for j in jsonld)
    return f"""<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{e(canon)}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="SeatSathi">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(canon)}">
<meta property="og:image" content="{e(og_image or SITE_URL + '/og.png')}">
<meta property="og:locale" content="en_IN">
<meta name="twitter:card" content="summary_large_image">{ld}"""


def site_header():
    nav = [("library-near-me/", "Library near me"), ("libraries/", "Libraries by city"),
           ("current-affairs/", "Current affairs"), ("for-library-owners/", "For owners")]
    links = "".join(f'<a href="{href(p)}">{t}</a>' for p, t in nav)
    return f"""<a class="skip" href="#main">Skip to content</a>
<header class="site-head"><div class="wrap head-row">
<a href="{BASE}" class="brand" aria-label="SeatSathi home">{BRAND_SVG}<span>SeatSathi</span></a>
<button id="menu-toggle" class="menu-toggle" aria-controls="site-nav" aria-expanded="false">Menu</button>
<nav id="site-nav" class="site-nav" aria-label="Main"><div class="nav-links">{links}</div>
<div class="nav-user"><a class="btn small" href="{app('find')}">Book a seat</a></div></nav>
</div></header>"""


def site_footer(cities_with_pages):
    pop = [c for c in POPULAR if c in cities_with_pages] + [c for c in sorted(cities_with_pages) if c not in POPULAR]
    city_links = "".join(f'<li><a href="{href("libraries/" + slug(c) + "/")}">Library in {e(c)}</a></li>' for c in pop[:12])
    news_links = "".join(f'<li><a href="{href("current-affairs/" + slug(c) + "/")}">{e(c)} news today</a></li>' for c in pop[:6])
    return f"""<footer class="site-foot"><div class="wrap foot-cols">
<div><p class="foot-brand">SeatSathi</p><p class="small">Find a self-study library seat near you, book it online and pay the library directly.</p>
<ul class="foot-links"><li><a href="{href('library-near-me/')}">Library near me</a></li><li><a href="{href('for-library-owners/')}">List your library</a></li><li><a href="{app('find')}">Live seat maps</a></li><li><a href="{href('privacy/')}">Privacy policy</a></li></ul></div>
<div><p class="foot-head">Libraries by city</p><ul class="foot-links">{city_links}<li><a href="{href('libraries/')}">All cities</a></li></ul></div>
<div><p class="foot-head">Current affairs</p><ul class="foot-links">{news_links}<li><a href="{href('current-affairs/')}">All news</a></li></ul></div>
</div></footer>"""


def page(title, desc, path, body, *, robots="index,follow", jsonld=(), cities=(), og_type="website", data_attr="", og_image=None):
    return f"""<!doctype html>
<html lang="en-IN">
<head>
{HEAD_COMMON}
{seo_head(title, desc, path, robots, jsonld, og_type, og_image)}
</head>
<body{data_attr}>
{site_header()}
<main id="main" tabindex="-1">
{body}
</main>
{site_footer(cities)}
<script src="{BASE}js/seo.js" defer></script>
</body>
</html>
"""


def crumbs(items):
    """items: [(name, path or None)] → (html, jsonld)"""
    parts = []
    for i, (name, p) in enumerate(items):
        parts.append(f'<a href="{href(p)}">{e(name)}</a>' if p is not None and i < len(items) - 1 else f'<span aria-current="page">{e(name)}</span>')
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, **({"item": url(p)} if p is not None else {})} for i, (n, p) in enumerate(items)]}
    return f'<nav class="crumbs" aria-label="Breadcrumb">{" / ".join(parts)}</nav>', ld


def faq_block(qas, heading="Frequently asked questions"):
    body = "".join(f'<details class="faq"><summary>{e(q)}</summary><div>{a}</div></details>' for q, a in qas)
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", "", a)}} for q, a in qas]}
    return f'<section class="wrap seo-sec"><h2>{e(heading)}</h2>{body}</section>', ld


def lib_card(l, show_city=False, dist=None):
    pct = round(l["taken"] / l["totalSeats"] * 100) if l["totalSeats"] else 0
    facs = "".join(f"<span>{e(f)}</span>" for f in l["facilities"][:5]) + (f"<span>+{len(l['facilities']) - 5}</span>" if len(l["facilities"]) > 5 else "")
    rating = (f'<span class="stars" aria-label="{l["rating"]} out of 5">{"★" * round(l["rating"])}{"☆" * (5 - round(l["rating"]))}</span> '
              f'<span class="small">{l["rating"]} ({l["ratingCount"]})</span>') if l["rating"] else '<span class="muted small">New listing</span>'
    loc = f'{e(l["area"])}{", " if l["area"] else ""}{e(l["city"])}'
    cover = l["photos"][0] if l.get("photos") else None
    thumb = (f'<a href="{href(l["path"])}" class="lib-thumb" tabindex="-1" aria-hidden="true"><img src="{e(cover["thumb"])}" alt="" loading="lazy" '
             f'referrerpolicy="no-referrer" onerror="this.closest(\'li\').classList.remove(\'has-photo\');this.parentElement.remove()"></a>') if cover else ""
    badge = ' <span class="chip chip-paid">Verified on Google</span>' if l.get("gbp") else ""
    return f"""<li class="lib-row{' has-photo' if cover else ''}" data-lat="{l['lat'] or ''}" data-lng="{l['lng'] or ''}">{thumb}
<a href="{href(l['path'])}" class="lib-main"><h3>{e(l['name'])}{badge}</h3>
<p class="muted">{loc}<span class="dist">{(' · ' + fmt_km(dist) + ' away') if dist is not None else ''}</span></p>
<p class="small">{e(l['hours'])}</p><p class="facs">{facs}</p></a>
<div class="lib-side"><p class="price">{inr(l['minPrice']) if l['minPrice'] else '—'}<small>/month from</small></p>
<div class="occ" title="{l['taken']} of {l['totalSeats']} seats taken"><span style="width:{pct}%"></span></div>
<p class="small">{f"<strong>{l['free']}</strong> of {l['totalSeats']} seats free" if l['free'] else 'Full — join the waitlist'}</p>
<p>{rating}</p><a class="btn small" href="{app('lib/' + l['id'])}">View seats</a></div></li>"""


def lib_list(libs, **kw):
    return f'<ul class="lib-list" data-sortable>{"".join(lib_card(l, **kw) for l in libs)}</ul>'


def headlines(key, n=6):
    f = SITE / "news" / f"{key}.json"
    try:
        items = json.loads(f.read_text(encoding="utf-8")).get("items", [])
    except Exception:
        return [], None
    cutoff = time.time() * 1000 - 36 * 3600 * 1000
    items = [i for i in items if not i.get("p") or i["p"] >= cutoff][:n]
    upd = json.loads(f.read_text(encoding="utf-8")).get("updated")
    return items, upd


def news_list(items, start=1):
    out = []
    for i in items:
        t, s = i.get("t", ""), i.get("s", "")
        if s and t.endswith(" - " + s):
            t = t[: -(len(s) + 3)]
        ago = ""
        if i.get("p"):
            h = max(0, round((time.time() * 1000 - i["p"]) / 3600000))
            ago = " · just now" if h < 1 else f" · {h} h ago"
        out.append(f'<li><a href="{e(i.get("l"))}" target="_blank" rel="noopener nofollow">{e(t)}</a><p class="small muted">{e(s)}{ago}</p></li>')
    return f'<ol class="news-list" start="{start}">{"".join(out)}</ol>'


# ───────────────────────── pages ─────────────────────────
def city_stats(libs):
    return {
        "n": len(libs), "free": sum(l["free"] for l in libs), "seats": sum(l["totalSeats"] for l in libs),
        "min": min([l["minPrice"] for l in libs if l["minPrice"]], default=None),
        "max": max([l["maxPrice"] for l in libs if l["maxPrice"]], default=None),
        "med": median([l["minPrice"] for l in libs if l["minPrice"]]),
        "ac": [l for l in libs if l["ac"]], "h24": [l for l in libs if l["open24"]], "girls": [l for l in libs if l["girls"]],
    }


def choose_guide(place, st):
    fact_line = ""
    n = st["n"]
    if n == 1:
        has = [t for ok, t in [(st["ac"], "has AC"), (st["h24"], "is open 24×7"), (st["girls"], "has a separate girls' section")] if ok]
        if has:
            fact_line = f"<p>The library listed in {e(place)} {human_list(has, 3)}.</p>"
    elif n > 1:
        a, h, g = len(st["ac"]), len(st["h24"]), len(st["girls"])
        parts = [t for c, t in [(a, f"{a} {'has' if a == 1 else 'have'} AC"), (h, f"{h} {'is' if h == 1 else 'are'} open 24×7"),
                                (g, f"{g} {'has' if g == 1 else 'have'} a separate girls' section")] if c]
        if parts:
            fact_line = f"<p>Of the {n} libraries listed in {e(place)}, {human_list(parts, 3)}.</p>"
    return f"""<section class="wrap seo-sec prose"><h2>How to choose a study library in {e(place)}</h2>{fact_line}
<ul class="ticks">
<li><strong>Timings that match your routine.</strong> Full-day, morning and evening shifts are usually priced differently; night owls should look for 24×7 halls.</li>
<li><strong>Cooling and power backup.</strong> Summers are long — check for AC and an inverter or generator so the fans and lights stay on.</li>
<li><strong>A desk you can keep.</strong> A fixed, numbered seat with a lamp, a charging point and a locker saves you carrying books every day.</li>
<li><strong>Silence rules.</strong> Ask whether phones and group study are allowed in the main hall or only in a discussion room.</li>
<li><strong>Distance.</strong> A library within a short walk or ride is the one you will actually go to every day.</li>
<li><strong>Clear fees.</strong> Know the monthly fee, the due date and whether there is a deposit before you pay.</li>
</ul></section>"""


def build_city(city, libs, all_libs, areas, cities_with_pages):
    cslug = slug(city)
    path = f"libraries/{cslug}/"
    st = city_stats(libs)
    state = CITY_STATE.get(city)
    ctr = CENTROIDS.get(city)
    libs = sorted(libs, key=lambda l: (-(l["free"] > 0), l["minPrice"] or 1e9))
    title = f"Library in {city} for Self Study – Fees & Free Seats | SeatSathi"
    if st["n"]:
        desc = (f"Compare {st['n']} self-study {'library' if st['n'] == 1 else 'libraries'} in {city}: {st['free']} seats free now, monthly fees from "
                f"{inr(st['min'])}. See AC, 24×7 and girls-only options, then book your seat online.")
        lede = (f"{st['n']} self-study {'library is' if st['n'] == 1 else 'libraries are'} listed in {e(city)}, with "
                f"<strong>{st['free']} free seats</strong> right now. Monthly fees start at <strong>{inr(st['min'])}</strong>. "
                f"Pick a library, choose your exact desk on the live seat map and pay the owner directly.")
    else:
        desc = (f"Find a self-study library in {city}: compare fees, timings, AC and free seats, and book your desk online. "
                f"Library owners in {city} can list their reading room free.")
        lede = (f"No self-study libraries in {e(city)} are listed on SeatSathi yet. Libraries are being added by their owners — "
                f"check back soon, try the <a href=\"{href('library-near-me/')}\">library near me</a> search, or if you run a library in {e(city)}, "
                f"<a href=\"{href('for-library-owners/')}\">list it free</a>.")
    cr, cr_ld = crumbs([("Home", ""), ("Libraries", "libraries/"), (city, None)])

    area_html = ""
    if areas:
        area_html = f"""<section class="wrap seo-sec"><h2>Libraries by area in {e(city)}</h2><ul class="city-grid">
{''.join(f'<li><a href="{href(a["path"])}">{e(a["name"])}</a><span>{a["n"]} {"library" if a["n"] == 1 else "libraries"}</span></li>' for a in areas)}</ul></section>"""

    qas = []
    if st["n"]:
        qas.append((f"What is the fee of a self-study library in {city}?",
                    f"Listed libraries in {city} charge between {inr(st['min'])} and {inr(st['max'])} a month. Half of them start at {inr(st['med'])} or less. "
                    f"Morning, evening and full-day plans are priced separately; each library page shows every plan."))
        qas.append((f"Which libraries in {city} are open 24 hours?",
                    (f"{human_list([l['name'] for l in st['h24']])} {'is' if len(st['h24']) == 1 else 'are'} listed as open 24×7." if st["h24"]
                     else f"None of the libraries listed in {city} are open 24×7 at the moment.")))
        qas.append((f"Is there an AC library in {city}?",
                    (f"Yes — {human_list([l['name'] for l in st['ac']])} {'is' if len(st['ac']) == 1 else 'are'} air-conditioned." if st["ac"]
                     else f"None of the libraries listed in {city} mention AC yet.")))
    qas.append((f"How do I book a library seat in {city}?",
                "Open a library, tap a free (green) desk on its seat map and confirm your details. Pay the monthly fee to the owner by UPI or bank transfer "
                "and enter the transaction ID. The owner confirms it and the seat is yours for the month."))
    qas.append((f"How do I find a library near me in {city}?",
                f"Use the <a href=\"{href('library-near-me/')}\">library near me</a> page and allow location: libraries are sorted by distance with fees and free seats."))

    faq_html, faq_ld = faq_block(qas)
    items, _ = headlines(f"city-{cslug}", 6)
    news_html = ""
    if items:
        news_html = f"""<section class="wrap seo-sec"><div class="row-between"><h2>{e(city)} news today</h2>
<a href="{href('current-affairs/' + cslug + '/')}">All {e(city)} headlines</a></div>{news_list(items)}</section>"""
    others = sorted([c for c in cities_with_pages if c != city], key=lambda c: (CITY_STATE.get(c) != state, km(ctr, CENTROIDS.get(c)) or 9e9))[:10]
    nearby = f"""<section class="wrap seo-sec"><h2>Libraries in other cities</h2><ul class="pill-links">
{''.join(f'<li><a href="{href("libraries/" + slug(c) + "/")}">Library in {e(c)}</a></li>' for c in others)}</ul></section>"""

    list_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": f"Self-study libraries in {city}",
               "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": url(l["path"]), "name": l["name"]} for i, l in enumerate(libs)]}
    body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>Study libraries in {e(city)}</h1><p class="lede-s">{lede}</p></div>
<div class="row"><a class="btn" href="{app('find?city=' + urllib.parse.quote(city))}">Open live seat maps</a>
{('<button class="btn ghost" data-near>Sort by distance from me</button>') if st['n'] > 1 else ''}</div></div>
{('<div class="kpis"><div class="kpi"><span>Libraries listed</span><strong>' + str(st['n']) + '</strong><em>in ' + e(city) + '</em></div>'
  '<div class="kpi"><span>Seats free now</span><strong>' + str(st['free']) + '</strong><em>of ' + str(st['seats']) + ' seats</em></div>'
  '<div class="kpi"><span>Fees from</span><strong>' + inr(st['min']) + '</strong><em>per month</em></div>'
  '<div class="kpi"><span>Open 24×7</span><strong>' + str(len(st['h24'])) + '</strong><em>' + str(len(st['ac'])) + ' with AC</em></div></div>') if st['n'] else ''}
{lib_list(libs) if libs else ''}
<p class="small muted updated">Seat availability updated {NOW.strftime('%d %b %Y, %I:%M %p')} IST. Live status is on each library's seat map.</p>
</section>
{area_html}
{choose_guide(city, st)}
{faq_html}
{news_html}
{nearby}"""
    return path, page(title, desc, path, body, jsonld=[cr_ld, list_ld, faq_ld], cities=cities_with_pages, data_attr=f' data-city="{e(city)}"')


def build_area(city, area, libs, sibling_areas, cities_with_pages, hub=False):
    path = f"libraries/{slug(city)}/{slug(area)}/"
    st = city_stats(libs)
    title = f"Library in {area}, {city} – Self Study Seats & Fees | SeatSathi"
    if st["n"]:
        desc = (f"{st['n']} self-study {'library' if st['n'] == 1 else 'libraries'} in {area}, {city} with {st['free']} free seats. "
                f"Fees from {inr(st['min'])}/month. Compare AC, timings and facilities and book a desk online.")
        lede = (f"{st['n']} {'library' if st['n'] == 1 else 'libraries'} in {e(area)} — <strong>{st['free']} seats free</strong>, fees from "
                f"<strong>{inr(st['min'])}</strong> a month.")
    else:
        desc = f"Self-study libraries in {area}, {city}: compare fees, free seats and facilities, and book your desk online."
        lede = (f"No libraries in {e(area)} are listed yet. See all <a href=\"{href('libraries/' + slug(city) + '/')}\">libraries in {e(city)}</a> "
                f"or <a href=\"{href('for-library-owners/')}\">list your library</a> here free.")
    cr, cr_ld = crumbs([("Home", ""), ("Libraries", "libraries/"), (city, f"libraries/{slug(city)}/"), (area, None)])
    sib = "".join(f'<li><a href="{href(a["path"])}">Library in {e(a["name"])}</a></li>' for a in sibling_areas if a["name"] != area)
    qas = []
    if st["n"]:
        qas.append((f"What is the monthly fee of a library in {area}?",
                    f"Listed libraries in {area}, {city} start at {inr(st['min'])} a month and go up to {inr(st['max'])}, depending on the plan and timings."))
    qas.append((f"Is there a library near {area} open at night?",
                (f"{human_list([l['name'] for l in st['h24']])} {'is' if len(st['h24']) == 1 else 'are'} open 24×7." if st["h24"]
                 else f"No 24×7 library is listed in {area} yet; check other areas of <a href=\"{href('libraries/' + slug(city) + '/')}\">{e(city)}</a>.")))
    faq_html, faq_ld = faq_block(qas)
    body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>Study libraries in {e(area)}, {e(city)}</h1><p class="lede-s">{lede}</p></div>
{('<button class="btn ghost" data-near>Sort by distance from me</button>') if st['n'] > 1 else ''}</div>
{lib_list(sorted(libs, key=lambda l: (-(l['free'] > 0), l['minPrice'] or 1e9))) if libs else ''}
</section>
{('<section class="wrap seo-sec"><h2>Nearby areas in ' + e(city) + '</h2><ul class="pill-links">' + sib + '</ul></section>') if sib else ''}
{faq_html}"""
    robots = "index,follow" if st["n"] else "noindex,follow"
    return path, page(title, desc, path, body, robots=robots, jsonld=[cr_ld, faq_ld], cities=cities_with_pages, data_attr=f' data-city="{e(city)}"'), robots


def build_library(l, all_libs, cities_with_pages, area_paths):
    city, area = l["city"], l["area"]
    near = sorted([(km((l["lat"], l["lng"]), (o["lat"], o["lng"])), o) for o in all_libs
                   if o["id"] != l["id"] and o["lat"] and l["lat"]], key=lambda x: x[0])
    near = [(d, o) for d, o in near if d is not None and d < 25][:5]
    price = f"{inr(l['minPrice'])}" + (f"–{inr(l['maxPrice'])}" if l["maxPrice"] and l["maxPrice"] != l["minPrice"] else "") if l["minPrice"] else ""
    title = f"{l['name']}, {area + ', ' if area else ''}{city} – Fees & Seats | SeatSathi"
    if len(fit_title(title)) < len(f"{l['name']}, {area}, {city}") or len(title) > 80:
        title = f"{l['name']}, {city} – Fees & Seats | SeatSathi"
    fac_txt = human_list(l["facilities"], 5)
    desc = (f"{l['name']} is a self-study library in {area + ', ' if area else ''}{city} with {l['totalSeats']} seats"
            f"{f' ({l["free"]} free now)' if l['totalSeats'] else ''}. "
            + (f"Monthly fee {price}. " if price else "") + (f"{fac_txt}. " if fac_txt else "") + "See the seat map and book online.")
    crumb_items = [("Home", ""), ("Libraries", "libraries/"), (city, f"libraries/{slug(city)}/")]
    if area and area_paths.get((city, area)):
        crumb_items.append((area, area_paths[(city, area)]))
    crumb_items.append((l["name"], None))
    cr, cr_ld = crumbs(crumb_items)
    state = CITY_STATE.get(city)
    ld = {"@context": "https://schema.org", "@type": "Library", "@id": url(l["path"]) + "#library", "name": l["name"], "url": url(l["path"]),
          "image": [p["url"] for p in l["photos"]] or SITE_URL + "/og.png", "description": l["about"] or desc,
          "address": {"@type": "PostalAddress", "streetAddress": l["address"], "addressLocality": city, **({"addressRegion": state} if state else {}), "addressCountry": "IN"}}
    if l.get("gbp") and l["gbp"].get("mapsUri"):
        ld["sameAs"] = [l["gbp"]["mapsUri"]]
    if l["phone"]:
        ld["telephone"] = "+91" + re.sub(r"\D", "", l["phone"])[-10:]
    if l["lat"] and l["lng"]:
        ld["geo"] = {"@type": "GeoCoordinates", "latitude": l["lat"], "longitude": l["lng"]}
    if price:
        ld["priceRange"] = price
    if l["facilities"]:
        ld["amenityFeature"] = [{"@type": "LocationFeatureSpecification", "name": f, "value": True} for f in l["facilities"]]
    if l["open24"]:
        ld["openingHoursSpecification"] = {"@type": "OpeningHoursSpecification", "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], "opens": "00:00", "closes": "23:59"}
    if l["rating"]:
        ld["aggregateRating"] = {"@type": "AggregateRating", "ratingValue": l["rating"], "reviewCount": l["ratingCount"], "bestRating": 5, "worstRating": 1}
        ld["review"] = [{"@type": "Review", "author": {"@type": "Person", "name": r["name"] or "Student"},
                         "reviewRating": {"@type": "Rating", "ratingValue": r["rating"], "bestRating": 5}, "reviewBody": r["text"]} for r in l["reviews"] if r["text"]]

    plans = "".join(f'<tr><td><strong>{e(p["name"])}</strong><br><span class="small muted">{e(p["hours"])}</span></td><td class="num">{inr(p["price"])}<span class="small muted">/month</span></td></tr>' for p in l["plans"])
    reviews = "".join(f'<div class="review"><p><span class="stars">{"★" * int(r["rating"])}{"☆" * (5 - int(r["rating"]))}</span> <strong>{e(r["name"])}</strong></p><p>{e(r["text"])}</p></div>' for r in l["reviews"])
    maps = f"https://www.google.com/maps/dir/?api=1&destination={l['lat']},{l['lng']}" if l["lat"] else f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(l['name'] + ' ' + l['address'])}"
    osm = ""
    if l["lat"] and l["lng"]:
        d = 0.006
        bbox = f"{l['lng'] - d},{l['lat'] - d},{l['lng'] + d},{l['lat'] + d}"
        osm = f'<iframe class="osm" title="Map of {e(l["name"])}" loading="lazy" src="https://www.openstreetmap.org/export/embed.html?bbox={bbox}&amp;layer=mapnik&amp;marker={l["lat"]},{l["lng"]}"></iframe>'
    near_html = ""
    if near:
        near_html = (f'<section class="wrap seo-sec"><h2>Other libraries near {e(l["name"])}</h2>'
                     f'<ul class="lib-list">{"".join(lib_card(o, show_city=True, dist=d) for d, o in near)}</ul></section>')
    loc_line = f"{e(area)}{', ' if area else ''}{e(city)}"
    gallery = ""
    if l.get("photos"):
        gallery = ('<ul class="photo-strip" aria-label="Photos of ' + e(l["name"]) + '">' + "".join(
            f'<li><a href="{e(p["url"])}" target="_blank" rel="noopener"><img src="{e(p["thumb"])}" alt="{e(l["name"])}, {e(city)} – photo {i + 1}" '
            f'loading="{"eager" if i < 3 else "lazy"}" referrerpolicy="no-referrer" onerror="this.closest(\'li\').remove()"></a></li>' for i, p in enumerate(l["photos"])) + "</ul>")
    phone = re.sub(r"\D", "", l["phone"])[-10:]
    body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>{e(l['name'])}</h1><p class="muted">Self-study library in {loc_line}{' · <span class="chip chip-paid">Verified on Google</span>' if l.get('gbp') else ''}</p><p class="small">{e(l['address'])}</p>
{f'<p class="small">Google rating ★ {e(l["gbp"]["googleRating"])} ({e(l["gbp"]["googleReviews"])} reviews)</p>' if l.get('gbp') and l['gbp'].get('googleRating') else ''}</div>
<div class="row"><a class="btn" href="{app('lib/' + l['id'])}">See live seat map &amp; book</a>
{f'<a class="btn ghost" href="tel:+91{phone}">Call</a>' if phone else ''}
<a class="btn ghost" href="{e(maps)}" target="_blank" rel="noopener">Directions</a></div></div>
{gallery}
<div class="kpis"><div class="kpi"><span>Monthly fee</span><strong>{inr(l['minPrice']) if l['minPrice'] else '—'}</strong><em>{'up to ' + inr(l['maxPrice']) if l['maxPrice'] and l['maxPrice'] != l['minPrice'] else 'per month'}</em></div>
<div class="kpi"><span>Seats free</span><strong>{l['free']}<small>/{l['totalSeats']}</small></strong><em>as of {NOW.strftime('%d %b, %I:%M %p')}</em></div>
<div class="kpi"><span>Timings</span><strong class="kpi-text">{e(l['hours'] or '—')}</strong><em>{'open all night' if l['open24'] else 'daily'}</em></div>
<div class="kpi"><span>Rating</span><strong>{l['rating'] or '—'}</strong><em>{str(l['ratingCount']) + ' review' + ('' if l['ratingCount'] == 1 else 's') if l['ratingCount'] else 'no reviews yet'}</em></div></div>
<div class="lib-grid">
<div class="stack">
{f'<div class="panel"><h2 class="h3">About {e(l["name"])}</h2><p>{e(l["about"])}</p></div>' if l['about'] else ''}
<div class="panel"><h2 class="h3">Facilities</h2>{('<ul class="fac-list">' + ''.join(f'<li>{e(f)}</li>' for f in l['facilities']) + '</ul>') if l['facilities'] else '<p class="muted">Not listed yet.</p>'}</div>
{f'<div class="panel"><h2 class="h3">Location</h2>{osm}<p class="small">{e(l["address"])}</p></div>' if osm else ''}
</div>
<aside class="stack"><div class="panel"><h2 class="h3">Monthly fees</h2><table class="plain"><tbody>{plans or '<tr><td class="muted">Ask the library</td></tr>'}</tbody></table>
<p class="small muted">Fees are paid directly to the library by UPI or bank transfer.</p>
<a class="btn wide" href="{app('lib/' + l['id'])}">Choose a seat</a></div></aside>
</div>
{f'<h2>Reviews</h2>{reviews}' if reviews else ''}
</section>
{near_html}
<section class="wrap seo-sec"><ul class="pill-links">
<li><a href="{href('libraries/' + slug(city) + '/')}">All libraries in {e(city)}</a></li>
{f'<li><a href="{href(area_paths[(city, area)])}">Libraries in {e(area)}</a></li>' if area and area_paths.get((city, area)) else ''}
<li><a href="{href('library-near-me/')}">Library near me</a></li>
{f'<li><a href="{href("current-affairs/" + slug(city) + "/")}">{e(city)} news today</a></li>' if city in CITIES else ''}</ul></section>"""
    return l["path"], page(title, desc, l["path"], body, jsonld=[cr_ld, ld], cities=cities_with_pages, og_type="place", data_attr=f' data-city="{e(city)}"',
                           og_image=l["photos"][0]["url"] if l.get("photos") else None)


def build_near_me(all_libs, city_counts, cities_with_pages):
    path = "library-near-me/"
    n = len(all_libs)
    title = "Library Near Me for Self Study – Fees, AC & 24×7 | SeatSathi"
    desc = ("Find a self-study library near you: sort study libraries and reading rooms by distance, compare monthly fees, AC, 24-hour timings "
            "and free seats, then book your desk online.")
    cr, cr_ld = crumbs([("Home", ""), ("Library near me", None)])
    grid = "".join(f'<li><a href="{href("libraries/" + slug(c) + "/")}">Library in {e(c)}</a><span>{city_counts.get(c) or ""}</span></li>'
                   for c in sorted(cities_with_pages, key=lambda c: (-city_counts.get(c, 0), c)))
    qas = [
        ("How do I find a library near me for self study?",
         "Tap “Use my location” on this page. SeatSathi sorts every listed self-study library by distance and shows its monthly fee, timings, facilities and how many seats are free. Open one to pick your exact desk."),
        ("What is the fee of a self-study library near me?",
         "Each library sets its own monthly fee, usually with cheaper morning or evening shifts and a higher full-day or 24-hour plan. Every listing shows all its plans before you book, so you can filter by budget."),
        ("Is there an AC library or a 24-hour library near me?",
         "Use the AC and 24×7 filters after sharing your location. Only libraries that list those facilities are shown."),
        ("What is the difference between a public library and a self-study library?",
         "A public or government library lends books and is free or nearly free, but seats are not reserved. A self-study library (also called a reading room or study point) rents you a fixed desk for a monthly fee, usually with Wi-Fi, charging points, lockers and long opening hours — popular with students preparing for competitive exams."),
        ("Can I book a library seat online?",
         "Yes. Choose a free desk on the library's seat map, pay the owner by UPI or bank transfer and enter the transaction ID. The seat is held for you while the owner confirms the payment."),
    ]
    faq_html, faq_ld = faq_block(qas)
    body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>Find a self-study library near me</h1>
<p class="lede-s">Share your location to see study libraries and reading rooms around you, nearest first — with monthly fees, timings and free seats. {n} {'library is' if n == 1 else 'libraries are'} listed across India.</p></div></div>
<div class="panel near-panel" id="near-app">
<div class="row"><button class="btn big" data-locate>Use my location</button><span class="small muted" data-status>Your location stays on your phone; it's only used to sort libraries.</span></div>
<div class="chips" role="group" aria-label="Filters"><button class="chip-btn" data-f="ac" aria-pressed="false">AC</button><button class="chip-btn" data-f="h24" aria-pressed="false">Open 24×7</button>
<button class="chip-btn" data-f="girls" aria-pressed="false">Girls' section</button><button class="chip-btn" data-f="free" aria-pressed="false">Seats free now</button>
<button class="chip-btn" data-f="budget" aria-pressed="false">Under ₹1,000</button></div>
<div data-city-hint></div>
<ul class="lib-list" data-results></ul>
</div>
</section>
<section class="wrap seo-sec"><h2>Libraries by city</h2><ul class="city-grid">{grid}</ul></section>
{choose_guide("your area", {"n": 0})}
{faq_html}"""
    return path, page(title, desc, path, body, jsonld=[cr_ld, faq_ld], cities=cities_with_pages, data_attr=' data-page="near-me"')


def build_libraries_index(city_counts, cities_with_pages):
    path = "libraries/"
    by_state = {}
    for c in cities_with_pages:
        by_state.setdefault(CITY_STATE.get(c, "Other cities"), []).append(c)
    sections = "".join(
        f'<h2 class="h3">{e(s)}</h2><ul class="city-grid">' +
        "".join(f'<li><a href="{href("libraries/" + slug(c) + "/")}">Library in {e(c)}</a><span>{city_counts.get(c) or ""}</span></li>' for c in sorted(cs)) + "</ul>"
        for s, cs in sorted(by_state.items(), key=lambda x: (x[0] == "Other cities", -sum(city_counts.get(c, 0) for c in x[1]), x[0])))
    total = sum(city_counts.values())
    title = "Self-Study Libraries by City in India – Fees & Free Seats | SeatSathi"
    desc = f"Browse {total} self-study libraries and reading rooms across Indian cities. Compare fees, timings and facilities, and book a seat online."
    cr, cr_ld = crumbs([("Home", ""), ("Libraries", None)])
    body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>Study libraries by city</h1><p class="lede-s">Pick your city to compare self-study libraries — monthly fees, AC, 24×7 timings and seats free right now.</p></div>
<a class="btn ghost" href="{href('library-near-me/')}">Find one near me</a></div>
<div data-city-hint></div>
{sections}</section>"""
    return path, page(title, desc, path, body, jsonld=[cr_ld], cities=cities_with_pages)


def build_owners(cities_with_pages, total_libs):
    path = "for-library-owners/"
    title = "Library Management Software for Self-Study Libraries – Free | SeatSathi"
    desc = ("Free software to run your self-study library: seat map, monthly fee tracking, WhatsApp fee reminders, vacant-seat alerts, "
            "reports — and a listing that brings students from Google.")
    cr, cr_ld = crumbs([("Home", ""), ("For library owners", None)])
    feats = [
        ("Seat map of your hall", "See who sits where and whose fee is paid, due soon, due or overdue — colour-coded, desk by desk."),
        ("Fee dates that follow your rules", "Everyone pays on the same date, or each student on their joining date, with a grace period you choose."),
        ("One-tap fee reminders", "WhatsApp or SMS opens with the reminder already written — name, seat, amount, due date and your UPI ID."),
        ("Free seats of non-payers", "Mark a seat vacant in one tap, or let it free up automatically after the number of overdue days you set."),
        ("Online bookings", "Students find your library, pick a free desk and pay you directly by UPI. You confirm and they're in."),
        ("Reports", "Monthly collection, occupancy, joins and leavers, overdue list — and export to Excel."),
        ("A page on Google", "Your library gets its own page with fees, facilities and seats free, linked from your city and area pages."),
        ("Bring your current students", "Paste your existing list from Excel; walk-in students don't need an account."),
        ("Fill it from Google", "Already on Google Maps? Sign in with the Google account that manages your Business Profile and your name, address, hours and photos fill in automatically."),
    ]
    qas = [
        ("How much does SeatSathi cost for library owners?", "Listing your library and managing seats, fees and reminders is free."),
        ("How do students pay me?", "Directly to your UPI ID or bank account. SeatSathi never holds the money — you confirm each payment once it shows in your UPI app."),
        ("Can I manage more than one library?", "Yes. Add each branch and switch between them from the dashboard."),
        ("Do reminders go automatically?", "Each reminder opens WhatsApp or SMS on your phone with the message ready; you tap send. Fully automatic messages need a paid SMS provider and can be added later."),
        ("Will my library show on Google?", "Every listed library gets its own crawlable page and appears on the city and area pages (for example “library in Jaipur”). Also keep your Google Business Profile up to date — it powers the map results for “library near me”."),
    ]
    faq_html, faq_ld = faq_block(qas)
    sw = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "SeatSathi for library owners", "applicationCategory": "BusinessApplication",
          "operatingSystem": "Web, Android, iOS (browser)", "url": url(path), "offers": {"@type": "Offer", "price": "0", "priceCurrency": "INR"},
          "description": desc}
    body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>Run your self-study library from one screen</h1>
<p class="lede-s">Seats, monthly fees, reminders and reports for reading rooms and study libraries — and students who find you online. Free to use.</p></div>
<div class="row"><a class="btn big" href="{app('login?as=owner')}">List your library free</a></div></div>
<ul class="feature-grid">{''.join(f'<li><h2 class="h3">{e(t)}</h2><p>{e(d)}</p></li>' for t, d in feats)}</ul>
</section>
<section class="wrap steps"><h2>Get started in three steps</h2><ol>
<li><strong>Add your library</strong><span>Name, location pin, seats, plans and fees, facilities, UPI ID.</span></li>
<li><strong>Add current students</strong><span>Paste your list or tap each seat on the map.</span></li>
<li><strong>Share your link</strong><span>Put it on WhatsApp and your Google Business Profile.</span></li>
<li><strong>Collect on time</strong><span>Reminders go out a few days before each due date.</span></li></ol></section>
{faq_html}"""
    return path, page(title, desc, path, body, jsonld=[cr_ld, sw, faq_ld], cities=cities_with_pages)


def build_news(cities_with_pages):
    """Returns list of (path, html)."""
    out = []
    groups = [("India", "india", "india"), ("World", "world", "world")]
    groups += [(c, slug(c), f"city-{slug(c)}") for c in CITIES]
    groups += [(s, slug(s), f"state-{slug(s)}") for s in STATES]
    groups += [(t, slug(t), f"topic-{slug(t)}") for t in TOPICS]
    built = []
    for label, key, feed in groups:
        items, upd = headlines(feed, 40)
        if not items:
            continue
        path = f"current-affairs/{key}/"
        is_city, is_state = label in CITIES, label in STATES
        when = NOW.strftime("%d %B %Y")
        if is_city:
            title = f"{label} News Today ({NOW.strftime('%d %b %Y')}) – Latest Headlines | SeatSathi"
            h1 = f"{label} news today"
            desc = f"Top {label} news from the last 24 hours, updated every 3 hours: {len(items)} headlines from leading publications. Free daily current affairs for exam preparation."
        elif is_state:
            title = f"{label} Current Affairs Today ({NOW.strftime('%d %b %Y')}) – Latest News | SeatSathi"
            h1 = f"{label} current affairs today"
            desc = f"{label} current affairs and news from the last 24 hours — {len(items)} headlines, refreshed every 3 hours. Useful for state PSC and other exam preparation."
        elif label in TOPICS:
            title = f"{label} Current Affairs Today – Latest Headlines | SeatSathi"
            h1 = f"{label}: current affairs today"
            desc = f"Latest {label.lower()} news from India in the last 24 hours, refreshed every 3 hours, for exam preparation."
        else:
            title = f"{label} Current Affairs Today ({NOW.strftime('%d %b %Y')}) – Top Headlines | SeatSathi"
            h1 = f"{label} current affairs today"
            desc = f"Top {label} news from the last 24 hours — {len(items)} headlines, updated every 3 hours. Daily current affairs for UPSC, SSC, banking and state exams."
        cr, cr_ld = crumbs([("Home", ""), ("Current affairs", "current-affairs/"), (label, None)])
        upd_txt = datetime.fromtimestamp(upd / 1000, IST).strftime("%d %b %Y, %I:%M %p") if upd else when
        related = ""
        if is_city:
            st = CITY_STATE.get(label)
            related = (f'<li><a href="{href("libraries/" + slug(label) + "/")}">Study libraries in {e(label)}</a></li>'
                       + (f'<li><a href="{href("current-affairs/" + slug(st) + "/")}">{e(st)} current affairs</a></li>' if st in STATES else ""))
        elif is_state:
            related = "".join(f'<li><a href="{href("current-affairs/" + slug(c) + "/")}">{e(c)} news today</a></li>' for c in CITIES if CITY_STATE.get(c) == label)
        body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>{e(h1)}</h1><p class="muted">Headlines from the last 24 hours · updated {upd_txt} IST · refreshed every 3 hours</p></div>
<a class="btn ghost" href="{app('news')}">Get this feed daily</a></div>
{news_list(items)}
<p class="small muted">Headlines and links come from Google News; each story opens on the publisher's site.</p>
</section>
<section class="wrap seo-sec"><ul class="pill-links">{related}<li><a href="{href('current-affairs/')}">All current affairs</a></li><li><a href="{href('current-affairs/india/')}">India</a></li><li><a href="{href('current-affairs/world/')}">World</a></li></ul></section>"""
        out.append((path, page(title, desc, path, body, jsonld=[cr_ld], cities=cities_with_pages)))
        built.append((label, key, "city" if is_city else "state" if is_state else "topic" if label in TOPICS else "main", len(items)))

    # index
    path = "current-affairs/"
    def grp(kind):
        return "".join(f'<li><a href="{href("current-affairs/" + k + "/")}">{e(l)}</a><span>{n}</span></li>' for l, k, t, n in built if t == kind)
    india, _ = headlines("india", 10)
    world, _ = headlines("world", 6)
    cr, cr_ld = crumbs([("Home", ""), ("Current affairs", None)])
    body = f"""<section class="wrap">{cr}
<div class="page-head"><div><h1>Current affairs today</h1><p class="muted">{NOW.strftime('%d %B %Y')} · last 24 hours, refreshed every 3 hours</p></div>
<a class="btn ghost" href="{app('news')}">Subscribe in the app</a></div>
<div class="grid2 news-cols"><div><h2>India</h2>{news_list(india)}<a href="{href('current-affairs/india/')}">More India news</a></div>
<div><h2>World</h2>{news_list(world)}<a href="{href('current-affairs/world/')}">More world news</a></div></div></section>
<section class="wrap seo-sec"><h2>By state</h2><ul class="city-grid">{grp('state')}</ul>
<h2>By city</h2><ul class="city-grid">{grp('city')}</ul>
<h2>By topic</h2><ul class="city-grid">{grp('topic')}</ul></section>"""
    out.append((path, page(f"Current Affairs Today ({NOW.strftime('%d %b %Y')}) – India & City News | SeatSathi",
                           "Daily current affairs from the last 24 hours: India, world, your state and your city, plus economy, science, defence and exam news. Refreshed every 3 hours.",
                           path, body, jsonld=[cr_ld], cities=cities_with_pages)))
    return out


def build_privacy(cities_with_pages):
    path = "privacy/"
    cr, cr_ld = crumbs([("Home", ""), ("Privacy", None)])
    body = f"""<section class="wrap prose">{cr}
<h1>Privacy policy</h1>
<p class="muted">Last updated {NOW.strftime('%d %B %Y')}</p>
<h2>What we collect</h2>
<ul>
<li><strong>Students:</strong> name, email, mobile number, city and area, the exam you are preparing for (optional), your location if you choose to share it, your bookings and the payment references you enter.</li>
<li><strong>Library owners:</strong> name, email, mobile number, your library's public details (name, address, map pin, timings, fees, facilities, photos), your UPI ID and optional bank details shown to your members for payment, and your members' records that you add.</li>
<li><strong>Visits:</strong> one anonymous count per browser per day, to see how many people use the site.</li>
</ul>
<h2>How it is used</h2>
<p>To show libraries and free seats, hold and confirm bookings, remind members about fees, and produce reports for owners. Students' details are visible only to the library they book. We do not sell personal data or show ads.</p>
<h2>Google sign-in and Google Business Profile</h2>
<p>If you sign in with Google we receive your name, email and profile picture. If you are a library owner and choose <em>Import from Google</em>, you allow SeatSathi to <strong>read</strong> the Business Profiles your Google account manages. We read only the profile you pick — its name, address, phone, hours, description, photos, category, rating and map link — to fill in your library listing. We never change your Google profile, never post or reply on your behalf, and do not keep Google access tokens: access is used once in your browser and then discarded. SeatSathi's use of information received from Google APIs follows the <a href="https://developers.google.com/terms/api-services-user-data-policy" target="_blank" rel="noopener">Google API Services User Data Policy</a>, including the Limited Use requirements. You can remove the link any time from <em>Library settings → Unlink</em>, and revoke access at <a href="https://myaccount.google.com/permissions" target="_blank" rel="noopener">myaccount.google.com/permissions</a>.</p>
<h2>Where data is stored</h2>
<p>In Google Firebase (Cloud Firestore and Firebase Authentication). Public library pages are published on GitHub Pages.</p>
<h2>Payments</h2>
<p>Students pay library owners directly by UPI or bank transfer. SeatSathi never receives or holds the money and does not store card or UPI PINs.</p>
<h2>Your choices</h2>
<p>You can edit your profile at any time. To delete your account and data, email {f'<a href="mailto:{e(CONTACT)}">{e(CONTACT)}</a>' if CONTACT else 'the site administrator'} from the email you signed in with; we delete it within 30 days, except records a library owner must keep of payments they received.</p>
</section>"""
    return path, page("Privacy policy | SeatSathi", "How SeatSathi collects, uses and protects student and library owner data, including Google sign-in and Google Business Profile import.",
                      path, body, jsonld=[cr_ld], cities=cities_with_pages)


def build_home_static(cities_with_pages, city_counts, total_libs):
    """Static content placed inside the app's <main> for crawlers; the app replaces it on load."""
    grid = "".join(f'<li><a href="{href("libraries/" + slug(c) + "/")}">Library in {e(c)}</a><span>{city_counts.get(c) or ""}</span></li>'
                   for c in sorted(cities_with_pages, key=lambda c: (-city_counts.get(c, 0), POPULAR.index(c) if c in POPULAR else 99, c))[:24])
    return f"""<div class="seo-static">
<section class="hero wrap"><div class="hero-copy"><h1>Find a quiet seat to study, close to home.</h1>
<p class="lede">Browse self-study libraries near you, see which desks are free right now, pick your seat and pay the owner directly. No calls, no wasted trips.</p>
<div class="row"><a class="btn big" href="{href('library-near-me/')}">Find a library near me</a><a class="btn big ghost" href="{href('for-library-owners/')}">List your library</a></div></div></section>
<section class="wrap seo-sec"><h2>Study libraries by city</h2><ul class="city-grid">{grid}</ul></section>
</div>"""


# ───────────────────────── main ─────────────────────────
def write(path, content):
    p = SITE / path
    if path.endswith("/"):
        p = p / "index.html"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


def main():
    global SITE
    SITE = Path(sys.argv[1]).resolve()
    data_file = sys.argv[sys.argv.index("--data") + 1] if "--data" in sys.argv else None

    libs = None
    if data_file:
        d = json.loads(Path(data_file).read_text(encoding="utf-8"))
        libs = build_model(d["libraries"], d.get("seats", {}), d.get("reviews", []))
        print(f"sample data: {len(libs)} libraries")
    elif API_KEY and PROJECT:
        try:
            raw = load_live()
            libs = build_model(*raw)
            print(f"firestore: {len(libs)} active libraries")
        except Exception as ex:
            print(f"firestore unavailable ({ex}); trying previous build")
            prev = load_previous()
            if prev and isinstance(prev.get("libraries"), list):
                libs = prev["libraries"]
                print(f"reused previous data: {len(libs)} libraries")
    if libs is None:
        libs = []
        print("no library data; building pages without listings")

    # cities / areas
    by_city = {}
    for l in libs:
        by_city.setdefault(l["city"], []).append(l)
    cities_with_pages = sorted(set(CITIES) | set(by_city))
    city_counts = {c: len(v) for c, v in by_city.items()}
    for c, ls in by_city.items():
        if c not in CENTROIDS:
            pts = [(l["lat"], l["lng"]) for l in ls if l["lat"]]
            if pts:
                CENTROIDS[c] = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

    sitemap = []  # (path, priority, changefreq)
    area_paths = {}
    city_areas = {}
    for c in cities_with_pages:
        areas = {}
        for l in by_city.get(c, []):
            if l["area"]:
                areas.setdefault(l["area"], []).append(l)
        for hub in HUBS.get(c, []):
            areas.setdefault(norm_place(hub), [])
        lst = [{"name": a, "n": len(v), "libs": v, "path": f"libraries/{slug(c)}/{slug(a)}/"} for a, v in areas.items()]
        lst.sort(key=lambda a: (-a["n"], a["name"]))
        city_areas[c] = lst
        for a in lst:
            area_paths[(c, a["name"])] = a["path"]

    for c in cities_with_pages:
        shown_areas = [a for a in city_areas[c] if a["n"]] + [a for a in city_areas[c] if not a["n"]]
        path, html_ = build_city(c, by_city.get(c, []), libs, [a for a in shown_areas if a["n"]], cities_with_pages)
        write(path, html_)
        sitemap.append((path, "0.9" if by_city.get(c) else "0.6", "daily"))
        for a in city_areas[c]:
            path, html_, robots = build_area(c, a["name"], a["libs"], city_areas[c], cities_with_pages)
            write(path, html_)
            if robots.startswith("index"):
                sitemap.append((path, "0.8", "daily"))

    for l in libs:
        path, html_ = build_library(l, libs, cities_with_pages, area_paths)
        write(path, html_)
        sitemap.append((path, "0.8", "daily"))

    for builder, prio in [(lambda: build_near_me(libs, city_counts, cities_with_pages), "1.0"),
                          (lambda: build_libraries_index(city_counts, cities_with_pages), "0.9"),
                          (lambda: build_owners(cities_with_pages, len(libs)), "0.8"),
                          (lambda: build_privacy(cities_with_pages), "0.3")]:
        path, html_ = builder()
        write(path, html_)
        sitemap.append((path, prio, "daily" if prio != "0.8" else "weekly"))

    for path, html_ in build_news(cities_with_pages):
        write(path, html_)
        sitemap.append((path, "0.7", "hourly"))

    # 404
    nf_body = f"""<section class="wrap empty-page"><h1>Page not found</h1>
<p>This page doesn't exist or the library is no longer listed.</p>
<ul class="pill-links"><li><a href="{href('library-near-me/')}">Find a library near me</a></li><li><a href="{href('libraries/')}">Libraries by city</a></li><li><a href="{BASE}">Home</a></li></ul></section>"""
    write("404.html", page("Page not found | SeatSathi", "This page could not be found.", "404.html", nf_body, robots="noindex,follow", cities=cities_with_pages))

    # Home page: SEO head + static content inside <main> (replaced by the app on load)
    idx = SITE / "index.html"
    if idx.exists():
        h = idx.read_text(encoding="utf-8")
        home_title = "SeatSathi – Find & Book a Self-Study Library Seat Near You"
        home_desc = ("Find self-study libraries and reading rooms near you. Compare monthly fees, AC, 24×7 timings "
                     "and free seats, and book your desk online.")
        site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": "SeatSathi", "url": SITE_URL + "/",
                   "description": home_desc, "inLanguage": "en-IN"}
        org_ld = {"@context": "https://schema.org", "@type": "Organization", "name": "SeatSathi", "url": SITE_URL + "/", "logo": SITE_URL + "/icon.svg"}
        h = re.sub(r"<title>.*?</title>\s*<meta name=\"description\"[^>]*>", seo_head(home_title, home_desc, "", jsonld=[site_ld, org_ld]) +
                   (f'\n  <meta name="google-site-verification" content="{e(GSV)}">' if GSV else ""), h, count=1, flags=re.S)
        h = re.sub(r'<main id="main" tabindex="-1">.*?</main>',
                   f'<main id="main" tabindex="-1">{build_home_static(cities_with_pages, city_counts, len(libs))}</main>', h, count=1, flags=re.S)
        h = re.sub(r'<footer class="site-foot">.*?</footer>', site_footer(cities_with_pages), h, count=1, flags=re.S)
        idx.write_text(h, encoding="utf-8")
        sitemap.insert(0, ("", "1.0", "daily"))

    # data for the near-me page, share links and fallback
    (SITE / "seo").mkdir(exist_ok=True)
    pub = [{k: l[k] for k in ("id", "name", "city", "area", "address", "lat", "lng", "hours", "facilities", "totalSeats", "taken", "free",
                              "minPrice", "maxPrice", "open24", "ac", "girls", "rating", "ratingCount", "path", "plans", "phone", "about", "reviews", "photos", "gbp")} for l in libs]
    (SITE / "seo" / "data.json").write_text(json.dumps({"updated": NOW.isoformat(), "base": BASE, "libraries": pub,
                                                         "cities": {c: list(CENTROIDS.get(c, (None, None))) for c in cities_with_pages}},
                                                        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # sitemap + robots
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p, prio, freq in sitemap:
        sm.append(f"<url><loc>{e(url(p))}</loc><lastmod>{TODAY}</lastmod><changefreq>{freq}</changefreq><priority>{prio}</priority></url>")
    sm.append("</urlset>")
    (SITE / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    print(f"built {len(sitemap)} indexable pages; {sum(1 for c in cities_with_pages for a in city_areas[c] if not a['n'])} hub pages held back (noindex) until a library is listed")


if __name__ == "__main__":
    main()

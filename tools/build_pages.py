#!/usr/bin/env python3
"""
BNG Foods – builds Google-friendly pages from your product data.

What it makes (only for products that are LIVE: Show on Website = Yes and a price):
  products/                      all products, grouped by category
  products/<category>/           one page per category
  products/<product>/            one page per product (name, Hindi name, pack sizes, prices, bulk info)
  bulk-spices/                   bulk / wholesale supply page
  sitemap.xml, robots.txt        so Google finds every page

Where the data comes from (same as the website):
  1. Your published Google Sheet (links in store.json -> shop.sheetProductsCsv / sheetSettingsCsv)
  2. store.json, if the sheet can't be reached

Run:  python tools/build_pages.py
GitHub runs it automatically every 6 hours (.github/workflows/build-pages.yml), so you never need to.
Only Python's standard library is used.
"""
import csv, hashlib, html, io, json, os, re, sys, urllib.request, urllib.parse
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tools", ".generated.json")
TODAY = date.today().isoformat()
e = lambda s: html.escape(str(s or ""), quote=True)

# ---------------------------------------------------------------- data
SHEET_ERR = re.compile(r"^#(ERROR!|NAME\?|VALUE!|REF!|N/A|DIV/0!|NUM!|NULL!)", re.I)

def read_csv_text(text):
    rows = [[("" if SHEET_ERR.match(c.strip()) else c) for c in r] for r in csv.reader(io.StringIO(text))]
    return [r for r in rows if any(c.strip() for c in r)]

def fetch(url):
    sep = "&" if "?" in url else "?"
    with urllib.request.urlopen(url + sep + "t=build", timeout=20) as r:
        return r.read().decode("utf-8")

def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(t or "").lower())).strip()

def slug(t):
    s = re.sub(r"[^a-z0-9]+", "-", norm(t)).strip("-")
    return s or "item"

def yes(v):
    return str(v or "").strip().lower() in ("y", "yes", "true", "1", "haan", "हाँ", "हां")

def img_path(v):
    v = str(v or "").strip()
    if not v: return ""
    return v if re.match(r"^(https?:|data:|/|images/|videos/)", v, re.I) else "images/" + v

def head_index(head, *names):
    h = [norm(x) for x in head]
    for n in names:
        for i, x in enumerate(h):
            if x.startswith(n): return i
    return -1

def grams(label):
    m = re.match(r"^([\d.]+)\s*(kg|g)", norm(label).replace(" ", "") or "")
    if not m:
        m = re.match(r"^([\d.]+)\s*(kg|g)\b", str(label).strip().lower())
    return float(m.group(1)) * (1000 if m.group(2) == "kg" else 1) if m else None

def products_from_sheet(rows):
    head, body = rows[0], rows[1:]
    I = {k: head_index(head, *n) for k, n in {
        "cat": ["category"], "name": ["product"], "hindi": ["hindi"], "desc": ["description"], "size": ["pack"],
        "price": ["price"], "img": ["image"], "photo": ["full photo"], "special": ["special"], "kw": ["search"], "show": ["show"]}.items()}
    out = {}
    for r in body:
        g = lambda k: str(r[I[k]]).strip() if 0 <= I[k] < len(r) else ""
        name, size = g("name"), g("size")
        try: price = float(re.sub(r"[^\d.]", "", g("price")) or 0)
        except ValueError: price = 0
        if not name or not size or price <= 0: continue
        if I["show"] >= 0 and g("show") and not yes(g("show")): continue
        p = out.get(name)
        if not p:
            p = out[name] = {"id": slug(name), "cat": g("cat") or "Products", "name": name, "hindi": g("hindi"), "desc": g("desc"),
                             "keywords": [x.strip() for x in re.split(r"[,;]", g("kw")) if x.strip()], "featured": yes(g("special")), "packs": []}
        p["packs"].append([size, price, img_path(g("img"))])
    return list(out.values())

def settings_from_sheet(rows, shop):
    for r in rows:
        k, v = norm(r[0] if r else ""), (r[1].strip() if len(r) > 1 else "")
        if not k or k.startswith("setting") or not v: continue
        if k.startswith("whatsapp api"): continue
        if k.startswith("whatsapp"):
            d = re.sub(r"\D", "", v)
            if len(d) >= 10: shop["whatsapp"] = "91" + d if len(d) == 10 else d
        elif k.startswith("phone"): shop["phoneDisplay"] = v
        elif k.startswith("email"): shop["email"] = v
        elif k.startswith("brand") or k.startswith("business name"): shop["name"] = v
        elif k.startswith("tagline"): shop["tagline"] = v
        elif k.startswith("hindi"): shop["taglineHindi"] = v
        elif k.startswith("instagram") or k.startswith("youtube") or k.startswith("facebook"): shop[k.split()[0]] = v

def load():
    store = json.load(open(os.path.join(ROOT, "store.json"), encoding="utf-8"))
    shop = store["shop"]; products = store.get("products", []); source = "store.json"
    local = os.environ.get("SHEET_CSV_FILE")          # for testing: a downloaded Products CSV
    try:
        text = open(local, encoding="utf-8").read() if local else (fetch(shop["sheetProductsCsv"]) if shop.get("sheetProductsCsv") else "")
        rows = read_csv_text(text) if text else []
        sheet_products = products_from_sheet(rows) if len(rows) > 1 else []
        if sheet_products: products, source = sheet_products, "Google Sheet"
    except Exception as ex:
        print("Google Sheet not reachable, using store.json:", ex)
    try:
        if shop.get("sheetSettingsCsv") and not local: settings_from_sheet(read_csv_text(fetch(shop["sheetSettingsCsv"])), shop)
    except Exception as ex:
        print("Settings tab not reachable, using store.json:", ex)
    # normalise store.json products to [size, price, image]
    for p in products:
        p["packs"] = [[pk[0], float(pk[1]), img_path(pk[2] if len(pk) > 2 else p.get("image", ""))] for pk in p["packs"] if float(pk[1]) > 0]
        p["slug"] = slug(p["name"])
    products = [p for p in products if p["packs"]]
    return store, shop, products, source

def img_size(rel):
    """Width and height of a local JPEG / PNG / WebP image (no extra libraries). None if unknown."""
    import struct
    try:
        with open(os.path.join(ROOT, rel), "rb") as fh: d = fh.read(65536)
    except OSError: return None
    try:
        if d[:8] == b"\x89PNG\r\n\x1a\n": return struct.unpack(">II", d[16:24])
        if d[:4] == b"RIFF" and d[8:12] == b"WEBP":
            c = d[12:16]
            if c == b"VP8 ": w, hh = struct.unpack("<HH", d[26:30]); return (w & 0x3FFF, hh & 0x3FFF)
            if c == b"VP8L": b = int.from_bytes(d[21:25], "little"); return ((b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1)
            if c == b"VP8X": return (int.from_bytes(d[24:27], "little") + 1, int.from_bytes(d[27:30], "little") + 1)
        if d[:2] == b"\xff\xd8":
            i = 2
            while i < len(d) - 9:
                if d[i] != 0xFF: i += 1; continue
                m = d[i + 1]
                if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    hh, w = struct.unpack(">HH", d[i + 5:i + 9]); return (w, hh)
                i += 2 + struct.unpack(">H", d[i + 2:i + 4])[0]
    except Exception: pass
    return None

def wh(rel):
    s = img_size(rel) if rel and not rel.startswith("http") else None
    return f' width="{s[0]}" height="{s[1]}"' if s else ""

def og_for(slug_, site):
    """Wide 1200x630 preview picture for WhatsApp / Facebook / X: images/og/<page>.jpg if it exists, else the main banner."""
    rel = f"images/og/{slug_}.jpg"
    return (site + "/" + rel) if os.path.exists(os.path.join(ROOT, rel)) else (site + "/images/og-image.jpg")

def social(shop):
    return [(k, l, shop[k]) for k, l in (("instagram", "Instagram"), ("facebook", "Facebook"), ("youtube", "YouTube")) if shop.get(k)]

# ---------------------------------------------------------------- page parts
def inr(n): return "₹" + f"{int(n):,}" if float(n).is_integer() else "₹" + f"{n:,.2f}"

CSS = """
:root{--bg:#FBF4EA;--ink:#3A1C0F;--muted:#6E4A34;--line:#E2CDB0;--maroon:#5A2E1A;--maroon-d:#4A2414;--gold:#F2B33D;--gold-l:#ffd45c}
*{box-sizing:border-box}body{margin:0;font-family:Mukta,system-ui,sans-serif;background:var(--bg);color:var(--ink);line-height:1.55}
:lang(hi),[lang=hi]{font-family:Mukta,system-ui,sans-serif}a{color:var(--maroon)}
.wrap{max-width:1080px;margin:0 auto;padding:0 16px}
header{background:var(--maroon-d);color:#fff;border-bottom:2px solid var(--gold)}
header .wrap{display:flex;align-items:center;gap:12px;min-height:60px}
.brand{display:flex;align-items:center;gap:10px;text-decoration:none;color:#fff;flex:1;min-width:0}
.brand img{height:44px}.brand b{font-family:Lora,Georgia,serif;font-size:18px;display:block}
.brand span{font-size:12.5px;color:var(--gold);display:block;line-height:1.55}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;border-radius:999px;padding:11px 18px;font-weight:700;text-decoration:none;border:0;cursor:pointer;font-size:15px}
.btn-gold{background:#F2B33D;color:#2A1A08}.btn-wa{background:#2E7D32;color:#fff}
.btn-red{background:#5A2E1A;color:#fff}.btn-line{border:1.5px solid var(--maroon);color:var(--maroon);background:#fff}
header .btn{padding:8px 14px;font-size:13.5px}
.crumbs{font-size:13px;color:var(--muted);margin:14px 0 4px}.crumbs a{color:var(--muted)}
h1{font-family:Lora,Georgia,serif;color:var(--maroon);font-size:clamp(26px,5vw,38px);line-height:1.15;margin:6px 0 4px}
h1 small{display:block;font-family:Mukta,system-ui,sans-serif;font-size:.6em;color:var(--ink);font-weight:600;line-height:1.5;margin-top:4px}
h2{font-family:Lora,Georgia,serif;color:var(--maroon);font-size:clamp(20px,3.6vw,26px);margin:26px 0 10px}
.lead{font-size:16.5px;color:#4a3a2c;max-width:70ch}
.prod{display:grid;gap:20px;align-items:start;margin-top:10px}
@media(min-width:760px){.prod{grid-template-columns:340px 1fr}}
.pic{background:#fff;border:1px solid var(--line);border-radius:18px;padding:14px;text-align:center}
.pic img{max-width:100%;height:auto;max-height:340px;object-fit:contain}
.pic.ph{display:grid;place-items:center;min-height:240px;font-family:Mukta,system-ui,sans-serif;font-size:30px;color:var(--maroon)}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;font-size:15px}
th,td{text-align:left;padding:10px 14px;border-bottom:1px solid var(--line)}th{background:#f6ecdc;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:#6b4a2b}
td.p{font-weight:800}
.acts{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}
.box{background:#fff;border:1px solid var(--line);border-radius:16px;padding:16px 18px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}@media(min-width:700px){.grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
.card{display:block;background:#fff;border:1px solid var(--line);border-radius:14px;padding:10px;text-decoration:none;color:var(--ink)}
.card img{width:100%;height:130px;object-fit:contain}.card .ph{height:130px;display:grid;place-items:center;font-family:Mukta,system-ui,sans-serif;font-size:20px;color:var(--maroon);background:#faf3e6;border-radius:10px}
.card b{display:block;font-size:14px;margin-top:6px}.card span{font-size:12.5px;color:var(--muted)}
ul.ticks{padding-left:20px}ul.ticks li{margin:4px 0}
details{background:#fff;border:1px solid var(--line);border-radius:12px;padding:10px 14px;margin:8px 0}summary{font-weight:700;cursor:pointer}
footer{background:#4A2414;color:#e6cdb0;font-size:13.5px;padding:20px 0 26px;margin-top:36px}
footer a{color:#fff}footer p{margin:6px 0}footer .links a{margin-right:14px;display:inline-block;padding:3px 0}
"""

def page(depth, title, desc, canonical, body, ld, shop, og_image=None, og_alt=None, lang="en", alternates=None):
    desc = clip(desc)
    up = "../" * depth
    site = shop.get("siteUrl", "").rstrip("/")
    ogi = og_image or (site + "/images/og-image.jpg")
    lds = "\n".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in ld)
    wa = f"https://wa.me/{shop['whatsapp']}?text=" + urllib.parse.quote("नमस्ते BNG Foods 🙏 आपके शुद्ध मसालों के बारे में जानना है, कृपया जानकारी भेजिए।")
    return f"""<!DOCTYPE html>
<html lang="{lang}"><head>
{GA_HEAD}<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canonical)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{e(shop['name'])}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(canonical)}"><meta property="og:locale" content="{"hi_IN" if lang == "hi" else "en_IN"}">
{''.join(f'<link rel="alternate" hreflang="{hl}" href="{e(hu)}">' for hl, hu in (alternates or []))}
<meta property="og:image" content="{e(ogi)}"><meta property="og:image:type" content="image/jpeg"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(og_alt or (shop['name'] + ' spice powders and whole spices'))}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(desc)}">
<meta name="twitter:image" content="{e(ogi)}"><meta name="twitter:image:alt" content="{e(og_alt or (shop['name'] + ' spice powders and whole spices'))}">
<meta name="theme-color" content="#4A2414">
<link rel="icon" type="image/png" sizes="48x48" href="{up}images/favicon-48.png"><link rel="apple-touch-icon" href="{up}images/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Lora:wght@600;700&family=Mukta:wght@400;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style>
{lds}
</head><body>
<header><div class="wrap">
  <a class="brand" href="{up}"><img src="{up}{e(shop.get('logo','images/logo.png'))}" alt="{e(shop['name'])} logo" width="41" height="44"><span><b>{e(shop['name'])}</b><span lang="hi">{e(shop.get('taglineHindi',''))}</span></span></a>
  <a class="btn btn-gold" href="{up}">Shop online</a>
</div></header>
<main class="wrap">
{body}
</main>
{footer(depth, shop)}
{GA_CLICKS}</body></html>
"""

def address_line(shop):
    a = shop.get("address") or {}
    return ", ".join(x for x in [a.get("street"), a.get("town"), (a.get("district") or "") + (" District" if a.get("district") else ""), a.get("state"), a.get("pincode")] if x)

def footer(depth, shop):
    up = "../" * depth
    tel = re.sub(r"\D", "", shop.get("phoneDisplay", "")) or shop["whatsapp"]
    tel = ("91" + tel) if len(tel) == 10 else tel
    cats = shop["_cats"]
    links = "".join(f'<a href="{up}products/{slug(c)}/">{e(c)}</a>' for c in cats)
    return f"""<footer><div class="wrap">
  <p><b style="color:#fff">{e(shop['name'])}</b> · <span lang="hi">{e(shop.get('taglineHindi',''))}</span> · {e(shop.get('tagline',''))}</p>
  <p>{e(address_line(shop))}{(' · <a href="' + e((shop.get('address') or {}).get('mapsUrl')) + '">Get directions</a>') if (shop.get('address') or {}).get('mapsUrl') else ''}</p>
  {'<p>' + ' · '.join(x for x in ['Open 24 hours, all 7 days' if shop.get('open247') else '', 'Delivery all over India' if shop.get('deliversAllIndia') else ''] if x) + '</p>' if shop.get('open247') or shop.get('deliversAllIndia') else ''}
  <p><a href="tel:+{e(tel)}">{e(shop.get('phoneDisplay',''))}</a> · <a href="mailto:{e(shop.get('email',''))}">{e(shop.get('email',''))}</a> · <a href="https://wa.me/{e(shop['whatsapp'])}?text=%E0%A4%A8%E0%A4%AE%E0%A4%B8%E0%A5%8D%E0%A4%A4%E0%A5%87%20BNG%20Foods%20%F0%9F%99%8F%20%E0%A4%86%E0%A4%AA%E0%A4%95%E0%A5%87%20%E0%A4%B6%E0%A5%81%E0%A4%A6%E0%A5%8D%E0%A4%A7%20%E0%A4%AE%E0%A4%B8%E0%A4%BE%E0%A4%B2%E0%A5%8B%E0%A4%82%20%E0%A4%95%E0%A5%87%20%E0%A4%AC%E0%A4%BE%E0%A4%B0%E0%A5%87%20%E0%A4%AE%E0%A5%87%E0%A4%82%20%E0%A4%9C%E0%A4%BE%E0%A4%A8%E0%A4%A8%E0%A4%BE%20%E0%A4%B9%E0%A5%88%2C%20%E0%A4%95%E0%A5%83%E0%A4%AA%E0%A4%AF%E0%A4%BE%20%E0%A4%9C%E0%A4%BE%E0%A4%A8%E0%A4%95%E0%A4%BE%E0%A4%B0%E0%A5%80%20%E0%A4%AD%E0%A5%87%E0%A4%9C%E0%A4%BF%E0%A4%8F%E0%A5%A4">WhatsApp</a></p>
  <p class="links"><a href="{up}">Shop online</a><a href="{up}products/">All products</a>{links}<a href="{up}bulk-spices/">Bulk spices</a><a href="{up}blog/">Blog &amp; Guides</a><a href="{up}hi/blog/" lang="hi">हिंदी ब्लॉग</a><a href="{up}#certificates">Licences</a></p>
  {('<p class="links">Follow us: ' + ''.join(f'<a href="{e(u)}" target="_blank" rel="me noopener">{l}</a>' for _, l, u in social(shop)) + '</p>') if social(shop) else ''}
  <p style="font-size:12px;color:#b99b7a">{shop['_lic']}</p>
</div></footer>"""

def org_ld(shop):
    a = shop.get("address") or {}
    site = shop.get("siteUrl", "").rstrip("/")
    tel = re.sub(r"\D", "", shop.get("phoneDisplay", "")) or shop["whatsapp"]
    tel = ("91" + tel) if len(tel) == 10 else tel
    d = {"@context": "https://schema.org", "@type": "LocalBusiness", "@id": site + "/#business", "name": shop["name"],
         "description": shop.get("intro", ""), "url": site + "/", "logo": site + "/" + shop.get("logo", "images/logo.png"),
         "image": site + "/images/og-image.jpg", "telephone": "+" + tel, "email": shop.get("email", ""),
         "address": {"@type": "PostalAddress", "streetAddress": a.get("street", ""), "addressLocality": a.get("town", ""),
                     "addressRegion": a.get("state", ""), "postalCode": a.get("pincode", ""), "addressCountry": "IN"},
         "areaServed": shop.get("servesAreas") or "IN", "slogan": shop.get("tagline", "")}
    same = [shop[k] for k in ("instagram", "youtube", "facebook") if shop.get(k)]
    if same: d["sameAs"] = [shop[k] for k in ("instagram", "facebook", "youtube") if shop.get(k)]
    if shop.get("googleBusinessProfile"): d.setdefault("sameAs", []).append(shop["googleBusinessProfile"])
    if a.get("mapsUrl"): d["hasMap"] = a["mapsUrl"]
    if a.get("lat") and a.get("lng"): d["geo"] = {"@type": "GeoCoordinates", "latitude": a["lat"], "longitude": a["lng"]}
    if shop.get("open247"):
        d["openingHoursSpecification"] = [{"@type": "OpeningHoursSpecification", "opens": "00:00", "closes": "23:59",
            "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}]
    if shop.get("deliversAllIndia") and not shop.get("servesAreas"): d["areaServed"] = {"@type": "Country", "name": "India"}
    return d

def crumbs_ld(items, site):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": site + u} for i, (n, u) in enumerate(items)]}

def wa_link(shop, text): return f"https://wa.me/{shop['whatsapp']}?text=" + urllib.parse.quote(text)

def first_img(p):
    for pk in p["packs"]:
        if pk[2]: return pk[2]
    return ""

def card(p, up):
    im = first_img(p)
    pic = f'<img src="{up}{e(im)}" alt="{e(p["name"])}"{wh(im)} loading="lazy" decoding="async">' if im and not im.startswith("http") else (f'<img src="{e(im)}" alt="{e(p["name"])}" loading="lazy">' if im else f'<div class="ph" lang="hi">{e(p.get("hindi") or p["name"])}</div>')
    lo = min(pk[1] for pk in p["packs"])
    return f'<a class="card" href="{up}products/{p["slug"]}/">{pic}<b>{e(p["name"])}</b><span lang="hi">{e(p.get("hindi",""))}</span><br><span>From {inr(lo)}</span></a>'


GA_ID = "G-ES2YNW5KF4"   # Google Analytics 4 – change here if the property changes
GA_HEAD = '<!-- Google Analytics 4 -->\n<script async src="https://www.googletagmanager.com/gtag/js?id={GA}"></script>\n<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag("js",new Date());gtag("config","{GA}");</script>\n'.replace("{GA}", GA_ID)
GA_CLICKS = '<script>/* Counts calls, WhatsApp chats, emails and catalogue opens in Google Analytics */\ndocument.addEventListener("click",function(e){var a=e.target.closest&&e.target.closest("a[href]");if(!a||!window.gtag)return;var h=a.getAttribute("href")||"",n=null,p={link_url:h.slice(0,100),link_text:(a.textContent||"").trim().slice(0,60)};\nif(a.id==="sendWa")n="order_whatsapp_send";else if(a.id==="bulkSend")n="bulk_enquiry_whatsapp";else if(/^tel:/.test(h))n="call_click";else if(/wa\\.me|whatsapp\\.com/.test(h))n="whatsapp_click";else if(/^mailto:/.test(h))n="email_click";else if(/brochure|catalog/i.test(h)||a.hasAttribute("download"))n="catalogue_open";\nif(n)gtag("event",n,p);},true);</script>\n'

TITLE_MAX, DESC_MAX = 60, 155

def fit_title(*options):
    """First option that fits search engines' title limit (Bing/Google ~60 chars)."""
    for t in options:
        if len(t) <= TITLE_MAX: return t
    return options[-1][:TITLE_MAX].rstrip(" -–|,")

def clip(text, n=DESC_MAX):
    """Shorten a meta description at a word boundary."""
    text = " ".join(text.split())
    if len(text) <= n: return text
    head = text[:n]
    end = head.rfind(". ")
    if end >= 90: return head[:end + 1]          # stop at the last full sentence
    cut = text[:n - 1].rsplit(" ", 1)[0].rstrip(" ,;:–-")
    return cut + "…"

# ---------------------------------------------------------------- product detail content (SEO/AEO)
PRODUCT_EXTRA = {
 "turmeric-powder": {
  "about": "BNG Foods Turmeric Powder (haldi powder) is pure turmeric, finely ground in our own unit at Badnagar, Ujjain district, Madhya Pradesh. It gives curries, dal, sabzi and rice their natural golden colour and earthy flavour, with no added colour and no preservatives.",
  "uses": ["Daily cooking: dal, sabzi, curry, khichdi and rice", "Haldi doodh (turmeric milk) and home remedies", "Pickles, snacks and namkeen manufacturing", "Hotels, caterers and food businesses buying in bulk"],
  "storage": "Store in a cool, dry place away from direct sunlight. Keep the pack sealed or transfer to an airtight container to protect colour and aroma from moisture."},
 "red-chilli-powder": {
  "about": "BNG Foods Red Chilli Powder (lal mirchi powder) is ground from selected dried red chillies for bright natural colour with hot, full heat. It is cleaned, ground and packed in our own unit at Badnagar, Madhya Pradesh, with no added colour.",
  "uses": ["Curries, sabzi, dal and gravies for colour and heat", "Chaat, snacks, namkeen and street-food preparations", "Pickles and marinades", "Hotels, caterers and bulk food manufacturing"],
  "storage": "Store in a cool, dry place away from direct sunlight and moisture. Keep sealed in an airtight container to retain colour and pungency."},
 "maharaj-ji-special-red-chilli-powder": {
  "about": "Maharaj Ji Special Red Chilli Powder is our special-grade lal mirchi powder, Patna quality, made for buyers who want richer colour, hot heat and a fuller chilli flavour. It is ground and packed in our own unit at Badnagar, Madhya Pradesh, with no added colour.",
  "uses": ["Premium curries and gravies where colour matters", "Hotels, dhabas and caterers", "Namkeen, snacks and pickle manufacturing", "Bulk buyers who need a special-grade chilli powder"],
  "storage": "Store in a cool, dry place away from direct sunlight and moisture. Keep sealed in an airtight container to retain colour and pungency."},
 "coriander-powder": {
  "about": "BNG Foods Coriander Powder (dhaniya powder) is aromatic coriander seed, finely ground in our own unit at Badnagar, Madhya Pradesh. It adds a fresh, citrusy base flavour to Indian cooking, with no preservatives.",
  "uses": ["Curries, sabzi, dal and gravy base", "Chaat masala and blended spice mixes", "Snacks, namkeen and pickle manufacturing", "Hotels, caterers and bulk food businesses"],
  "storage": "Store in a cool, dry place away from direct sunlight. Keep sealed in an airtight container, as coriander aroma fades faster when exposed to air and moisture."},
 "whole-red-chilli": {
  "about": "BNG Foods Whole Red Chilli (sabut lal mirch) is sun-dried whole red chillies, cleaned and sorted before packing at Badnagar, Madhya Pradesh. Whole chillies let you control heat and colour in tadka, grinding and bulk processing.",
  "uses": ["Tadka for dal, sabzi and curries", "Grinding fresh chilli powder and flakes", "Pickles, chutneys and marinades", "Bulk supply for hotels, caterers and spice processors"],
  "storage": "Store in a cool, dry, well-ventilated place away from moisture and direct sunlight. Keep the bag sealed to protect colour and heat."},
 "coriander-seeds": {
  "about": "BNG Foods Coriander Seeds (sabut dhaniya) are whole coriander seeds, machine-cleaned and packed at Badnagar, Madhya Pradesh. Whole seeds keep their aroma longer and can be roasted and ground fresh as needed.",
  "uses": ["Roasting and grinding fresh dhaniya powder", "Tadka, pickles and spice blends", "Namkeen and snack manufacturing", "Bulk supply for hotels, caterers and spice processors"],
  "storage": "Store in a cool, dry place away from moisture and direct sunlight. Keep sealed; whole seeds retain aroma longer than powder when stored airtight."},
 "whole-turmeric": {
  "about": "BNG Foods Whole Turmeric (sabut haldi / haldi gaanth) is dried turmeric fingers, cleaned and sorted before packing at Badnagar, Madhya Pradesh. Whole turmeric is used for grinding, pickling and traditional preparations where purity matters.",
  "uses": ["Grinding fresh haldi powder", "Pickles and traditional preparations", "Ayurvedic and home-remedy use", "Bulk supply for spice processors and food businesses"],
  "storage": "Store in a cool, dry place away from moisture and direct sunlight. Keep the bag sealed to prevent moisture absorption."},
}

def product_detail(p, shop):
    """Specs, uses, storage and buyer FAQs for a product page. Returns (html, faqs)."""
    n, hi = p["name"], p.get("hindi", "")
    ex = PRODUCT_EXTRA.get(p["slug"], {})
    addr = shop.get("address") or {}
    town = addr.get("town", "Badnagar"); district = addr.get("district", "Ujjain")
    sizes = [pk[0] for pk in p["packs"]]
    prices = [pk[1] for pk in p["packs"]]
    biggest = max(p["packs"], key=lambda pk: grams(pk[0]) or 0)
    per_kg = ""
    if grams(biggest[0]):
        per_kg = inr(round(biggest[1] / grams(biggest[0]) * 1000)) + " per kg in the " + biggest[0] + " pack"
    form = "Whole spice" if "whole" in p["cat"].lower() else "Ground spice powder"
    specs = [("Product", n + (f" ({hi})" if hi else "")), ("Category", p["cat"]), ("Form", form),
             ("Pack sizes", ", ".join(sizes)),
             ("Price", (inr(min(prices)) + " – " + inr(max(prices))) if min(prices) != max(prices) else inr(min(prices))),
             ("Best value", per_kg),
             ("Manufacturer", f"{shop['name']}, {town}, {district} district, Madhya Pradesh"),
             ("Quality", "No added colour, no preservatives, 100% vegetarian"),
             ("Heat level", "Hot" if "chilli" in p["slug"] or "mirch" in (p.get("hindi") or "") else ""),
             ("Shelf life", "12 months"),
             ("Licence", shop.get("_lic_short", "")),
             ("Bulk supply", "5 kg, 10 kg, 30 kg and 50 kg packing for shops, wholesalers, hotels and caterers"),
             ("Delivery", "All over India; order on the website, WhatsApp or phone")]
    spec_rows = "".join(f"<tr><td><b>{e(k)}</b></td><td>{e(v)}</td></tr>" for k, v in specs if v)
    about = ex.get("about") or p.get("desc", "")
    uses = "".join(f"<li>{e(u)}</li>" for u in ex.get("uses", []))
    storage = ex.get("storage", "Store in a cool, dry place away from direct sunlight and moisture. Keep sealed in an airtight container.")
    phone = shop.get("phoneDisplay", "")
    faqs = [
      (f"What is the price of {n}?", f"{n} is available in {', '.join(sizes)} packs, priced from {inr(min(prices))} to {inr(max(prices))}" + (f" ({per_kg})" if per_kg else "") + f". Prices are factory-direct from {shop['name']}, {town}."),
      (f"Is {n} available in bulk?", f"Yes. {shop['name']} supplies {n} in bulk packing of 5 kg, 10 kg, 30 kg and 50 kg for shops, wholesalers, hotels, caterers and food businesses, with a proper GST invoice. Free samples are available on request — send your requirement on WhatsApp or call {phone}."),
      (f"Does {n} have added colour or preservatives?", f"No. {shop['name']} {n} has no added colour and no preservatives, and it is 100% vegetarian. It is cleaned, ground and packed in our own unit."),
      (f"Where is {n} manufactured?", f"{n} is manufactured and packed by {shop['name']} at {town}, {district} district, Madhya Pradesh, India. {shop.get('_lic_short','')}"),
      (f"How should I store {n}?", storage + f" Shelf life is 12 months from packing when stored as directed."),
      (f"How can I order {n}?", f"Add packs to the cart on bngfoods.in and place the order — it is sent to {shop['name']} on WhatsApp and the team calls to confirm delivery and payment. You can also order directly on WhatsApp or by calling {phone}. Payment by UPI, cash on delivery or IMPS/RTGS. Delivery is available all over India."),
      (f"Do you offer private label packing for {n}?", f"Yes. {shop['name']} can pack {n} in your brand and pack size. Contact us on WhatsApp or call {phone} with your requirement."),
    ]
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in faqs)
    html_out = f"""
<div class="box">
  <h2 style="margin-top:4px">About {e(n)}</h2>
  <p>{e(about)}</p>
  {f'<h3>Uses</h3><ul class="ticks">{uses}</ul>' if uses else ''}
  <h3>Storage</h3><p>{e(storage)}</p>
</div>
<h2>{e(n)} specifications</h2>
<table><tbody>{spec_rows}</tbody></table>
<h2>Frequently asked questions</h2>
{faq_html}
"""
    return html_out, faqs

# ---------------------------------------------------------------- pages
def product_page(p, shop, by_cat):
    site = shop["siteUrl"].rstrip("/"); up = "../../"
    url = f"{site}/products/{p['slug']}/"
    sizes = [pk[0] for pk in p["packs"]]
    bulk = [pk for pk in p["packs"] if (grams(pk[0]) or 0) >= 5000]
    hi = f" ({p['hindi']})" if p.get("hindi") else ""
    area = (shop.get("address") or {}).get("district", "")
    n, b = p['name'], shop['name']
    title = fit_title(f"{n} Manufacturer and Bulk Supplier | {b}", f"{n} – Bulk Supplier | {b}", f"{n} | {b}")
    desc = f"{p.get('desc','').rstrip('.')}. Packs: {', '.join(sizes)}" + (" (bulk bags)" if bulk else "") + \
           f". Factory-direct from {shop['name']}. Order online or on WhatsApp."
    im = first_img(p)
    pic = f'<div class="pic"><img src="{up}{e(im)}" alt="{e(p["name"])} – {e(shop["name"])}"{wh(im) or ' width="340" height="340"'}></div>' if im else f'<div class="pic ph" lang="hi">{e(p.get("hindi") or p["name"])}</div>'
    rows = "".join(f"<tr><td>{e(pk[0])}</td><td class='p'>{inr(pk[1])}</td></tr>" for pk in p["packs"])
    order_text = f"Namaste {shop['name']}, I want to order {p['name']}."
    bulk_text = f"Namaste {shop['name']}, I want bulk price for {p['name']}."
    related = [q for q in by_cat[p["cat"]] if q is not p][:8]
    detail_html, detail_faqs = product_detail(p, shop)
    body = f"""
<nav class="crumbs"><a href="{up}">Home</a> › <a href="{up}products/">Products</a> › <a href="{up}products/{slug(p['cat'])}/">{e(p['cat'])}</a> › {e(p['name'])}</nav>
<div class="prod">
  {pic}
  <div>
    <h1>{e(p['name'])}{f'<small lang="hi">{e(p["hindi"])}</small>' if p.get('hindi') else ''}</h1>
    <p class="lead">{e(p.get('desc',''))}</p>
    <table><thead><tr><th>Pack size</th><th>Price</th></tr></thead><tbody>{rows}</tbody></table>
    <div class="acts">
      <a class="btn btn-red" href="{up}#p-{p['slug']}">Order online</a>
      <a class="btn btn-wa" href="{e(wa_link(shop, order_text))}">Order on WhatsApp</a>
      {f'<a class="btn btn-line" href="{e(wa_link(shop, bulk_text))}">Get bulk price</a>' if bulk else ''}
    </div>
  </div>
</div>
<div class="box">
  <h2 style="margin-top:4px">Why buy from {e(shop['name'])}</h2>
  <ul class="ticks">
    <li>Cleaned, ground and packed in our own unit.</li>
    {''.join(f'<li>{e(b)}</li>' for b in shop.get('badges', []))}
    {'<li>Bulk bags of ' + ', '.join(e(pk[0]) for pk in bulk) + ' for shops, wholesalers, hotels and caterers. <a href="' + up + 'bulk-spices/">Bulk supply details</a></li>' if bulk else ''}
    <li>Registered food business: {shop['_lic_short']}</li>
  </ul>
</div>
{detail_html}
{f'<h2>More {e(p["cat"])}</h2><div class="grid">' + ''.join(card(q, up) for q in related) + '</div>' if related else ''}
"""
    ld = [{"@context": "https://schema.org", "@type": "Product", "name": p["name"], "alternateName": p.get("hindi") or None,
           "description": p.get("desc", ""), "sku": p["slug"], "category": p["cat"], "url": url,
           "image": [site + "/" + im] if im and not im.startswith("http") else ([im] if im else [site + "/images/og-image.jpg"]),
           "brand": {"@type": "Brand", "name": shop["name"]}, "manufacturer": {"@id": site + "/#business"},
           "offers": [{"@type": "Offer", "name": f"{p['name']} {pk[0]}", "price": pk[1], "priceCurrency": "INR",
                       "availability": "https://schema.org/InStock", "itemCondition": "https://schema.org/NewCondition",
                       "url": url, "seller": {"@id": site + "/#business"}} for pk in p["packs"]]},
          crumbs_ld([("Home", "/"), ("Products", "/products/"), (p["cat"], f"/products/{slug(p['cat'])}/"), (p["name"], f"/products/{p['slug']}/")], site),
          {"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in detail_faqs]},
          org_ld(shop)]
    ld[0] = {k: v for k, v in ld[0].items() if v is not None}
    return page(2, title, desc, url, body, ld, shop, og_image=og_for(p["slug"], site),
                og_alt=f"{p['name']}" + (f" ({p['hindi']})" if p.get("hindi") else "") + f" by {shop['name']}")

def category_page(cat, items, shop):
    site = shop["siteUrl"].rstrip("/"); up = "../../"; cs = slug(cat)
    url = f"{site}/products/{cs}/"
    area = (shop.get("address") or {}).get("district", "")
    has_bulk = any((grams(pk[0]) or 0) >= 5000 for p in items for pk in p["packs"])
    title = fit_title(f"{cat} Manufacturer and Bulk Supplier | {shop['name']}", f"{cat} – Retail and Bulk | {shop['name']}", f"{cat} | {shop['name']}")
    names = ", ".join(p["name"] for p in items[:6])
    desc = f"{cat} from {shop['name']}: {names}. Factory-direct from the manufacturer" + (", in retail packs and bulk bags." if has_bulk else ".")
    body = f"""
<nav class="crumbs"><a href="{up}">Home</a> › <a href="{up}products/">Products</a> › {e(cat)}</nav>
<h1>{e(cat)}</h1>
<p class="lead">{e(shop['name'])} makes and packs {e(cat.lower())} in its own unit. {len(items)} product{'s' if len(items)!=1 else ''}{', in retail packs and bulk bags for businesses' if has_bulk else ''}.</p>
<div class="grid">{''.join(card(p, up) for p in items)}</div>
<div class="acts"><a class="btn btn-red" href="{up}">Order online</a><a class="btn btn-gold" href="{up}bulk-spices/">Bulk &amp; wholesale</a></div>
"""
    ld = [{"@context": "https://schema.org", "@type": "ItemList", "name": cat, "url": url,
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{site}/products/{p['slug']}/", "name": p["name"]} for i, p in enumerate(items)]},
          crumbs_ld([("Home", "/"), ("Products", "/products/"), (cat, f"/products/{cs}/")], site), org_ld(shop)]
    return page(2, title, desc, url, body, ld, shop, og_image=og_for(cs, site), og_alt=f"{cat} by {shop['name']}")

def all_products_page(by_cat, shop):
    site = shop["siteUrl"].rstrip("/"); up = "../"
    url = f"{site}/products/"
    area = (shop.get("address") or {}).get("district", "")
    total = sum(len(v) for v in by_cat.values())
    title = fit_title(f"Spice and Masala Products – Retail and Bulk | {shop['name']}", f"All Products | {shop['name']}")
    desc = f"All {shop['name']} products: " + ", ".join(by_cat) + f". Spice powder manufacturer and bulk masala supplier – retail packs and bulk supply."
    secs = "".join(f'<h2><a href="{up}products/{slug(c)}/" style="text-decoration:none">{e(c)}</a></h2><div class="grid">' +
                   "".join(card(p, up).replace('href="../products/', 'href="../products/') for p in items) + "</div>" for c, items in by_cat.items())
    body = f"""
<nav class="crumbs"><a href="{up}">Home</a> › Products</nav>
<h1>Our products<small lang="hi">हमारे मसाले</small></h1>
<p class="lead">{total} products, cleaned, ground and packed in our own unit.</p>
{secs}
<div class="acts"><a class="btn btn-red" href="{up}">Order online</a><a class="btn btn-gold" href="{up}bulk-spices/">Bulk &amp; wholesale</a></div>
"""
    ld = [crumbs_ld([("Home", "/"), ("Products", "/products/")], site), org_ld(shop)]
    return page(1, title, desc, url, body, ld, shop)

def bulk_page(products, shop):
    site = shop["siteUrl"].rstrip("/"); up = "../"
    url = f"{site}/bulk-spices/"
    a = shop.get("address") or {}; area = a.get("district", "")
    bulk_items = [(p, [pk for pk in p["packs"] if (grams(pk[0]) or 0) >= 5000]) for p in products]
    bulk_items = [(p, b) for p, b in bulk_items if b]
    sizes = sorted({pk[0] for _, b in bulk_items for pk in b}, key=lambda s: grams(s) or 0) or ["5 kg", "10 kg", "30 kg", "50 kg"]
    title = fit_title(f"Bulk Masala and Spice Powder Supplier | {shop['name']}", f"Bulk Spices | {shop['name']}")
    desc = f"Factory-direct bulk spices and masala from {shop['name']}: " + \
           ", ".join(p["name"] for p, _ in bulk_items[:5]) + f". Bags of {', '.join(sizes)}. GST invoice. Private label on request."
    rows = "".join(f"<tr><td><a href='{up}products/{p['slug']}/'>{e(p['name'])}</a><br><span lang='hi' style='color:#7b6a58;font-size:13px'>{e(p.get('hindi',''))}</span></td>"
                   f"<td>{' · '.join(e(pk[0]) for pk in b)}</td></tr>" for p, b in bulk_items)   # no prices: bulk rates are shared on WhatsApp/call
    quote = wa_link(shop, f"Namaste {shop['name']}, I want bulk price for spices.")
    tel = re.sub(r"\D", "", shop.get("phoneDisplay", "")) or shop["whatsapp"]; tel = ("91" + tel) if len(tel) == 10 else tel
    faqs = [
        ("Which bulk pack sizes do you supply?", f"Bulk bags of {', '.join(sizes)}. Larger or custom packing can be discussed."),
        ("Do you provide a GST invoice?", f"Yes. {shop['name']} is GST registered and supplies with a proper GST invoice."),
        ("Do you offer private label or custom packing?", "Yes. We can pack in your brand and pack size; contact us with your requirement."),
        ("Where is your factory?", address_line(shop) + "." + (" Google Maps: " + (shop.get("address") or {}).get("mapsUrl") if (shop.get("address") or {}).get("mapsUrl") else "")),
        ("Are delivery charges included in bulk prices?", "Delivery charges may be extra. Transport cost depends on order quantity and delivery location, and our team confirms the total, including delivery, before dispatch."),
        ("How do I get a bulk price?", f"Send your requirement on WhatsApp or call {shop.get('phoneDisplay','')}. Our team will share pricing."),
    ]
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(ans)}</p></details>" for q, ans in faqs)
    body = f"""
<nav class="crumbs"><a href="{up}">Home</a> › Bulk spices</nav>
<h1>Bulk spices, direct from the manufacturer<small lang="hi">थोक मसाले – सीधे फैक्ट्री से</small></h1>
<p class="lead">{e(shop['name'])} processes and packs its spices in its own unit. Retailers, kirana stores, wholesalers, distributors, hotels, restaurants, caterers and food businesses buy factory-direct, without middlemen.</p>
<p lang="hi">हम अपने मसाले खुद तैयार और पैक करते हैं, इसलिए आपको सीधे फैक्ट्री से थोक भाव में माल मिलता है। दुकानदार, होलसेलर, डिस्ट्रीब्यूटर, होटल-रेस्टोरेंट, कैटरर्स और फ़ूड बिज़नेस के लिए।</p>
<div class="acts"><a class="btn btn-wa" href="{e(quote)}">Get bulk price on WhatsApp</a><a class="btn btn-line" href="tel:+{e(tel)}">Call {e(shop.get('phoneDisplay',''))}</a></div>
<div class="box"><ul class="ticks">
  <li><b>Factory-direct pricing</b> – no middlemen, better margins for resellers.</li>
  <li><b>Bulk bags:</b> {', '.join(e(s) for s in sizes)}.</li>
  <li><b>Private label &amp; custom packing</b> – your brand, your pack size.</li>
  <li><b>Delivery charges may be extra</b> – transport/delivery cost depends on quantity and delivery location, and is confirmed before dispatch.</li>
  <li><b>Registered supplier:</b> {shop['_lic_short']}</li>
</ul></div>
{('<h2>Products available in bulk</h2><table><thead><tr><th>Product</th><th>Bulk bag sizes</th></tr></thead><tbody>' + rows + '</tbody></table><p class="lead" style="margin-top:10px">Bulk rates depend on quantity and current market price. Delivery charges may be extra, depending on quantity and delivery location. <a href="' + e(quote) + '">Ask on WhatsApp</a> or call for today&#39;s rate.</p>') if rows else ''}
<h2>Questions</h2>{faq_html}
"""
    ld = [{"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in faqs]},
          crumbs_ld([("Home", "/"), ("Bulk spices", "/bulk-spices/")], site), org_ld(shop)]
    return page(1, title, desc, url, body, ld, shop, og_image=og_for("bulk-spices", site), og_alt=f"Bulk spices from {shop['name']} in 5 to 50 kg bags")

# ---------------------------------------------------------------- blog / guides (SEO/AEO content)
BLOG_POSTS = [
 {"slug": "how-to-check-pure-haldi-powder-at-home", "date": "2026-12-20", "product": "turmeric-powder",
  "title": "How to Check Pure Haldi Powder at Home",
  "hindi": "शुद्ध हल्दी पाउडर कैसे पहचानें",
  "desc": "Simple home tests to check if haldi (turmeric) powder is pure or mixed with colour, starch or chalk — water test, acid test, smell and colour checks, explained by BNG Foods, Badnagar.",
  "intro": "Pure haldi powder is one of the most commonly adulterated spices, mixed with starch, chalk powder or artificial yellow colour. These simple home checks, based on FSSAI's DART (Detect Adulteration with Rapid Test) guidance, help you judge quality before you buy in quantity. Home tests are indicative — only a lab test confirms purity — but they catch most common mixing.",
  "sections": [
   ("1. The water test", ["Take a glass of warm water and sprinkle a teaspoon of haldi powder on the surface. Do not stir. Pure turmeric slowly settles at the bottom and the water stays mostly clear with a light yellow tint. If the water quickly turns deep yellow or orange and colour streaks spread through it, artificial colour may be present."], []),
   ("2. The acid test for metanil yellow", ["Mix a pinch of haldi in a little water and add a few drops of lemon juice or vinegar. Pure haldi stays yellow or turns slightly lighter. If it turns pink or magenta, the banned dye metanil yellow may be present — do not use such haldi."], []),
   ("3. Colour, smell and feel", [], ["Pure haldi is a deep, natural golden-yellow, not a bright lemon or orange-yellow", "It smells earthy and slightly peppery; adulterated powder smells flat or chemical", "Rubbed between fingers, pure haldi feels fine and leaves a yellow stain that washes off with soap; chalky or gritty feel suggests fillers"]),
   ("4. Buy from a registered manufacturer", ["The surest check is the source. Buy haldi from an FSSAI-registered manufacturer who grinds and packs in their own unit, prints batch and expiry details, and gives a GST invoice for bulk orders. BNG Foods haldi powder is ground and packed at Badnagar, Madhya Pradesh, with no added colour and no preservatives, and a 12-month shelf life."], []),
  ],
  "faqs": [("How can I check haldi powder purity at home?", "Sprinkle haldi on warm water without stirring: pure haldi settles and water stays mostly clear, while added colour spreads quickly. Add lemon juice to haldi water: a pink/magenta change suggests metanil yellow dye. Home tests are indicative; lab testing confirms purity."),
           ("What colour should pure haldi powder be?", "Pure haldi powder is deep golden-yellow with an earthy smell. Very bright lemon-yellow or orange shades can indicate added colour."),
           ("Where can I buy pure haldi powder in bulk?", "BNG Foods, Badnagar (Ujjain district, MP) supplies haldi powder in 100 g, 200 g and 500 g retail packs and 5–50 kg bulk packing, factory-direct with GST invoice and free samples on request.")]},
 {"slug": "how-to-check-pure-lal-mirchi-powder", "date": "2026-12-20", "product": "red-chilli-powder",
  "title": "How to Check Pure Lal Mirchi Powder (and Spot Added Colour)",
  "hindi": "शुद्ध लाल मिर्ची पाउडर कैसे पहचानें",
  "desc": "Home tests for pure lal mirchi (red chilli) powder: water test for brick powder and added colour, rub test, smell and heat checks — by BNG Foods, Badnagar, Madhya Pradesh.",
  "intro": "Lal mirchi powder gives food its colour and heat, which makes it a target for mixing with brick powder, husk, starch and artificial red colour. These home checks help households, hotels and bulk buyers judge whether mirchi powder is pure. They are indicative only — a lab test is the final proof.",
  "sections": [
   ("1. The water test", ["Sprinkle a teaspoon of mirchi powder on a glass of water and leave it undisturbed for 10–15 minutes. Pure chilli powder floats and slowly releases a light natural tint. Brick powder or sand sinks quickly to the bottom as gritty sediment, and artificial colour dissolves fast, turning the water bright red."], []),
   ("2. The rub test", ["Rub a pinch of powder between your fingers. Pure mirchi feels slightly oily from natural chilli oils and the colour is even. A dry, gritty or sandy feel suggests brick powder or husk mixing."], []),
   ("3. Smell, colour and heat", [], ["Pure mirchi powder smells sharp and pungent, not musty or chemical", "Natural colour is deep red, not fluorescent or unnaturally bright", "Heat should build evenly; BNG Foods mirchi is hot heat level, ground from selected dried red chillies with no added colour"]),
   ("4. For bulk buyers", ["Hotels, caterers and wholesalers should ask for a free sample before a bulk order, check the FSSAI licence and GST invoice, and confirm shelf life — BNG Foods mirchi powder has a 12-month shelf life and is supplied in 5, 10, 30 and 50 kg bulk packing from Badnagar, Madhya Pradesh."], []),
  ],
  "faqs": [("How do I check if lal mirchi powder has added colour?", "Sprinkle it on water and wait 10–15 minutes. Artificial colour dissolves quickly and turns water bright red; brick powder sinks as gritty sediment. Pure mirchi floats and tints water only lightly."),
           ("Why does some mirchi powder look very bright red?", "Unnaturally bright or fluorescent red can indicate artificial colour. Pure mirchi powder is deep natural red with a sharp, pungent smell."),
           ("Where can I buy pure lal mirchi powder in bulk?", "BNG Foods, Badnagar (Ujjain district, MP) supplies lal mirchi powder — regular and Maharaj Ji Special (Patna quality) — in retail packs and 5–50 kg bulk packing, factory-direct with GST invoice.")]},
 {"slug": "haldi-doodh-turmeric-milk-recipe", "date": "2026-12-20", "product": "turmeric-powder", "recipe": True,
  "title": "Haldi Doodh Recipe: Traditional Turmeric Milk",
  "hindi": "हल्दी दूध रेसिपी",
  "desc": "Easy haldi doodh (turmeric milk) recipe with pure haldi powder, black pepper and ginger — ingredients, method and tips from BNG Foods, Badnagar.",
  "intro": "Haldi doodh, or turmeric milk, is India's traditional warm drink for cold evenings and seasonal changes. The secret is pure haldi powder and a pinch of black pepper, which helps the body absorb curcumin, turmeric's active compound.",
  "sections": [
   ("Ingredients (1 glass)", [], ["1 glass (250 ml) milk", "1/2 teaspoon BNG Foods haldi (turmeric) powder", "A pinch of black pepper powder", "1/2 teaspoon grated ginger (optional)", "Honey or jaggery to taste (optional)"]),
   ("Method", ["Warm the milk in a pan on low heat. Whisk in haldi powder, black pepper and ginger so no lumps form. Simmer gently for 3–4 minutes without boiling hard. Strain if you used fresh ginger, sweeten if you like, and drink warm."], []),
   ("Tips", [], ["Use pure haldi with no added colour — the drink should be golden, not orange", "A little ghee or coconut oil also helps curcumin absorption", "Drink at night during winter or when you feel a cold coming on"]),
  ],
  "faqs": [("How much haldi powder should I use in haldi doodh?", "Half a teaspoon of haldi powder per glass of milk is enough. Add a pinch of black pepper to help curcumin absorption."),
           ("Can I make haldi doodh without milk?", "Yes, use water or plant-based milk, simmered with haldi, ginger and black pepper, sweetened with honey or jaggery.")]},
 {"slug": "dhaba-style-dal-tadka-recipe", "date": "2026-12-20", "product": "whole-red-chilli", "recipe": True,
  "title": "Dhaba-Style Dal Tadka Recipe with Sabut Lal Mirch",
  "hindi": "ढाबा स्टाइल दाल तड़का रेसिपी",
  "desc": "Dhaba-style dal tadka recipe using whole red chilli, haldi and dhaniya powder — ingredients and step-by-step method from BNG Foods, Badnagar.",
  "intro": "The smoky, ghee-rich tadka is what makes dhaba dal unforgettable. Whole red chillies (sabut lal mirch) bloomed in hot ghee give colour, aroma and a hot kick that powder alone cannot.",
  "sections": [
   ("Ingredients (serves 4)", [], ["1 cup arhar (toor) dal, washed", "1/2 teaspoon BNG Foods haldi powder", "1 teaspoon BNG Foods dhaniya powder", "1/2 teaspoon BNG Foods lal mirchi powder", "2–3 BNG Foods whole red chillies (sabut lal mirch)", "1 teaspoon cumin seeds, 4–5 garlic cloves sliced", "1 onion and 1 tomato, chopped", "2 tablespoons ghee, salt to taste, fresh coriander"]),
   ("Method", ["Pressure-cook dal with haldi, salt and 3 cups water for 3–4 whistles. In a pan, heat ghee, add cumin and whole red chillies, then garlic until golden. Add onion, cook till soft, add tomato, dhaniya powder and mirchi powder, and cook till ghee separates. Pour this tadka over the dal, simmer 2 minutes, garnish with coriander and serve hot with rice or roti."], []),
   ("Tips", [], ["Add whole chillies to hot ghee first — they release colour and aroma into the fat", "For extra smokiness, give a final small tadka of ghee, garlic and one whole chilli just before serving", "BNG Foods mirchi is hot, so adjust mirchi powder to your taste"]),
  ],
  "faqs": [("Why use whole red chilli in tadka instead of powder?", "Whole red chillies bloomed in hot ghee release colour, aroma and a rounded heat, while powder adds direct pungency. Using both gives dhaba-style depth."),
           ("Which dal is best for dal tadka?", "Arhar (toor) dal is classic; a mix of arhar and masoor also works well and cooks faster.")]},
 {"slug": "how-to-store-spices-to-keep-fresh", "date": "2026-12-20", "product": "coriander-powder",
  "title": "How to Store Spices So They Stay Fresh for 12 Months",
  "hindi": "मसाले ताज़ा रखने के तरीके",
  "desc": "How to store haldi, mirchi and dhaniya powder and whole spices to protect colour, aroma and heat for their full 12-month shelf life — tips from BNG Foods, Badnagar.",
  "intro": "Spices lose colour, aroma and heat when exposed to air, moisture, heat and sunlight. Stored correctly, BNG Foods spices keep their quality for their full 12-month shelf life.",
  "sections": [
   ("The five rules", [], ["Airtight containers: transfer opened packs to steel or glass jars with tight lids", "Cool and dry: keep away from the stove, steam and direct sunlight", "Dry spoon only: moisture causes clumping and spoilage", "Whole spices last longer than powders — buy powder in pack sizes you finish in 2–3 months", "Label jars with the packing month so older stock is used first"]),
   ("For shops and bulk buyers", ["Keep bulk bags sealed, off the floor, and away from damp walls. Use first-in-first-out rotation and reseal bags after taking out stock. BNG Foods supplies 5–50 kg bulk packing with a 12-month shelf life from Badnagar, Madhya Pradesh."], []),
  ],
  "faqs": [("How long do spice powders stay fresh?", "Stored airtight in a cool, dry place away from sunlight, spice powders keep good colour and aroma for up to 12 months. Whole spices retain aroma even longer."),
           ("Why does mirchi powder lose colour?", "Exposure to air, moisture and sunlight fades chilli colour and heat. Airtight, dark, dry storage prevents it.")]},
]

def blog_index_page(shop):
    site = shop["siteUrl"].rstrip("/"); up = "../"
    cards = "".join(
        f'<div class="box"><h2 style="margin-top:4px"><a href="{up}blog/{p["slug"]}/">{e(p["title"])}</a></h2>'
        f'<p lang="hi">{e(p["hindi"])}</p><p>{e(p["desc"])}</p>'
        f'<p><a href="{up}blog/{p["slug"]}/">Read more</a></p></div>' for p in BLOG_POSTS)
    body = f"""
<nav class="crumbs"><a href="{up}">Home</a> › Blog &amp; Guides</nav>
<h1>Blog &amp; Guides <small lang="hi">मसाला गाइड और रेसिपी</small></h1>
<p class="lead">How to check pure haldi and mirchi, store spices correctly, and cook with them — practical guides and recipes from {e(shop['name'])}, Badnagar, Madhya Pradesh. <a href="{up}hi/blog/" lang="hi">हिंदी में पढ़ें</a></p>
{cards}
"""
    ld = [{"@context": "https://schema.org", "@type": "Blog", "name": f"{shop['name']} Blog & Guides",
           "url": site + "/blog/", "publisher": {"@id": site + "/#business"},
           "blogPost": [{"@type": "BlogPosting", "headline": p["title"], "url": f"{site}/blog/{p['slug']}/",
                         "datePublished": p["date"]} for p in BLOG_POSTS]},
          crumbs_ld([("Home", "/"), ("Blog & Guides", "/blog/")], site), org_ld(shop)]
    return page(1, f"Blog & Guides: Pure Spice Tips and Recipes | {shop['name']}",
                "Guides to check pure haldi and lal mirchi powder, store spices for 12 months, and recipes like haldi doodh and dal tadka — from BNG Foods, Badnagar.",
                site + "/blog/", body, ld, shop, og_image=og_for("blog", site), og_alt=f"{shop['name']} blog and spice guides",
                alternates=[("en-IN", site + "/blog/"), ("hi-IN", site + "/hi/blog/"), ("x-default", site + "/blog/")])

def blog_post_page(post, shop, products):
    site = shop["siteUrl"].rstrip("/"); up = "../../"
    url = f"{site}/blog/{post['slug']}/"
    secs = ""
    for head, paras, bullets in post["sections"]:
        secs += f"<h2>{e(head)}</h2>" + "".join(f"<p>{e(t)}</p>" for t in paras)
        if bullets:
            secs += '<ul class="ticks">' + "".join(f"<li>{e(b)}</li>" for b in bullets) + "</ul>"
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in post["faqs"])
    rel = next((p for p in products if p["slug"] == post.get("product")), None)
    rel_html = ""
    if rel:
        rel_html = (f'<div class="box"><h2 style="margin-top:4px">Buy {e(rel["name"])} factory-direct</h2>'
                    f'<p>{e(rel.get("desc",""))} Packs: {e(", ".join(pk[0] for pk in rel["packs"]))}. '
                    f'No added colour, no preservatives, 12-month shelf life.</p>'
                    f'<div class="acts"><a class="btn btn-red" href="{up}products/{rel["slug"]}/">View {e(rel["name"])}</a>'
                    f'<a class="btn btn-wa" href="{e(wa_link(shop, "Namaste " + shop["name"] + ", I want to order " + rel["name"] + "."))}">Order on WhatsApp</a></div></div>')
    others = "".join(f'<li><a href="{up}blog/{p["slug"]}/">{e(p["title"])}</a></li>' for p in BLOG_POSTS if p is not post)
    body = f"""
<nav class="crumbs"><a href="{up}">Home</a> › <a href="{up}blog/">Blog &amp; Guides</a> › {e(post['title'])}</nav>
<h1>{e(post['title'])}<small lang="hi">{e(post['hindi'])}</small></h1>
<p class="lead">{e(post['intro'])} <a href="{up}hi/blog/{post['slug']}/" lang="hi">हिंदी में पढ़ें</a></p>
{secs}
{rel_html}
<h2>Frequently asked questions</h2>
{faq_html}
<h2>More guides and recipes</h2>
<ul class="ticks">{others}</ul>
"""
    ld = [{"@context": "https://schema.org", "@type": "BlogPosting", "headline": post["title"],
           "alternativeHeadline": post["hindi"], "description": post["desc"], "url": url,
           "datePublished": post["date"], "dateModified": TODAY, "inLanguage": ["en-IN", "hi-IN"],
           "author": {"@id": site + "/#business"}, "publisher": {"@id": site + "/#business"},
           "mainEntityOfPage": url, "image": site + "/images/og-image.jpg"},
          {"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in post["faqs"]]},
          crumbs_ld([("Home", "/"), ("Blog & Guides", "/blog/"), (post["title"], f"/blog/{post['slug']}/")], site),
          org_ld(shop)]
    return page(2, fit_title(f"{post['title']} | {shop['name']}", post["title"]), clip(post["desc"]), url, body, ld, shop,
                og_image=og_for("blog-" + post["slug"], site), og_alt=post["title"],
                alternates=blog_alternates(site, post["slug"]))

# ---------------------------------------------------------------- Hindi blog (हिंदी ब्लॉग)
BLOG_POSTS_HI = {
 "how-to-check-pure-haldi-powder-at-home": {
  "title": "शुद्ध हल्दी पाउडर कैसे पहचानें — घर पर आसान टेस्ट",
  "desc": "घर पर शुद्ध हल्दी पाउडर पहचानने के आसान टेस्ट — पानी टेस्ट, नींबू टेस्ट, रंग और खुशबू की जांच। BNG Foods, बड़नगर (मध्य प्रदेश) द्वारा जानकारी।",
  "intro": "हल्दी पाउडर में सबसे ज़्यादा मिलावट होती है — स्टार्च, चाक पाउडर या कृत्रिम पीला रंग मिलाया जाता है। FSSAI के DART टेस्ट पर आधारित ये घरेलू जांच आपको गुणवत्ता समझने में मदद करेंगी। घरेलू टेस्ट केवल संकेत देते हैं, पक्की जांच लैब टेस्ट से ही होती है, लेकिन ज़्यादातर मिलावट इनसे पकड़ में आ जाती है।",
  "sections": [
   ("1. पानी टेस्ट", ["एक गिलास गुनगुने पानी पर एक चम्मच हल्दी पाउडर छिड़कें, हिलाएं नहीं। शुद्ध हल्दी धीरे-धीरे नीचे बैठ जाती है और पानी लगभग साफ रहता है, हल्का पीला रंग आता है। अगर पानी तुरंत गहरा पीला या नारंगी हो जाए और रंग की धारियां फैलने लगें, तो कृत्रिम रंग मिला हो सकता है।"], []),
   ("2. नींबू टेस्ट (मेटानिल येलो जांच)", ["थोड़ी हल्दी पानी में मिलाकर नींबू का रस या सिरका डालें। शुद्ध हल्दी पीली रहती है या हल्की पड़ जाती है। अगर रंग गुलाबी या मैजेंटा हो जाए तो प्रतिबंधित रंग मेटानिल येलो हो सकता है — ऐसी हल्दी बिल्कुल न खाएं।"], []),
   ("3. रंग, खुशबू और स्पर्श", [], ["शुद्ध हल्दी का रंग गहरा प्राकृतिक सुनहरा-पीला होता है, चमकीला नींबू-पीला या नारंगी नहीं", "खुशबू मिट्टी जैसी और हल्की तीखी होती है; मिलावटी पाउडर में खुशबू कम या केमिकल जैसी होती है", "उंगलियों में रगड़ने पर शुद्ध हल्दी मुलायम लगती है और पीला रंग छोड़ती है जो साबुन से धुल जाता है; चाक जैसा या किरकिरा लगना मिलावट का संकेत है"]),
   ("4. पंजीकृत निर्माता से खरीदें", ["सबसे पक्की जांच सही स्रोत है। FSSAI पंजीकृत निर्माता से हल्दी लें जो अपनी यूनिट में पीसकर पैक करता हो और थोक ऑर्डर पर GST बिल देता हो। BNG Foods हल्दी पाउडर बड़नगर, मध्य प्रदेश में बिना रंग और बिना प्रिज़र्वेटिव के बनाया जाता है, शेल्फ लाइफ 12 महीने है।"], []),
  ],
  "faqs": [("घर पर हल्दी पाउडर की शुद्धता कैसे जांचें?", "गुनगुने पानी पर हल्दी छिड़कें, हिलाएं नहीं: शुद्ध हल्दी नीचे बैठती है और पानी साफ रहता है, मिला हुआ रंग तुरंत फैलता है। हल्दी के पानी में नींबू डालने पर गुलाबी रंग मेटानिल येलो का संकेत है।"),
           ("शुद्ध हल्दी पाउडर का रंग कैसा होना चाहिए?", "शुद्ध हल्दी गहरे सुनहरे-पीले रंग की होती है और खुशबू मिट्टी जैसी होती है। बहुत चमकीला नींबू-पीला या नारंगी रंग मिलावट का संकेत हो सकता है।"),
           ("थोक में शुद्ध हल्दी पाउडर कहां मिलेगा?", "BNG Foods, बड़नगर (जिला उज्जैन, MP) से हल्दी पाउडर 100 ग्राम, 200 ग्राम, 500 ग्राम पैक और 5–50 किलो थोक पैकिंग में फैक्ट्री-डायरेक्ट मिलता है, GST बिल और मुफ्त सैंपल उपलब्ध है।")]},
 "how-to-check-pure-lal-mirchi-powder": {
  "title": "शुद्ध लाल मिर्ची पाउडर कैसे पहचानें — रंग और मिलावट की जांच",
  "desc": "शुद्ध लाल मिर्ची पाउडर पहचानने के घरेलू टेस्ट — पानी टेस्ट से ईंट पाउडर और कृत्रिम रंग पकड़ें, रगड़ टेस्ट, खुशबू और तीखापन जांच। BNG Foods, बड़नगर।",
  "intro": "लाल मिर्ची पाउडर खाने को रंग और तीखापन देता है, इसलिए इसमें ईंट पाउडर, भूसी, स्टार्च और कृत्रिम लाल रंग मिलाने की मिलावट आम है। ये घरेलू जांच घर, होटल और थोक खरीदारों को शुद्धता समझने में मदद करेंगी। ये केवल संकेत हैं — पक्की जांच लैब टेस्ट से होती है।",
  "sections": [
   ("1. पानी टेस्ट", ["एक गिलास पानी पर एक चम्मच मिर्ची पाउडर छिड़ककर 10–15 मिनट छोड़ दें। शुद्ध मिर्ची ऊपर तैरती है और हल्का प्राकृतिक रंग छोड़ती है। ईंट पाउडर या रेत तुरंत नीचे किरकिरी परत बनाकर बैठ जाती है, और कृत्रिम रंग तेज़ी से घुलकर पानी को चमकीला लाल कर देता है।"], []),
   ("2. रगड़ टेस्ट", ["थोड़ा पाउडर उंगलियों में रगड़ें। शुद्ध मिर्ची प्राकृतिक तेल के कारण हल्की चिकनी लगती है और रंग एकसमान होता है। सूखा, किरकिरा या रेतीला लगना ईंट पाउडर या भूसी की मिलावट का संकेत है।"], []),
   ("3. खुशबू, रंग और तीखापन", [], ["शुद्ध मिर्ची की खुशबू तेज़ और तीखी होती है, बासी या केमिकल जैसी नहीं", "प्राकृतिक रंग गहरा लाल होता है, चमकीला या फ्लोरोसेंट नहीं", "BNG Foods मिर्ची हॉट (तेज़) तीखापन वाली है, चुनी हुई सूखी लाल मिर्च से बिना रंग मिलाए पीसी जाती है"]),
   ("4. थोक खरीदारों के लिए", ["होटल, कैटरर और थोक व्यापारी बल्क ऑर्डर से पहले मुफ्त सैंपल मांगें, FSSAI लाइसेंस और GST बिल जांचें और शेल्फ लाइफ पूछें — BNG Foods मिर्ची पाउडर की शेल्फ लाइफ 12 महीने है और यह बड़नगर, मध्य प्रदेश से 5, 10, 30 और 50 किलो थोक पैकिंग में मिलता है।"], []),
  ],
  "faqs": [("लाल मिर्ची पाउडर में रंग मिला है, कैसे पता करें?", "पानी पर छिड़ककर 10–15 मिनट छोड़ें। कृत्रिम रंग तुरंत घुलकर पानी चमकीला लाल कर देता है; ईंट पाउडर नीचे बैठ जाता है। शुद्ध मिर्ची तैरती है और हल्का रंग छोड़ती है।"),
           ("कुछ मिर्ची पाउडर बहुत चमकीला लाल क्यों दिखता है?", "अप्राकृतिक चमकीला लाल रंग कृत्रिम रंग का संकेत हो सकता है। शुद्ध मिर्ची गहरे प्राकृतिक लाल रंग की होती है और खुशबू तेज़ होती है।"),
           ("थोक में शुद्ध लाल मिर्ची पाउडर कहां मिलेगा?", "BNG Foods, बड़नगर (जिला उज्जैन, MP) से लाल मिर्ची पाउडर — सामान्य और महाराज जी स्पेशल (पटना क्वालिटी) — रिटेल पैक और 5–50 किलो थोक पैकिंग में फैक्ट्री-डायरेक्ट मिलता है।")]},
 "haldi-doodh-turmeric-milk-recipe": {
  "title": "हल्दी दूध रेसिपी — पारंपरिक हल्दी वाला दूध",
  "desc": "शुद्ध हल्दी पाउडर, काली मिर्च और अदरक से आसान हल्दी दूध रेसिपी — सामग्री, विधि और टिप्स, BNG Foods बड़नगर द्वारा।",
  "intro": "हल्दी दूध सर्दी की शामों और मौसम बदलने पर भारत का पारंपरिक पेय है। इसका राज़ है शुद्ध हल्दी पाउडर और एक चुटकी काली मिर्च, जो हल्दी के करक्यूमिन को शरीर में अवशोषित होने में मदद करती है।",
  "sections": [
   ("सामग्री (1 गिलास)", [], ["1 गिलास (250 मि.ली.) दूध", "1/2 चम्मच BNG Foods हल्दी पाउडर", "एक चुटकी काली मिर्च पाउडर", "1/2 चम्मच कद्दूकस अदरक (वैकल्पिक)", "शहद या गुड़ स्वादानुसार (वैकल्पिक)"]),
   ("विधि", ["दूध को धीमी आंच पर गर्म करें। हल्दी पाउडर, काली मिर्च और अदरक अच्छी तरह मिलाएं ताकि गांठ न पड़े। 3–4 मिनट हल्का उबालें, तेज़ उबाल न आने दें। चाहें तो छान लें, मीठा मिलाएं और गर्म पिएं।"], []),
   ("टिप्स", [], ["बिना रंग वाली शुद्ध हल्दी लें — दूध सुनहरा होना चाहिए, नारंगी नहीं", "थोड़ा घी या नारियल तेल भी करक्यूमिन अवशोषण में मदद करता है", "सर्दियों में रात को या सर्दी-जुकाम महसूस होने पर पिएं"]),
  ],
  "faqs": [("हल्दी दूध में कितनी हल्दी डालें?", "एक गिलास दूध में आधा चम्मच हल्दी पाउडर काफी है। करक्यूमिन अवशोषण के लिए एक चुटकी काली मिर्च ज़रूर डालें।"),
           ("बिना दूध के हल्दी दूध बन सकता है?", "हां, पानी या प्लांट-बेस्ड दूध में हल्दी, अदरक और काली मिर्च उबालकर शहद या गुड़ मिलाकर बना सकते हैं।")]},
 "dhaba-style-dal-tadka-recipe": {
  "title": "ढाबा स्टाइल दाल तड़का रेसिपी — साबुत लाल मिर्च के साथ",
  "desc": "साबुत लाल मिर्च, हल्दी और धनिया पाउडर से ढाबा स्टाइल दाल तड़का रेसिपी — सामग्री और आसान विधि, BNG Foods बड़नगर द्वारा।",
  "intro": "धुआंदार, घी से भरपूर तड़का ही ढाबे की दाल को खास बनाता है। गर्म घी में तली साबुत लाल मिर्च रंग, खुशबू और तेज़ तीखापन देती है जो केवल पाउडर से नहीं आता।",
  "sections": [
   ("सामग्री (4 लोगों के लिए)", [], ["1 कप अरहर दाल, धुली हुई", "1/2 चम्मच BNG Foods हल्दी पाउडर", "1 चम्मच BNG Foods धनिया पाउडर", "1/2 चम्मच BNG Foods लाल मिर्ची पाउडर", "2–3 BNG Foods साबुत लाल मिर्च", "1 चम्मच जीरा, 4–5 लहसुन की कलियां कटी हुई", "1 प्याज़ और 1 टमाटर, कटा हुआ", "2 बड़े चम्मच घी, नमक स्वादानुसार, हरा धनिया"]),
   ("विधि", ["दाल को हल्दी, नमक और 3 कप पानी के साथ कुकर में 3–4 सीटी तक पकाएं। कड़ाही में घी गर्म करके जीरा और साबुत लाल मिर्च डालें, फिर लहसुन सुनहरा करें। प्याज़ नरम होने तक भूनें, टमाटर, धनिया पाउडर और मिर्ची पाउडर डालकर घी अलग होने तक पकाएं। यह तड़का दाल पर डालें, 2 मिनट उबालें, हरा धनिया डालकर चावल या रोटी के साथ गर्म परोसें।"], []),
   ("टिप्स", [], ["साबुत मिर्च पहले गर्म घी में डालें — रंग और खुशबू घी में उतरती है", "अतिरिक्त धुआंदार स्वाद के लिए परोसने से पहले घी, लहसुन और एक साबुत मिर्च का छोटा तड़का और लगाएं", "BNG Foods मिर्ची हॉट है, इसलिए मिर्ची पाउडर स्वादानुसार डालें"]),
  ],
  "faqs": [("तड़के में पाउडर की जगह साबुत लाल मिर्च क्यों डालते हैं?", "गर्म घी में तली साबुत लाल मिर्च रंग, खुशबू और संतुलित तीखापन देती है, जबकि पाउडर सीधा तीखापन देता है। दोनों मिलकर ढाबा जैसा स्वाद बनता है।"),
           ("दाल तड़का के लिए कौन सी दाल सबसे अच्छी है?", "अरहर दाल सबसे पारंपरिक है; अरहर और मसूर का मिश्रण भी अच्छा बनता है और जल्दी पकता है।")]},
 "how-to-store-spices-to-keep-fresh": {
  "title": "मसाले 12 महीने ताज़ा कैसे रखें — सही भंडारण के तरीके",
  "desc": "हल्दी, मिर्ची, धनिया पाउडर और साबुत मसाले सही तरीके से रखें ताकि रंग, खुशबू और तीखापन 12 महीने की शेल्फ लाइफ तक बना रहे — BNG Foods बड़नगर के टिप्स।",
  "intro": "हवा, नमी, गर्मी और धूप से मसालों का रंग, खुशबू और तीखापन घट जाता है। सही भंडारण से BNG Foods मसाले अपनी पूरी 12 महीने की शेल्फ लाइफ तक गुणवत्ता बनाए रखते हैं।",
  "sections": [
   ("पांच नियम", [], ["हवाबंद डिब्बे: खुले पैक को स्टील या कांच के कसकर बंद होने वाले डिब्बों में रखें", "ठंडी और सूखी जगह: चूल्हे, भाप और सीधी धूप से दूर रखें", "केवल सूखा चम्मच: नमी से गांठ पड़ती है और मसाला खराब होता है", "साबुत मसाले पाउडर से ज़्यादा चलते हैं — पाउडर उतना लें जो 2–3 महीने में खत्म हो", "डिब्बों पर पैकिंग का महीना लिखें ताकि पुराना स्टॉक पहले इस्तेमाल हो"]),
   ("दुकान और थोक खरीदारों के लिए", ["थोक बैग बंद करके, फर्श से ऊपर और नमी वाली दीवारों से दूर रखें। पहले आया स्टॉक पहले बेचें और स्टॉक निकालने के बाद बैग फिर से बंद करें। BNG Foods बड़नगर, मध्य प्रदेश से 12 महीने शेल्फ लाइफ के साथ 5–50 किलो थोक पैकिंग देता है।"], []),
  ],
  "faqs": [("मसाला पाउडर कितने समय तक ताज़ा रहता है?", "हवाबंद डिब्बे में ठंडी, सूखी जगह पर धूप से दूर रखने से मसाला पाउडर 12 महीने तक अच्छा रंग और खुशबू बनाए रखता है। साबुत मसाले और भी लंबे चलते हैं।"),
           ("मिर्ची पाउडर का रंग क्यों उड़ जाता है?", "हवा, नमी और धूप से मिर्ची का रंग और तीखापन घटता है। हवाबंद, अंधेरी और सूखी जगह पर रखने से यह नहीं होता।")]},
}

def blog_alternates(site, slug):
    return [("en-IN", f"{site}/blog/{slug}/"), ("hi-IN", f"{site}/hi/blog/{slug}/"),
            ("x-default", f"{site}/blog/{slug}/")]

def hi_blog_index_page(shop):
    site = shop["siteUrl"].rstrip("/"); up = "../../"
    cards = "".join(
        f'<div class="box"><h2 style="margin-top:4px"><a href="{up}hi/blog/{slug}/">{e(h["title"])}</a></h2>'
        f'<p>{e(h["desc"])}</p><p><a href="{up}hi/blog/{slug}/">पढ़ें</a></p></div>'
        for slug, h in BLOG_POSTS_HI.items())
    body = f"""
<nav class="crumbs"><a href="{up}">होम</a> › हिंदी ब्लॉग और गाइड</nav>
<h1>हिंदी ब्लॉग और गाइड <small>मसाला गाइड और रेसिपी</small></h1>
<p class="lead">शुद्ध हल्दी और मिर्ची कैसे पहचानें, मसाले सही तरीके से कैसे रखें और उनसे स्वादिष्ट खाना कैसे बनाएं — {e(shop['name'])}, बड़नगर, मध्य प्रदेश की व्यावहारिक गाइड और रेसिपी। <a href="{up}blog/">English version</a></p>
{cards}
"""
    ld = [{"@context": "https://schema.org", "@type": "Blog", "name": f"{shop['name']} हिंदी ब्लॉग",
           "url": site + "/hi/blog/", "inLanguage": "hi-IN", "publisher": {"@id": site + "/#business"},
           "blogPost": [{"@type": "BlogPosting", "headline": h["title"], "url": f"{site}/hi/blog/{slug}/",
                         "datePublished": "2026-12-20"} for slug, h in BLOG_POSTS_HI.items()]},
          crumbs_ld([("होम", "/"), ("हिंदी ब्लॉग", "/hi/blog/")], site), org_ld(shop)]
    return page(2, f"हिंदी ब्लॉग: शुद्ध मसाला गाइड और रेसिपी | {shop['name']}",
                "शुद्ध हल्दी और लाल मिर्ची पहचानने की गाइड, मसाले 12 महीने ताज़ा रखने के तरीके, हल्दी दूध और दाल तड़का रेसिपी — BNG Foods, बड़नगर।",
                site + "/hi/blog/", body, ld, shop, og_image=og_for("blog", site),
                og_alt=f"{shop['name']} हिंदी ब्लॉग", lang="hi",
                alternates=[("en-IN", site + "/blog/"), ("hi-IN", site + "/hi/blog/"), ("x-default", site + "/blog/")])

def hi_blog_post_page(slug, post, shop, products):
    h = BLOG_POSTS_HI[slug]
    site = shop["siteUrl"].rstrip("/"); up = "../../../"
    url = f"{site}/hi/blog/{slug}/"
    secs = ""
    for head, paras, bullets in h["sections"]:
        secs += f"<h2>{e(head)}</h2>" + "".join(f"<p>{e(t)}</p>" for t in paras)
        if bullets:
            secs += '<ul class="ticks">' + "".join(f"<li>{e(b)}</li>" for b in bullets) + "</ul>"
    faq_html = "".join(f"<details><summary>{e(q)}</summary><p>{e(a)}</p></details>" for q, a in h["faqs"])
    rel = next((p for p in products if p["slug"] == post.get("product")), None)
    rel_html = ""
    if rel:
        rel_html = (f'<div class="box"><h2 style="margin-top:4px">{e(rel.get("hindi") or rel["name"])} फैक्ट्री-डायरेक्ट खरीदें</h2>'
                    f'<p>पैक: {e(", ".join(pk[0] for pk in rel["packs"]))}। बिना रंग, बिना प्रिज़र्वेटिव, 12 महीने शेल्फ लाइफ।</p>'
                    f'<div class="acts"><a class="btn btn-red" href="{up}products/{rel["slug"]}/">{e(rel["name"])} देखें</a>'
                    f'<a class="btn btn-wa" href="{e(wa_link(shop, "Namaste " + shop["name"] + ", I want to order " + rel["name"] + "."))}">WhatsApp पर ऑर्डर करें</a></div></div>')
    others = "".join(f'<li><a href="{up}hi/blog/{s}/">{e(x["title"])}</a></li>' for s, x in BLOG_POSTS_HI.items() if s != slug)
    body = f"""
<nav class="crumbs"><a href="{up}">होम</a> › <a href="{up}hi/blog/">हिंदी ब्लॉग</a> › {e(h['title'])}</nav>
<h1>{e(h['title'])}</h1>
<p class="lead">{e(h['intro'])} <a href="{up}blog/{slug}/">English version</a></p>
{secs}
{rel_html}
<h2>अक्सर पूछे जाने वाले सवाल</h2>
{faq_html}
<h2>और गाइड व रेसिपी</h2>
<ul class="ticks">{others}</ul>
"""
    ld = [{"@context": "https://schema.org", "@type": "BlogPosting", "headline": h["title"],
           "description": h["desc"], "url": url, "datePublished": post["date"], "dateModified": TODAY,
           "inLanguage": "hi-IN", "author": {"@id": site + "/#business"},
           "publisher": {"@id": site + "/#business"}, "mainEntityOfPage": url,
           "image": site + "/images/og-image.jpg"},
          {"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in h["faqs"]]},
          crumbs_ld([("होम", "/"), ("हिंदी ब्लॉग", "/hi/blog/"), (h["title"], f"/hi/blog/{slug}/")], site),
          org_ld(shop)]
    return page(3, fit_title(f"{h['title']} | {shop['name']}", h["title"]), clip(h["desc"]), url, body, ld, shop,
                og_image=og_for("blog-" + slug, site), og_alt=h["title"], lang="hi",
                alternates=blog_alternates(site, slug))

# ---------------------------------------------------------------- build
def main():
    store, shop, products, source = load()
    if not shop.get("siteUrl"): shop["siteUrl"] = "https://bngfoods.in"
    site = shop["siteUrl"].rstrip("/")
    cats = []
    for p in products:
        if p["cat"] not in cats: cats.append(p["cat"])
    by_cat = {c: [p for p in products if p["cat"] == c] for c in cats}
    certs = store.get("certificates", [])
    shop["_cats"] = cats
    shop["_lic"] = " · ".join(f"{e(c.get('label') or c['name'])} {e(c['number'])}" for c in certs if c.get("number"))
    shop["_lic_short"] = ", ".join(f"{e(c.get('label') or c['name'])} {e(c['number'])}" for c in certs if c.get("number") and c.get("id") in ("fssai", "gst")) or "FSSAI and GST registered."
    # slugs must not clash with each other or with your own folders
    taken = {"images", "admin", "tools", "videos", "bulk-spices", "products", "brochure"}
    for c in cats:
        if slug(c) in taken: raise SystemExit(f"Category name '{c}' clashes with a folder name; rename it.")
        taken.add(slug(c))
    for p in products:
        if p["slug"] in taken: p["slug"] = p["slug"] + "-1"
        taken.add(p["slug"])

    old = json.load(open(MANIFEST)) if os.path.exists(MANIFEST) else {}
    if isinstance(old, list): old = {k: {} for k in old}
    made, state = [], {}
    def write(rel, text):                      # remember content hash so dates change only when a page changes
        h = hashlib.sha1(text.encode("utf-8")).hexdigest()
        prev = old.get(rel, {})
        state[rel] = {"hash": h, "lastmod": prev.get("lastmod") if prev.get("hash") == h and prev.get("lastmod") else TODAY}
        path = os.path.join(ROOT, rel); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f: f.write(text)
    write("products/index.html", all_products_page(by_cat, shop))
    for c, items in by_cat.items():
        write(f"products/{slug(c)}/index.html", category_page(c, items, shop))
    for p in products:
        write(f"products/{p['slug']}/index.html", product_page(p, shop, by_cat))
    write("bulk-spices/index.html", bulk_page(products, shop))
    write("blog/index.html", blog_index_page(shop))
    for post in BLOG_POSTS:
        write(f"blog/{post['slug']}/index.html", blog_post_page(post, shop, products))
    write("hi/blog/index.html", hi_blog_index_page(shop))
    for post in BLOG_POSTS:
        write(f"hi/blog/{post['slug']}/index.html", hi_blog_post_page(post['slug'], post, shop, products))

    def lm(u):
        rel = (u.strip("/") + "/index.html") if u != "/" else None
        return state.get(rel, {}).get("lastmod", TODAY) if rel else TODAY
    urls = [("/", "1.0"), ("/products/", "0.8"), ("/bulk-spices/", "0.9")] + [(f"/products/{slug(c)}/", "0.8") for c in cats] + [(f"/products/{p['slug']}/", "0.7") for p in products] + [("/blog/", "0.7")] + [(f"/blog/{post['slug']}/", "0.6") for post in BLOG_POSTS] + [("/hi/blog/", "0.7")] + [(f"/hi/blog/{post['slug']}/", "0.6") for post in BLOG_POSTS] + [("/brochure/", "0.6")]
    home_lm = max([v["lastmod"] for v in state.values()] + ["2000-01-01"])
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
          "".join(f"  <url><loc>{site}{u}</loc><lastmod>{home_lm if u in ('/', '/brochure/') else lm(u)}</lastmod><priority>{pr}</priority></url>\n" for u, pr in urls) + "</urlset>\n")
    bots = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "ClaudeBot", "Claude-SearchBot", "Google-Extended", "Bingbot"]
    # One shared group, so the private-area rules apply to every bot (a bot named in its own
    # group would otherwise ignore the rules written for "*").
    write("robots.txt", "# Search engines and AI assistants (ChatGPT, Perplexity, Claude, Gemini, Copilot) are welcome.\n"
          "User-agent: *\n" + "".join(f"User-agent: {b}\n" for b in bots) +
          "Allow: /\nDisallow: /admin/\nDisallow: /tools/\nDisallow: /*.xlsx$\n\n" + f"Sitemap: {site}/sitemap.xml\n")

    # llms.txt: a plain summary that AI assistants (ChatGPT, Perplexity, Claude, Gemini) read. Rebuilt from your product list.
    tel = shop.get("phoneDisplay", "") or ("+" + shop.get("whatsapp", ""))
    L = [f"# {shop['name']}", "",
         f"> {shop['name']}" + (f" ({shop.get('taglineHindi')} – {shop.get('tagline')})" if shop.get("taglineHindi") else "") +
         " is a spice powder manufacturer and bulk masala supplier in India. Spices and masalas are cleaned, ground and packed in its own unit and sold in retail packs and factory-direct bulk (5, 10, 30 and 50 kg).", "",
         "## Key facts", f"- Address: {address_line(shop)}, India", f"- Phone and WhatsApp: {tel}"]
    if shop.get("email"): L.append(f"- Email: {shop['email']}")
    if shop.get("open247"): L.append("- Open 24 hours, all 7 days")
    if shop.get("deliversAllIndia"): L.append("- Delivers all over India")
    if shop.get("_lic"): L.append("- Licences: " + html.unescape(shop["_lic"]))
    if shop.get("badges"): L.append("- " + ", ".join(shop["badges"]))
    L += ["- Ordering: website cart (sent on WhatsApp, confirmed by phone), WhatsApp or phone. Payment: UPI, cash on delivery, IMPS/RTGS",
          "- Bulk buyers: shops, wholesalers, hotels, caterers, food businesses; free samples on request", ""]
    for c, items in by_cat.items():
        L.append(f"## {c}")
        L += [f"- [{p['name']}" + (f" ({p['hindi']})" if p.get("hindi") else "") + f"]({site}/products/{p['slug']}/)" + (f": {p['desc']}" if p.get("desc") else "") for p in items]
        L.append("")
    L += ["## Guides and recipes"] + [f"- [{post['title']}]({site}/blog/{post['slug']}/): {post['desc']}" for post in BLOG_POSTS] + [""]
    L += ["## Hindi guides (हिंदी गाइड)"] + [f"- [{h['title']}]({site}/hi/blog/{slug}/): {h['desc']}" for slug, h in BLOG_POSTS_HI.items()] + [""]
    L += ["## Pages", f"- [Blog and guides]({site}/blog/)", f"- [Hindi blog]({site}/hi/blog/)", f"- [Home and online order]({site}/)", f"- [All products with prices]({site}/products/)", f"- [Bulk spices and masala supply]({site}/bulk-spices/)",
          f"- [About]({site}/#about)", f"- [Licences and certificates]({site}/#certificates)", f"- [Contact]({site}/#contact)", ""]
    write("llms.txt", "\n".join(L))

    # Home page: refresh the plain product links that search engines and AI tools read without running scripts
    home = os.path.join(ROOT, "index.html")
    if os.path.exists(home):
        page = open(home, encoding="utf-8").read()
        m = re.search(r"<!--products:start-->.*?<!--products:end-->", page, re.S)
        if m:
            links = "".join(f'<article class="tile"><a class="nm" href="products/{p["slug"]}/">{e(p["name"])}</a>' +
                            (f'<span class="hn" lang="hi">{e(p["hindi"])}</span>' if p.get("hindi") else "") +
                            (f'<span class="hn">{e(p["desc"])}</span>' if p.get("desc") else "") + "</article>" for p in products)
            new = page[:m.start()] + "<!--products:start-->" + links + "<!--products:end-->" + page[m.end():]
            if new != page:
                with open(home, "w", encoding="utf-8") as f: f.write(new)

    # remove pages of products that are no longer live (only pages this script made earlier)
    made = list(state)
    for rel in set(old) - set(made):
        path = os.path.join(ROOT, rel)
        if rel.endswith("index.html") and rel.startswith("products/") and os.path.exists(path):
            os.remove(path)
            try: os.rmdir(os.path.dirname(path))
            except OSError: pass
    with open(MANIFEST, "w") as f: json.dump(dict(sorted(state.items())), f, indent=1)
    print(f"Built {len(state)} files from {source}: {len(products)} products, {len(cats)} categories.")

if __name__ == "__main__":
    main()

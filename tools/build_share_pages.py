#!/usr/bin/env python3
"""
Builds the Swipe Tap Deals share pages from the catalog feed.

  glow/api/catalog-v1.json  ->  t/<slug>/index.html   (one page per guide)
                                t/<slug>/og.png       (social preview image, if rsvg-convert is installed)
                                t/index.html          (all guides)

Run from the repository root:   python3 tools/build_share_pages.py

While the catalog has "demo": true, every page shows a "Demo preview" banner and is
hidden from search engines. Set "demo": false only when the prices come from real feeds.
Only uses the Python standard library. The pages also load live prices from the
catalog in the browser, so they stay up to date without rebuilding.
"""
import base64
import html
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "glow", "api", "catalog-v1.json")
OUT = os.path.join(ROOT, "t")
SITE = "https://demobyjoga.online"
ICON = os.path.join(ROOT, "glow", "img", "icon-180.png")
APP_SCHEME = "swipetapdeals://t/"

e = html.escape


def best_offer(product):
    offers = product.get("offers", [])
    pool = [o for o in offers if o.get("inStock", True)] or offers
    return min(pool, key=lambda o: o["price"]) if pool else None


def pct(price, was):
    if not was or price >= was:
        return 0
    return round((was - price) / was * 100)


def guide_rows(guide, products, stores):
    by_id = {p["id"]: p for p in products}
    rows = []
    for item in guide.get("items", []):
        p = by_id.get(item.get("productId"))
        if not p:
            continue
        o = best_offer(p)
        if not o:
            continue
        rows.append(
            {
                "product": p,
                "offer": o,
                "store": stores.get(o["store"], {"name": o["store"]})["name"],
                "pct": pct(o["price"], o.get("wasPrice", o["price"])),
                "note": item.get("note", ""),
            }
        )
    return rows


def og_svg(guide, rows):
    c1, c2 = (guide.get("coverColors") or ["#FF7AB6", "#5B2BD6"])[:2]
    best = max([r["pct"] for r in rows] or [0])
    icon = ""
    if os.path.exists(ICON):
        with open(ICON, "rb") as f:
            icon = base64.b64encode(f.read()).decode()
    title = guide["title"]
    # simple 2-line wrap
    words, lines, line = title.split(), [], ""
    for w in words:
        if len(line + " " + w) > 22 and line:
            lines.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    lines.append(line)
    tspans = "".join(
        f'<tspan x="80" dy="{0 if i == 0 else 96}">{e(t)}</tspan>' for i, t in enumerate(lines[:3])
    )
    sub = f"{len(rows)} picks" + (f" · up to {best}% off" if best else "")
    img = (
        f'<image href="data:image/png;base64,{icon}" x="80" y="70" width="96" height="96"/>' if icon else ""
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
<radialGradient id="h" cx=".8" cy=".2" r=".6"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<clipPath id="r"><rect x="80" y="70" width="96" height="96" rx="22"/></clipPath></defs>
<rect width="1200" height="630" fill="url(#g)"/><rect width="1200" height="630" fill="url(#h)"/>
<g clip-path="url(#r)">{img}</g>
<text x="196" y="132" font-family="Inter" font-weight="700" font-size="34" fill="#fff">Swipe Tap Deals</text>
<text x="80" y="300" font-family="Inter Display, Inter" font-weight="800" font-size="84" fill="#fff">{tspans}</text>
<text x="80" y="560" font-family="Inter" font-weight="600" font-size="36" fill="#fff" opacity=".92">{e(sub)} · Swipe the picks</text>
</svg>"""


PAGE_CSS = """
*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,-apple-system,sans-serif;color:#17151A;background:#fff;line-height:1.5}
a{color:#5B3FD6}.wrap{max-width:640px;margin:0 auto;padding:16px 18px 48px}
.top{display:flex;align-items:center;gap:10px;text-decoration:none;color:#17151A;font-weight:700;font-size:18px}
.top img{width:34px;height:34px;border-radius:9px}
.hero{margin:16px 0 14px;padding:22px;border-radius:24px;color:#fff}
.hero .e{font-size:46px;line-height:1}.hero h1{font-size:30px;line-height:1.1;margin:10px 0 6px;letter-spacing:-.5px}
.hero p{margin:0;opacity:.92;font-weight:500}
.intro{font-size:17px;color:#3D3842;margin:0 0 18px}
.app{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 22px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:48px;padding:0 18px;border-radius:14px;font-weight:700;text-decoration:none;border:0;font:inherit;cursor:pointer}
.dark{background:#17151A;color:#fff}.light{background:#F6F4F2;color:#17151A}.buy{background:#5B3FD6;color:#fff;min-height:44px}
.card{display:flex;gap:14px;align-items:center;padding:14px;border:1px solid #ECE8E4;border-radius:20px;margin-bottom:12px}
.thumb{flex:0 0 76px;height:76px;border-radius:16px;background:#F6F4F2;display:flex;align-items:center;justify-content:center;font-size:40px;position:relative}
.off{position:absolute;top:-6px;left:-6px;background:#C7254E;color:#fff;font-size:12px;font-weight:700;padding:3px 7px;border-radius:8px}
.info{flex:1;min-width:0}.store{font-size:13px;color:#6B6570}.name{font-weight:700;font-size:16px}
.note{font-size:14px;color:#3D3842;margin:2px 0 4px}.price{font-weight:700}.was{color:#6B6570;font-weight:400;text-decoration:line-through;font-size:14px}
.small{font-size:13px;color:#6B6570}.warn{background:#FFF8EC;border-radius:16px;padding:14px 16px;font-size:14px;color:#3D3842;margin:18px 0}
@media (max-width:420px){.card{flex-wrap:wrap}.card .buy{width:100%}}
"""

DEMO_META = '\n<meta name="robots" content="noindex, nofollow">'
DEMO_BANNER = (
    '<div style="margin:14px 0 0;padding:12px 14px;border-radius:14px;background:#17151A;color:#fff;font-size:14px">'
    "<b>Demo preview.</b> Example prices only. These are not real offers yet.</div>"
)

PAGE_JS = """
(function(){
  var slug = document.body.getAttribute('data-slug');
  function money(n){return '$'+Number(n).toFixed(2)}
  function best(p){var o=(p.offers||[]).filter(function(x){return x.inStock!==false});if(!o.length)o=p.offers||[];return o.reduce(function(a,b){return b.price<a.price?b:a},o[0])}
  function link(o,s,pid){var t=(s&&s.linkTemplate)||'{url}';var u=t.split('{url_encoded}').join(encodeURIComponent(o.url)).split('{url}').join(o.url).split('{product_id}').join(encodeURIComponent(pid)).split('{offer_store}').join(encodeURIComponent(o.store)).split('{source}').join('web-'+slug);return /^https?:\\/\\//.test(u)?u:o.url}
  fetch('/glow/api/catalog-v1.json?t='+Math.floor(Date.now()/60000)).then(function(r){return r.json()}).then(function(c){
    var g=(c.guides||[]).filter(function(x){return x.slug===slug})[0]; if(!g) return;
    var P={},S={}; (c.products||[]).forEach(function(p){P[p.id]=p}); (c.stores||[]).forEach(function(s){S[s.id]=s});
    document.querySelectorAll('[data-pid]').forEach(function(el){
      var p=P[el.getAttribute('data-pid')]; if(!p) return; var o=best(p); if(!o) return;
      var pc=o.wasPrice>o.price?Math.round((o.wasPrice-o.price)/o.wasPrice*100):0; var s=S[o.store]||{name:o.store};
      el.querySelector('.store').textContent=s.name;
      el.querySelector('.price').innerHTML=money(o.price)+(pc?' <span class="was">'+money(o.wasPrice)+'</span>':'');
      var off=el.querySelector('.off'); if(off){off.textContent='-'+pc+'%';off.style.display=pc?'':'none'}
      var a=el.querySelector('a.buy'); a.href=link(o,s,p.id); a.textContent='Buy at '+s.name;
    });
    var u=document.getElementById('updated'); if(u&&c.updatedAt) u.textContent='Prices checked: '+new Date(c.updatedAt).toLocaleString('en-AU',{dateStyle:'medium',timeStyle:'short'});
  }).catch(function(){});
  var gate=document.getElementById('buy-note');
  document.querySelectorAll('a.buy').forEach(function(a){a.addEventListener('click',function(ev){
    try{if(sessionStorage.getItem('stdOk')==='1')return}catch(e){}
    if(!confirm('Please check the price on the store website before you pay. Prices can change, and we are not responsible if they do. We may earn a commission. Continue?')){ev.preventDefault();return}
    try{sessionStorage.setItem('stdOk','1')}catch(e){}
  })});
})();
"""


def page(guide, rows, stores, has_og, demo=False):
    c1, c2 = (guide.get("coverColors") or ["#FF7AB6", "#5B2BD6"])[:2]
    slug = guide["slug"]
    url = f"{SITE}/t/{slug}"
    desc = guide.get("subtitle") or guide.get("intro", "")[:150]
    best = max([r["pct"] for r in rows] or [0])
    og_img = f"{SITE}/t/{slug}/og.png" if has_og else f"{SITE}/glow/img/icon.png"
    cards = []
    for r in rows:
        p, o = r["product"], r["offer"]
        was = o.get("wasPrice", o["price"])
        cards.append(
            f"""<div class="card" data-pid="{e(p['id'])}">
  <div class="thumb">{e(p.get('emoji', '🛍️'))}<span class="off"{'' if r['pct'] else ' style="display:none"'}>-{r['pct']}%</span></div>
  <div class="info"><div class="store">{e(r['store'])}</div><div class="name">{e(p['name'])}</div>
  {f'<div class="note">{e(r["note"])}</div>' if r['note'] else ''}
  <div class="price">${o['price']:.2f}{f' <span class="was">${was:.2f}</span>' if r['pct'] else ''}</div></div>
  <a class="btn buy" rel="sponsored nofollow noopener" target="_blank" href="{e(o['url'])}">Buy at {e(r['store'])}</a>
</div>"""
        )
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(guide['title'])} – Swipe Tap Deals</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">{DEMO_META if demo else ""}
<link rel="icon" href="/glow/img/icon-180.png"><link rel="apple-touch-icon" href="/glow/img/icon-180.png">
<meta property="og:type" content="article"><meta property="og:site_name" content="Swipe Tap Deals">
<meta property="og:title" content="{e(guide['title'])}{f' · up to {best}% off' if best else ''}">
<meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}">
<meta property="og:image" content="{og_img}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;700;800&display=swap" rel="stylesheet">
<style>{PAGE_CSS}</style>
</head>
<body data-slug="{e(slug)}">
<div class="wrap">
  <a class="top" href="/glow/"><img src="/glow/img/icon-180.png" alt="">Swipe Tap Deals</a>
  {DEMO_BANNER if demo else ""}
  <div class="hero" style="background:linear-gradient(135deg,{e(c1)},{e(c2)})">
    <div class="e">{e(guide.get('emoji', '✨'))}</div>
    <h1>{e(guide['title'])}</h1>
    <p>{len(rows)} picks{f' · up to {best}% off' if best else ''}</p>
  </div>
  <p class="intro">{e(guide.get('intro', ''))}</p>
  <div class="app">
    <a class="btn dark" href="{APP_SCHEME}{e(slug)}">Swipe these in the app</a>
    <span class="btn light">App Store &amp; Google Play: coming soon</span>
  </div>
  {''.join(cards)}
  <div class="warn">Prices can change and ours may be a little late. Please check the price on the store's website before you pay. We only share price information and are not responsible if a price changes. We may earn a commission when you buy, at no extra cost to you.</div>
  <p class="small" id="updated"></p>
  <p class="small"><a href="/t/">More picks</a> · <a href="/glow/privacy/">Privacy</a> · <a href="/glow/support/">Support</a> · © Apps by Joga</p>
</div>
<script>{PAGE_JS}</script>
</body>
</html>
"""


def index_page(guides, products, stores, demo=False):
    items = []
    for g in guides:
        rows = guide_rows(g, products, stores)
        c1, c2 = (g.get("coverColors") or ["#FF7AB6", "#5B2BD6"])[:2]
        best = max([r["pct"] for r in rows] or [0])
        items.append(
            f"""<a class="hero" style="display:block;text-decoration:none;background:linear-gradient(135deg,{e(c1)},{e(c2)})" href="/t/{e(g['slug'])}">
<div class="e">{e(g.get('emoji', '✨'))}</div><h1 style="font-size:24px">{e(g['title'])}</h1><p>{len(rows)} picks{f' · up to {best}% off' if best else ''}</p></a>"""
        )
    return f"""<!DOCTYPE html>
<html lang="en-AU"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Picks – Swipe Tap Deals</title>{DEMO_META if demo else ""}<link rel="icon" href="/glow/img/icon-180.png">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;700;800&display=swap" rel="stylesheet">
<style>{PAGE_CSS}</style></head>
<body><div class="wrap"><a class="top" href="/glow/"><img src="/glow/img/icon-180.png" alt="">Swipe Tap Deals</a>
{DEMO_BANNER if demo else ""}<h1 style="font-size:32px;margin:18px 0 4px">Picks</h1><p class="small" style="margin:0 0 8px">Short guides with the best beauty deals in Australia.</p>
{''.join(items)}
<p class="small">We may earn a commission when you buy. · <a href="/glow/privacy/">Privacy</a></p></div></body></html>
"""


def main():
    with open(CATALOG, encoding="utf-8") as f:
        cat = json.load(f)
    products = cat.get("products", [])
    stores = {s["id"]: s for s in cat.get("stores", [])}
    guides = cat.get("guides", [])
    rsvg = shutil.which("rsvg-convert")
    os.makedirs(OUT, exist_ok=True)
    keep = set()
    for g in guides:
        slug = g["slug"]
        keep.add(slug)
        d = os.path.join(OUT, slug)
        os.makedirs(d, exist_ok=True)
        rows = guide_rows(g, products, stores)
        has_og = False
        if rsvg:
            svg = os.path.join(d, "og.svg")
            with open(svg, "w", encoding="utf-8") as f:
                f.write(og_svg(g, rows))
            subprocess.run([rsvg, "-w", "1200", "-h", "630", svg, "-o", os.path.join(d, "og.png")], check=True)
            os.remove(svg)
        has_og = os.path.exists(os.path.join(d, "og.png"))
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(page(g, rows, stores, has_og, demo=bool(cat.get("demo"))))
        print("built /t/%s/ (%d picks)%s" % (slug, len(rows), " + og.png" if has_og else ""))
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_page(guides, products, stores, demo=bool(cat.get("demo"))))
    for name in os.listdir(OUT):
        p = os.path.join(OUT, name)
        if os.path.isdir(p) and name not in keep:
            print("old guide folder kept (delete by hand if not needed):", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())

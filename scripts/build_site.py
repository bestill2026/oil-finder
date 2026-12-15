#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_site.py — 정적 사이트 빌드 (메인 + 차종별 랜딩 + 모델 허브 + 공유 기능 + SEO)
=================================================================================
data/car_oil.db 와 scripts/template.html 로부터 아래를 생성합니다.

  index.html                메인 (차종 선택 / VIN)
  car/<슬러그>.html         차종·엔진별 결과 페이지 (검색 유입 + 공유 URL)
  model/<제조사-모델>.html  모델별 허브 페이지 (전 세대·엔진 목록)
  assets/style.css|app.js|data.js|logo.png|favicon.png
  sitemap.xml, robots.txt, .nojekyll

사용법 (scripts/ 폴더에서):
  python3 build_site.py --out .. --site-url https://mycarfit.xyz

※ index.html 은 빌드 산출물입니다. UI 수정은 template.html, 데이터 수정은 DB에서 하세요.
"""
import argparse, base64, hashlib, html, json, os, re, shutil, sqlite3, sys
from urllib.parse import quote

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import export_ui  # export_vehicles / export_cache / DB 경로 재사용 (DB = ../data/car_oil.db)

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(BASE, ".."), help="사이트 루트 출력 폴더")
ap.add_argument("--site-url", default="https://mycarfit.xyz")
ap.add_argument("--brand", default="마이카핏")
ap.add_argument("--template", default=os.path.join(BASE, "template.html"))
args = ap.parse_args()

OUT = os.path.abspath(args.out)
SITE = args.site_url.rstrip("/")
BRAND = args.brand
NAVER = os.environ.get("NAVER_SITE_VERIFICATION", "").strip()
esc = html.escape
MFR_GROUPS = [("국산", ["현대", "기아", "KGM", "르노코리아", "한국GM"]),
              ("수입", ["벤츠", "BMW", "아우디", "렉서스"])]


# ── 유틸 ────────────────────────────────────────────────
def clean(s):
    s = re.sub(r"\s+", "-", (s or "").strip())
    s = re.sub(r"[^\w.\-]", "", s)
    return re.sub(r"-{2,}", "-", s).strip("-.")


def car_slug(v):
    parts = [v["mfr"], v["model"], v["gen"], v["engine"]]
    if v["trim"] and v["trim"] != "기본":
        parts.append(v["trim"])
    return "-".join(p for p in (clean(x) for x in parts) if p)


def url_path(rel):
    return "/".join(quote(seg) for seg in rel.split("/"))


def yr(v):
    return f"{v['ys']}–{v['ye']}" if v["ye"] else f"{v['ys']}–현재"


def fuel_cls(f):
    return "fuel hev" if f == "하이브리드" else ("fuel dsl" if f == "디젤" else "fuel")


def oe_item(items):
    return next((f for f in items if "OE" in (f.get("brand") or "")), items[0] if items else None)


def wiper_text(v):
    items = (v.get("extras") or {}).get("와이퍼") or []
    d = next((i for i in items if i["label"] == "운전석"), None)
    p = next((i for i in items if i["label"] == "조수석"), None)
    if d and p:
        try:
            return f"{int(re.sub(r'[^0-9]', '', d['pn']))} / {int(re.sub(r'[^0-9]', '', p['pn']))}mm"
        except ValueError:
            return f"{d['pn']} / {p['pn']}"
    return items[0]["pn"] if items else None


# ── 데이터 ──────────────────────────────────────────────
conn = sqlite3.connect(export_ui.DB)
vehicles = export_ui.export_vehicles(conn)
cache, cdate = export_ui.export_cache(conn)
conn.close()

seen = set()
for v in vehicles:
    slug = car_slug(v)
    if slug in seen:
        slug += f"-{v['id']}"
    seen.add(slug)
    v["path"] = f"car/{slug}.html"
    v["hub"] = f"model/{clean(v['mfr'])}-{clean(v['model'])}.html"

models = {}
for v in vehicles:
    models.setdefault(v["hub"], {"mfr": v["mfr"], "model": v["model"], "items": []})["items"].append(v)

# ── 템플릿 분해 ─────────────────────────────────────────
tpl = open(args.template, encoding="utf-8").read()


def must(pat, text, flags=re.S, what=""):
    m = re.search(pat, text, flags)
    if not m:
        sys.exit(f"[중단] 템플릿에서 {what or pat} 를 찾지 못했어요.")
    return m


head = tpl[tpl.index("<head>") + 6: tpl.index("</head>")]
css = must(r"<style>(.*?)</style>", head, what="<style>").group(1)
head_tpl = head.replace(must(r"<style>.*?</style>", head).group(0), "@@STYLE@@")
head_tpl = re.sub(r"<title>.*?</title>", "@@TITLE@@", head_tpl, flags=re.S)
icon = must(r'<link rel="icon"[^>]*href="data:image/png;base64,([^"]+)"[^>]*>', head_tpl, what="favicon")
favicon_bytes = base64.b64decode(icon.group(1))
head_tpl = head_tpl.replace(icon.group(0), "@@ICON@@")
if "@@TITLE@@" not in head_tpl:
    sys.exit("[중단] 템플릿에서 <title> 을 찾지 못했어요.")

js = must(r"<script>(.*?)</script>", tpl[tpl.index("<body>"):], what="본문 <script>").group(1)
for line in ('const DATA = __DATA__;', 'const PRODUCT_CACHE = __CACHE__;',
             'const CACHE_DATE = "__CACHE_DATE__";'):
    if line not in js:
        sys.exit(f"[중단] 템플릿에서 데이터 선언을 찾지 못했어요: {line}")
    js = js.replace(line, "")

body = tpl[tpl.index("<body>") + len("<body>"): tpl.index("<script>", tpl.index("<body>"))]
RES = '<div id="result"></div>'
FINDER_START = '<div class="card" id="finder-card">'
if RES not in body or FINDER_START not in body or "<footer>" not in body:
    sys.exit("[중단] 템플릿 구조(finder-card / result / footer)를 찾지 못했어요.")
logo = must(r'(<img class="brand-logo" src=")data:image/png;base64,([^"]+)(")', body, what="헤더 로고")
logo_bytes = base64.b64decode(logo.group(2))
body = body.replace(logo.group(0), logo.group(1) + "@@LOGO@@" + logo.group(3))
BRAND_A = '<a href="#" id="brand-home"'
if BRAND_A not in body:
    sys.exit("[중단] 템플릿 헤더(#brand-home)를 찾지 못했어요.")

pre, rest = body.split(FINDER_START, 1)
finder_html = FINDER_START + rest.split(RES, 1)[0]
post = rest.split(RES, 1)[1]
post_head, post_footer = post.split("<footer>", 1)
post_footer = "<footer>" + post_footer
finder_sub = finder_html.replace(FINDER_START, '<div class="card" style="margin-top:16px" id="finder-card">', 1)

# ── 에셋 ────────────────────────────────────────────────
ver = lambda s: hashlib.md5(s.encode()).hexdigest()[:8]
data_js = ("const DATA=" + json.dumps(vehicles, ensure_ascii=False, separators=(",", ":")) +
           ";\nconst PRODUCT_CACHE=" + json.dumps(cache, ensure_ascii=False, separators=(",", ":")) +
           f';\nconst CACHE_DATE="{cdate}";\n')
V_CSS, V_JS = ver(css), ver(js)
V_LOGO = hashlib.md5(logo_bytes).hexdigest()[:8]

for d in ("car", "model", "assets"):
    shutil.rmtree(os.path.join(OUT, d), ignore_errors=True)
    os.makedirs(os.path.join(OUT, d), exist_ok=True)


def write(rel, text, mode="w"):
    with open(os.path.join(OUT, rel), mode, **({"encoding": "utf-8"} if mode == "w" else {})) as f:
        f.write(text)


write("assets/style.css", css.strip() + "\n")
write("assets/app.js", js.strip() + "\n")
write("assets/data.js", data_js)
write("assets/logo.png", logo_bytes, "wb")
write("assets/favicon.png", favicon_bytes, "wb")


# ── 공통 조각 ───────────────────────────────────────────
def site_nav(root, open_mfr=None):
    by = {}
    for hub, m in models.items():
        by.setdefault(m["mfr"], []).append((m["model"], hub))
    known = {b for _, bs in MFR_GROUPS for b in bs}
    groups = [(lab, [b for b in bs if b in by]) for lab, bs in MFR_GROUPS]
    extra = [b for b in by if b not in known]
    if extra:
        groups.append(("기타", extra))
    out = ""
    for lab, brands in groups:
        if not brands:
            continue
        out += f'<div class="nav-label">{lab}</div>'
        for b in brands:
            links = "".join(f'<a href="{root}{url_path(h)}">{esc(mdl)}</a>' for mdl, h in by[b])
            op = " open" if b == open_mfr else ""
            out += (f'<details class="acc"{op}><summary>{esc(b)}<span class="cnt">{len(by[b])}개 모델</span></summary>'
                    f'<div class="acc-body">{links}</div></details>')
    return (f'<nav class="site-nav" aria-label="차종별 규격 바로가기">'
            f'<h2>차종별 규격 바로가기</h2>{out}</nav>')


def page(root, title, desc, canon_rel, main_html, kind, preload):
    canon = f"{SITE}/{url_path(canon_rel)}" if canon_rel else f"{SITE}/"
    og_img = f"{SITE}/assets/logo.png"
    meta = (f'<title>{esc(title)}</title>\n'
            f'<meta name="description" content="{esc(desc)}">\n'
            f'<link rel="canonical" href="{canon}">\n'
            f'<meta property="og:type" content="website">\n'
            f'<meta property="og:site_name" content="{esc(BRAND)}">\n'
            f'<meta property="og:title" content="{esc(title)}">\n'
            f'<meta property="og:description" content="{esc(desc)}">\n'
            f'<meta property="og:url" content="{canon}">\n'
            f'<meta property="og:image" content="{og_img}">\n'
            f'<meta name="twitter:card" content="summary">\n'
            + (f'<meta name="naver-site-verification" content="{esc(NAVER)}">\n' if NAVER else ""))
    h = (head_tpl.replace("@@TITLE@@", meta)
         .replace("@@ICON@@", f'<link rel="icon" type="image/png" href="{root}assets/favicon.png?v={V_LOGO}">')
         .replace("@@STYLE@@", f'<link rel="stylesheet" href="{root}assets/style.css?v={V_CSS}">'))
    main = main_html.replace("@@LOGO@@", f"{root}assets/logo.png?v={V_LOGO}")
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>{h}</head>
<body>
{main}
<script>const PAGE_ROOT="{root}"; const PRELOAD_ID={preload}; const PAGE_KIND="{kind}";</script>
<script src="{root}assets/data.js?v={ver(cdate)}"></script>
<script src="{root}assets/app.js?v={V_JS}"></script>
</body>
</html>
"""


def sub_header(root):
    return pre.replace(BRAND_A, f'<a href="{root}" id="brand-home"', 1)


# ── index ───────────────────────────────────────────────
idx_pre = pre.replace('<p class="tagline">', f'<h1 class="sr-only">{esc(BRAND)} — 엔진오일·오일필터·에어컨필터·와이퍼 규격 찾기</h1>\n    <p class="tagline">', 1)
index_main = idx_pre + finder_html + RES + post_head + site_nav("") + post_footer
write("index.html", page("", f"{BRAND} — 내 차에 딱 맞는 부품 규격 찾기",
                         "차종 또는 차대번호로 내 차에 맞는 엔진오일·오일필터·에어컨필터·와이퍼 규격을 1분 안에 확인하세요. "
                         "현대·기아·제네시스·벤츠·BMW·아우디·렉서스·KGM·르노코리아·한국GM 지원.",
                         "", index_main, "index", "null"))


# ── 차종(엔진)별 페이지 ─────────────────────────────────
def spec_desc(v):
    o = v["oil"]
    name = f"{v['mfr']} {v['model']} {v['gen']}"
    if not o["visc"]:
        return f"{name}({yr(v)}) {v['engine']} 부품 규격 정보를 정리하고 있어요."
    d = (f"{name}({yr(v)}) {v['engine']} 엔진오일은 {o['visc']}, 주입량 {o['cap']}L, "
         f"표준 교환주기 {o['interval']:,}km입니다.")
    oe = oe_item(v["filters"])
    if oe:
        d += f" 오일필터 {oe['pn']}"
        ex = v.get("extras") or {}
        if ex.get("에어컨필터"):
            d += f", 에어컨필터 {oe_item(ex['에어컨필터'])['pn']}"
        w = wiper_text(v)
        if w:
            d += f", 와이퍼 {w}"
        d += "."
    return d + " 규격 확인 후 쿠팡에서 바로 비교해 보세요."


def static_card(v):
    o = v["oil"]
    title = f"{v['mfr']} {v['model']} {v['gen']}" + (f" · {v['trim']}" if v["trim"] != "기본" else "")
    rows = ""
    if o["visc"]:
        grades = " · ".join(g for g in (f"API {o['api']}" if o["api"] else "", f"ILSAC {o['ilsac']}" if o["ilsac"] else "") if g)
        rows = (f'<div class="spec-row"><dt>권장 점도</dt><dd>{esc(o["visc"])}</dd></div>'
                f'<div class="spec-row"><dt>오일 종류</dt><dd>{esc(o["type"] or "—")}</dd></div>'
                + (f'<div class="spec-row"><dt>품질 등급</dt><dd>{esc(grades)}</dd></div>' if grades else "")
                + f'<div class="spec-row"><dt>주입량 (필터 포함)</dt><dd>{o["cap"]} L</dd></div>'
                  f'<div class="spec-row"><dt>표준 교환주기</dt><dd>{o["interval"]:,} km</dd></div>'
                  f'<div class="spec-row"><dt>가혹조건 주기</dt><dd>{o["severe"]:,} km</dd></div>')
    parts = "".join(f'<div class="spec-row"><dt>오일필터 · {esc(f["brand"] or "")}</dt><dd>{esc(f["pn"])}</dd></div>'
                    for f in v["filters"])
    for tp, items in (v.get("extras") or {}).items():
        parts += "".join(f'<div class="spec-row"><dt>{esc(tp)} · {esc(i.get("label") or i.get("brand") or "")}</dt>'
                         f'<dd>{esc(i["pn"])}</dd></div>' for i in items)
    trust = ("취급설명서·순정부품몰에서 확인된 규격이에요." if o["verified"] else
             "동일 엔진 계열에서 추정한 값이 포함되어 있어요. 정비 전 취급설명서로 최종 확인해 주세요.")
    return f"""<section class="result-card" aria-label="차량 규격 정보">
<div class="result-head"><div class="result-headtxt"><h1 class="result-title">{esc(title)}</h1>
<div class="result-sub">{esc(v['engine'])} · {yr(v)}{f" · {v['cc']:,}cc" if v['cc'] else ""}</div></div></div>
<div class="result-body"><div class="spec-section"><p class="seo-p">{esc(spec_desc(v))}</p>
<dl class="spec-list">{rows}{parts}</dl>
<p class="seo-p">{esc(trust)}</p></div></div></section>"""


for v in vehicles:
    root = "../"
    name = f"{v['mfr']} {v['model']} {v['gen']}"
    crumb = (f'<nav class="crumb" aria-label="현재 위치"><a href="{root}">홈</a> › '
             f'<a href="{root}{url_path(v["hub"])}">{esc(v["mfr"])} {esc(v["model"])} 전체 규격</a> › '
             f'{esc(v["gen"])} {esc(v["engine"])}</nav>')
    main = (sub_header(root) + crumb + f'<div id="result">{static_card(v)}</div>' + finder_sub +
            post_head + site_nav(root, v["mfr"]) + post_footer)
    title = f"{name} {v['engine']} 엔진오일 규격·부품 품번 | {BRAND}"
    write(v["path"], page(root, title, spec_desc(v), v["path"], main, "car", v["id"]))

# ── 모델 허브 페이지 ────────────────────────────────────
for hub, m in models.items():
    root = "../"
    rows = ""
    for v in m["items"]:
        o = v["oil"]
        oe = oe_item(v["filters"])
        bits = [yr(v)] + ([o["visc"]] if o["visc"] else []) + ([f"오일필터 {oe['pn']}"] if oe else [])
        trim = f" · {v['trim']}" if v["trim"] != "기본" else ""
        rows += (f'<a class="engine-item" href="{root}{url_path(v["path"])}"><span>'
                 f'<span class="en">{esc(v["gen"])} · {esc(v["engine"])}{esc(trim)}</span><br>'
                 f'<span class="meta">{esc(" · ".join(bits))}</span></span>'
                 f'<span class="{fuel_cls(v["fuel"])}">{esc(v["fuel"])}</span></a>')
    full = f"{m['mfr']} {m['model']}"
    intro = (f"{full}의 세대·엔진별 엔진오일 점도, 주입량, 교환주기와 오일필터·에어컨필터·와이퍼 규격을 한곳에 모았어요. "
             "내 차의 세대와 엔진을 선택하면 상세 규격과 쿠팡 상품을 볼 수 있어요.")
    card = f"""<section class="result-card" aria-label="{esc(full)} 규격 목록">
<div class="result-head"><div class="result-headtxt"><h1 class="result-title">{esc(full)} 엔진오일·부품 규격</h1>
<div class="result-sub">{len(m['items'])}개 세대·엔진 조합</div></div></div>
<div class="result-body"><div class="spec-section"><p class="seo-p">{esc(intro)}</p><div class="engine-list">{rows}</div></div></div></section>"""
    crumb = f'<nav class="crumb" aria-label="현재 위치"><a href="{root}">홈</a> › {esc(full)}</nav>'
    main = (sub_header(root) + crumb + card + RES + finder_sub + post_head +
            site_nav(root, m["mfr"]) + post_footer)
    write(hub, page(root, f"{full} 엔진오일 규격·부품 품번 (전 세대) | {BRAND}", intro, hub, main, "model", "null"))

# ── sitemap / robots / nojekyll ─────────────────────────
urls = [f"{SITE}/"] + [f"{SITE}/{url_path(h)}" for h in models] + [f"{SITE}/{url_path(v['path'])}" for v in vehicles]
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      "".join(f"  <url><loc>{esc(u)}</loc></url>\n" for u in urls) + "</urlset>\n")
write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
write(".nojekyll", "")

print(f"빌드 완료 → {OUT}")
print(f"  index 1 + 모델 허브 {len(models)} + 차종 {len(vehicles)} = {1 + len(models) + len(vehicles)}페이지 / sitemap URL {len(urls)}개")
print(f"  site-url: {SITE} / 브랜드: {BRAND}")

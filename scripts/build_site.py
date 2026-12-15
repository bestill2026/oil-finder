#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_site.py — 정적 사이트 빌드 (차종별 랜딩 페이지 + 공유 기능 + SEO)
=====================================================================
car_oil.db 와 template.html 로부터 아래를 생성합니다.

  index.html              메인 (차종 선택 / VIN)
  car/<슬러그>.html       차종·엔진별 결과 페이지 (검색 유입 + 공유 URL)
  model/<제조사-모델>.html 모델별 허브 페이지 (전 세대·엔진 목록)
  assets/style.css|app.js|data.js
  sitemap.xml, robots.txt, .nojekyll

사용법:
  python3 build_site.py --out .. --site-url https://example.com
  (도메인 구매 후에는 --site-url 만 새 주소로 바꾸면 됩니다)

환경변수(선택): NAVER_SITE_VERIFICATION — 네이버 서치어드바이저 소유확인 메타 값
"""
import argparse, hashlib, html, json, os, re, shutil, sqlite3, sys
from urllib.parse import quote

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import export_ui  # export_vehicles / export_cache 재사용

ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(BASE, ".."), help="사이트 루트 출력 폴더")
ap.add_argument("--site-url", default="https://bestill2026.github.io/oil-finder")
ap.add_argument("--brand", default="오일파인더")
ap.add_argument("--template", default=os.path.join(BASE, "template.html"))
args = ap.parse_args()

OUT = os.path.abspath(args.out)
SITE = args.site_url.rstrip("/")
BRAND = args.brand
NAVER = os.environ.get("NAVER_SITE_VERIFICATION", "").strip()
esc = html.escape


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


def url_path(rel):            # 'car/한글.html' -> 'car/%ED%95%9C...html'
    return "/".join(quote(seg) for seg in rel.split("/"))


def yr(v):
    return f"{v['ys']}–{v['ye']}" if v["ye"] else f"{v['ys']}–현재"


def fuel_cls(f):
    return "fuel hev" if f == "하이브리드" else ("fuel dsl" if f == "디젤" else "fuel")


def oe_pn(v):
    oe = next((f for f in v["filters"] if "OE" in f["brand"]), None)
    return (oe or (v["filters"][0] if v["filters"] else None)) and \
           (oe or v["filters"][0])["pn"]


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

models = {}                    # hub path -> {mfr, model, items}
for v in vehicles:
    models.setdefault(v["hub"], {"mfr": v["mfr"], "model": v["model"], "items": []})["items"].append(v)

# ── 템플릿 분해 ─────────────────────────────────────────
tpl = open(args.template, encoding="utf-8").read()
css = re.search(r"<style>(.*?)</style>", tpl, re.S).group(1)
js = re.search(r"<script>(.*?)</script>", tpl, re.S).group(1)
for line in ('const DATA = __DATA__;', 'const PRODUCT_CACHE = __CACHE__;',
             'const CACHE_DATE = "__CACHE_DATE__";'):
    if line not in js:
        sys.exit(f"[중단] 템플릿에서 데이터 선언을 찾지 못했어요: {line}")
    js = js.replace(line, "")

body = tpl[tpl.index("<body>") + len("<body>"): tpl.index("<script>")]
RES = '<div id="result"></div>'
FINDER_START = '<div class="card" id="finder-card">'
if RES not in body or FINDER_START not in body:
    sys.exit("[중단] 템플릿 구조(finder-card / result)를 찾지 못했어요.")
pre, rest = body.split(FINDER_START, 1)
finder_html = FINDER_START + rest.split(RES, 1)[0]
post = rest.split(RES, 1)[1]                      # <footer>…</footer></div>
post_head, post_footer = post.split("<footer>", 1)
post_footer = "<footer>" + post_footer
BRAND_H1 = '<h1 class="brand">오일파인더<span class="dot">.</span></h1>'
if BRAND_H1 not in pre:
    sys.exit("[중단] 템플릿 헤더(h1.brand)를 찾지 못했어요.")


def brand_sub(root):
    return (f'<div class="brand"><a href="{root}index.html" '
            f'style="color:inherit;text-decoration:none">오일파인더<span class="dot">.</span></a></div>')


# ── 에셋 ────────────────────────────────────────────────
ver = lambda s: hashlib.md5(s.encode()).hexdigest()[:8]
data_js = ("const DATA=" + json.dumps(vehicles, ensure_ascii=False, separators=(",", ":")) +
           ";\nconst PRODUCT_CACHE=" + json.dumps(cache, ensure_ascii=False, separators=(",", ":")) +
           f';\nconst CACHE_DATE="{cdate}";\n')
V_CSS, V_JS = ver(css), ver(js)

for d in ("car", "model", "assets"):
    shutil.rmtree(os.path.join(OUT, d), ignore_errors=True)
    os.makedirs(os.path.join(OUT, d), exist_ok=True)


def write(rel, text):
    with open(os.path.join(OUT, rel), "w", encoding="utf-8") as f:
        f.write(text)


write("assets/style.css", css.strip() + "\n")
write("assets/app.js", js.strip() + "\n")
write("assets/data.js", data_js)


# ── 공통 조각 ───────────────────────────────────────────
def site_nav(root):
    groups = {}
    for hub, m in models.items():
        groups.setdefault(m["mfr"], []).append((m["model"], hub))
    order = [b for g in export_ui_groups() for b in g if b in groups]
    rows = "".join(
        f'<div class="nav-group"><strong>{esc(b)}</strong>' +
        "".join(f'<a href="{root}{url_path(h)}">{esc(mdl)}</a>' for mdl, h in groups[b]) + "</div>"
        for b in order)
    return (f'<nav class="site-nav" aria-label="차종별 규격 바로가기">'
            f'<h2>차종별 엔진오일·오일필터 규격 바로가기</h2>{rows}</nav>')


def export_ui_groups():
    return [["현대", "기아", "KGM", "르노코리아", "한국GM"], ["벤츠", "BMW", "아우디", "렉서스"]]


def page(root, title, desc, canon_rel, main_html, preload):
    canon = f"{SITE}/{url_path(canon_rel)}" if canon_rel else f"{SITE}/"
    verify = f'<meta name="naver-site-verification" content="{esc(NAVER)}">\n' if NAVER else ""
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canon}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{esc(BRAND)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{canon}">
<meta name="twitter:card" content="summary">
{verify}<link rel="stylesheet" href="{root}assets/style.css?v={V_CSS}">
</head>
<body>
{main_html}
<script>const PAGE_ROOT="{root}"; const PRELOAD_ID={preload};</script>
<script src="{root}assets/data.js"></script>
<script src="{root}assets/app.js?v={V_JS}"></script>
</body>
</html>
"""


# ── index ───────────────────────────────────────────────
index_main = pre + finder_html + RES + post_head + site_nav("") + post_footer
write("index.html", page("", f"{BRAND} — 내 차 엔진오일·오일필터 규격 찾기",
                         "차종 또는 차대번호로 내 차에 맞는 엔진오일 점도·용량과 오일필터 품번을 1분 안에 확인하세요. "
                         "현대·기아·제네시스·벤츠·BMW·아우디·렉서스·KGM·르노코리아·한국GM 지원.",
                         "", index_main, "null"))


# ── 차종(엔진)별 페이지 ─────────────────────────────────
def spec_desc(v):
    o = v["oil"]
    name = f"{v['mfr']} {v['model']} {v['gen']}"
    if o["visc"]:
        pn = oe_pn(v)
        d = (f"{name}({yr(v)}) {v['engine']} 엔진오일은 {o['visc']}, 주입량 {o['cap']}L, "
             f"표준 교환주기 {o['interval']:,}km입니다.")
        if pn:
            d += f" 순정 오일필터 품번은 {pn}."
        d += " 규격 확인 후 쿠팡에서 바로 비교해 보세요."
        return d
    return f"{name}({yr(v)}) {v['engine']} 엔진오일·오일필터 규격 정보를 정리하고 있어요."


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
    pns = "".join(f'<div class="spec-row"><dt>{esc(f["brand"])}</dt><dd>{esc(f["pn"])}</dd></div>' for f in v["filters"])
    trust = "취급설명서·순정부품몰에서 확인된 규격이에요." if o["verified"] else \
        "동일 엔진 계열에서 추정한 값이 포함되어 있어요. 정비 전 취급설명서로 최종 확인해 주세요."
    return f"""<section class="result-card" aria-label="차량 규격 정보">
<div class="result-head"><div class="result-headtxt"><h1 class="result-title">{esc(title)}</h1>
<div class="result-sub">{esc(v['engine'])} · {yr(v)}{f" · {v['cc']:,}cc" if v['cc'] else ""}</div></div></div>
<div class="result-body"><p class="seo-p">{esc(spec_desc(v))}</p>
<dl class="spec-list">{rows}{pns}</dl>
<p class="seo-p">{esc(trust)}</p></div></section>"""


for v in vehicles:
    root = "../"
    name = f"{v['mfr']} {v['model']} {v['gen']}"
    crumb = (f'<nav class="crumb" aria-label="현재 위치"><a href="{root}index.html">홈</a> › '
             f'<a href="{root}{url_path(v["hub"])}">{esc(v["mfr"])} {esc(v["model"])} 전체 규격</a> › '
             f'{esc(v["gen"])} {esc(v["engine"])}</nav>')
    middle = (crumb + f'<div id="result">{static_card(v)}</div>'
              + finder_html.replace(FINDER_START, FINDER_START.replace('class="card"', 'class="card" style="margin-top:16px"')))
    main = brand_sub(root).join(pre.split(BRAND_H1)) + middle + post_head + site_nav(root) + post_footer
    title = f"{name} {v['engine']} 엔진오일 규격·오일필터 품번 | {BRAND}"
    write(v["path"], page(root, title, spec_desc(v), v["path"], main, v["id"]))

# ── 모델 허브 페이지 ────────────────────────────────────
for hub, m in models.items():
    root = "../"
    rows = ""
    for v in m["items"]:
        o = v["oil"]
        pn = oe_pn(v)
        bits = [yr(v)] + ([o["visc"]] if o["visc"] else []) + ([f"오일필터 {pn}"] if pn else [])
        trim = f" · {v['trim']}" if v["trim"] != "기본" else ""
        rows += (f'<a class="engine-item" href="{root}{url_path(v["path"])}"><span>'
                 f'<span class="en">{esc(v["gen"])} · {esc(v["engine"])}{esc(trim)}</span><br>'
                 f'<span class="meta">{esc(" · ".join(bits))}</span></span>'
                 f'<span class="{fuel_cls(v["fuel"])}">{esc(v["fuel"])}</span></a>')
    full = f"{m['mfr']} {m['model']}"
    intro = (f"{full}의 세대·엔진별 엔진오일 점도, 주입량, 교환주기와 오일필터 품번을 한곳에 모았어요. "
             "내 차의 세대와 엔진을 선택하면 상세 규격과 쿠팡 상품을 볼 수 있어요.")
    card = f"""<section class="result-card" aria-label="{esc(full)} 규격 목록">
<div class="result-head"><div class="result-headtxt"><h1 class="result-title">{esc(full)} 엔진오일·오일필터 규격</h1>
<div class="result-sub">{len(m['items'])}개 세대·엔진 조합</div></div></div>
<div class="result-body"><p class="seo-p">{esc(intro)}</p><div class="engine-list">{rows}</div></div></section>"""
    crumb = f'<nav class="crumb" aria-label="현재 위치"><a href="{root}index.html">홈</a> › {esc(full)}</nav>'
    main = brand_sub(root).join(pre.split(BRAND_H1)) + crumb + card + \
        '<div id="result"></div>' + finder_html.replace(FINDER_START, FINDER_START.replace('class="card"', 'class="card" style="margin-top:16px"')) + \
        post_head + site_nav(root) + post_footer
    write(hub, page(root, f"{full} 엔진오일 규격·오일필터 품번 (전 세대) | {BRAND}", intro, hub, main, "null"))

# ── sitemap / robots / nojekyll ─────────────────────────
urls = [f"{SITE}/"] + [f"{SITE}/{url_path(h)}" for h in models] + [f"{SITE}/{url_path(v['path'])}" for v in vehicles]
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      "".join(f"  <url><loc>{esc(u)}</loc></url>\n" for u in urls) + "</urlset>\n")
write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
write(".nojekyll", "")

print(f"빌드 완료 → {OUT}")
print(f"  index 1 + 모델 허브 {len(models)} + 차종 {len(vehicles)} = {1 + len(models) + len(vehicles)}페이지 / sitemap URL {len(urls)}개")
print(f"  site-url: {SITE}")

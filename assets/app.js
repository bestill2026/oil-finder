const WMI = {
  "KMH":"현대","KM8":"현대","KMF":"현대",
  "KNA":"기아","KND":"기아","KNC":"기아","KNH":"기아",
  "KMT":"현대",
  "WDD":"벤츠","WDC":"벤츠","W1K":"벤츠","W1N":"벤츠","W1V":"벤츠",
  "WBA":"BMW","WBS":"BMW","WBY":"BMW","WBX":"BMW",
  "WAU":"아우디","WA1":"아우디",
  "JTH":"렉서스","JTJ":"렉서스","JTE":"렉서스",
  "KPT":"KGM","KPA":"KGM",
  "KNM":"르노코리아","VF1":"르노코리아",
  "KL1":"한국GM","KL4":"한국GM","KL7":"한국GM","KLY":"한국GM"
};
const YEAR_CODE = {A:2010,B:2011,C:2012,D:2013,E:2014,F:2015,G:2016,H:2017,J:2018,K:2019,L:2020,M:2021,N:2022,P:2023,R:2024,S:2025,T:2026,V:2027,W:2028,X:2029,Y:2030};

const $ = s => document.querySelector(s);
const ROOT = (typeof PAGE_ROOT !== "undefined") ? PAGE_ROOT : "";
const PRELOAD = (typeof PRELOAD_ID !== "undefined") ? PRELOAD_ID : null;
const PAGE = (typeof PAGE_KIND !== "undefined") ? PAGE_KIND : "index";

function showToast(msg){
  let t = document.getElementById("toast");
  if(!t){ t = document.createElement("div"); t.id = "toast"; t.className = "toast"; t.setAttribute("role","status"); document.body.appendChild(t); }
  t.textContent = msg; t.classList.add("show");
  clearTimeout(showToast._h); showToast._h = setTimeout(()=>t.classList.remove("show"), 2600);
}
async function copyText(text){
  try{ await navigator.clipboard.writeText(text); return true; }catch(e){}
  try{
    const ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select(); const ok = document.execCommand("copy"); ta.remove(); return ok;
  }catch(e){ return false; }
}
async function shareResult(v){
  const url = new URL(ROOT + v.path, location.href).href;
  const name = `${v.mfr} ${v.model} ${v.gen}`;
  const oe = v.filters.find(f=>f.brand.includes("OE")) || v.filters[0];
  const text = v.oil.visc
    ? `${name} ${v.engine} — 엔진오일 ${v.oil.visc}${v.oil.cap ? " "+v.oil.cap+"L" : ""}${oe ? " / 오일필터 "+oe.pn : ""}`
    : `${name} ${v.engine} 부품 규격`;
  const data = {title: `${name} 엔진오일·부품 규격 | 마이카핏`, text, url};
  track("share_click", {vehicle: name, method: navigator.share ? "native" : "copy"});
  if(navigator.share){
    try{ await navigator.share(data); return; }
    catch(e){ if(e && e.name === "AbortError") return; }
  }
  const ok = await copyText(url);
  showToast(ok ? "링크를 복사했어요. 카카오톡 등에 붙여넣어 보내세요." : "복사에 실패했어요. 주소창의 링크를 직접 복사해 주세요.");
}
let sel = {mfr:null, model:null, year:null, yearKnown:null, engine:null};
const STEPS = ["mfr","model","year","engine"];

function scrollToCard(){
  document.getElementById("finder-card").scrollIntoView({behavior:"smooth", block:"start"});
}
function goStep(step){
  track("view_step_" + step);
  STEPS.forEach(s=>{
    const el = document.getElementById("step-"+s);
    if(el) el.classList.toggle("hidden", s!==step);
  });
  renderSummary();
  $("#result").innerHTML = "";
  scrollToCard();
}
function resetFrom(step){
  const i = STEPS.indexOf(step);
  if(i<=0){ sel.mfr=null; }
  if(i<=1){ sel.model=null; }
  if(i<=2){ sel.year=null; sel.yearKnown=null; }
  sel.engine=null;
}
function renderSummary(){
  const chips = [];
  if(sel.mfr)   chips.push({step:"mfr",   label:sel.mfr});
  if(sel.model) chips.push({step:"model", label:sel.model});
  if(sel.yearKnown!==null) chips.push({step:"year", label: sel.year ? sel.year+"년식" : "연식 모름"});
  if(sel.engine) chips.push({step:"engine", label:sel.engine});
  const bar = $("#sum-bar");
  bar.classList.toggle("hidden", chips.length===0);
  bar.innerHTML = chips.map(c=>
    `<button class="sum-chip" data-step="${c.step}">${c.label} <span class="edit">수정</span></button>`).join("")
    + (chips.length ? '<button class="sum-restart" id="sum-restart" title="처음부터 다시 검색">&#8634; 다시 검색</button>' : "");
  bar.querySelectorAll(".sum-chip").forEach(b=>{
    b.addEventListener("click", ()=>{
      const step = b.dataset.step;
      resetFrom(step);
      if(step==="mfr"){ goStep("mfr"); }
      else if(step==="model"){ renderModels(); goStep("model"); }
      else if(step==="year"){ renderYearStep(); goStep("year"); }
      else { renderEngines(sel.year, sel.yearKnown===false); goStep("engine"); }
    });
  });
}

const MFR_GROUPS = [
  {label:"국산", brands:["현대","기아","KGM","르노코리아","한국GM"]},
  {label:"수입", brands:["벤츠","BMW","아우디","렉서스"]}
];
function renderMfrs(){
  const avail = new Set(DATA.map(v=>v.mfr));
  $("#mfr-choices").innerHTML = MFR_GROUPS.map(g=>{
    const brands = g.brands.filter(b=>avail.has(b));
    if(!brands.length) return "";
    return `<div class="group-block"><div class="gen-head">${g.label}</div>
      <div class="group-chips">${brands.map(m=>
        `<button class="chip" aria-pressed="false" data-mfr="${m}">${m}</button>`).join("")}</div></div>`;
  }).join("");
  $("#mfr-choices").querySelectorAll(".chip").forEach(b=>{
    b.addEventListener("click", ()=>{
      resetFrom("mfr");
      sel.mfr = b.dataset.mfr;
      track("select_maker", {maker: sel.mfr});
      $("#mfr-choices").querySelectorAll(".chip").forEach(x=>x.setAttribute("aria-pressed", x===b));
      renderModels();
      goStep("model");
    });
  });
}
const CAT_ORDER = ["세단","SUV","소형차","미니밴"];
function renderModels(){
  const list = DATA.filter(v=>v.mfr===sel.mfr);
  const byCat = {};
  for(const v of list){
    const c = v.cat || "기타";
    (byCat[c] = byCat[c] || new Set()).add(v.model);
  }
  $("#model-choices").innerHTML = CAT_ORDER.filter(c=>byCat[c]).map(c=>
    `<div class="group-block"><div class="gen-head">${c}</div>
      <div class="group-chips">${[...byCat[c]].map(m=>
        `<button class="chip" aria-pressed="false" data-model="${m}">${m}</button>`).join("")}</div></div>`
  ).join("");
  $("#model-choices").querySelectorAll(".chip").forEach(b=>{
    b.addEventListener("click", ()=>{
      resetFrom("model");
      sel.model = b.dataset.model;
      track("select_model", {maker: sel.mfr, model: sel.model});
      $("#model-choices").querySelectorAll(".chip").forEach(x=>x.setAttribute("aria-pressed", x===b));
      renderYearStep();
      goStep("year");
    });
  });
}
function renderYearStep(){
  const nowY = new Date().getFullYear();
  const selEl = $("#year-select");
  selEl.innerHTML = '<option value="">몇 년식인가요?</option>' +
    Array.from({length:nowY-2000+1},(_,i)=>nowY-i)
      .map(y=>`<option value="${y}">${y}년식</option>`).join("");
  selEl.value = "";
  selEl.onchange = ()=>{
    if(!selEl.value) return;
    sel.year = +selEl.value; sel.yearKnown = true;
    track("select_year", {year: sel.year});
    renderEngines(sel.year);
    goStep("engine");
  };
  $("#year-unknown").onclick = ()=>{
    sel.year = null; sel.yearKnown = false;
    track("select_year_unknown", {maker: sel.mfr, model: sel.model});
    renderEngines(null, true);
    goStep("engine");
  };
}
function fuelClass(f){ return f==="하이브리드" ? "fuel hev" : (f==="디젤" ? "fuel dsl" : "fuel"); }
function engineRow(v){
  const yr = v.ye ? `${v.ys}–${v.ye}` : `${v.ys}–현재`;
  const trim = v.trim && v.trim !== "기본" ? ` · ${v.trim}` : "";
  return `<button class="engine-item" data-id="${v.id}">
    <span><span class="en">${v.engine}${trim}</span><br>
    <span class="meta">${v.gen} · ${yr}${v.cc ? " · "+v.cc.toLocaleString()+"cc" : ""}</span></span>
    <span class="${fuelClass(v.fuel)}">${v.fuel}</span>
  </button>`;
}
function bindEngineList(container, fromVin){
  container.querySelectorAll(".engine-item").forEach(b=>{
    b.addEventListener("click", ()=>{
      const v = DATA.find(x=>x.id===+b.dataset.id);
      if(!fromVin){
        sel.engine = v.engine + (v.trim && v.trim!=="기본" ? " · "+v.trim : "");
        STEPS.forEach(s=>document.getElementById("step-"+s).classList.add("hidden"));
        renderSummary();
      }
      showResult(v.id);
    });
  });
}
const NUDGE = (id)=>`<div class="vin-nudge" role="note">
  <span>조금 더 정확하게 확인하려면 <strong>차대번호</strong>로 조회해 보세요. 자동차등록증이나 운전석 쪽 앞유리 하단에서 확인할 수 있어요.</span>
  <button class="go" id="${id}">차대번호로 찾기 →</button></div>`;
function bindNudge(id){
  const el = document.getElementById(id);
  if(el) el.addEventListener("click", ()=>{ switchTab("vin"); $("#vin-input").focus(); });
}
function renderEngines(year, showVinNudge){
  let list = DATA.filter(v=>v.mfr===sel.mfr && v.model===sel.model);
  if(year) list = list.filter(v=>v.ys<=year && (v.ye===null || v.ye>=year));
  if(!list.length){
    track("no_data", {maker: sel.mfr, model: sel.model, year: year || 0});
    $("#engine-list").innerHTML = `<p class="hint">${year}년식 ${sel.model} 데이터는 아직 준비 중이에요. 요약 바의 연식을 눌러 "잘 모르겠어요"로 전체 세대를 보거나, 취급설명서를 확인해 주세요.</p>` + NUDGE("go-vin-empty");
    bindNudge("go-vin-empty");
    return;
  }
  const gens = [...new Set(list.map(v=>v.gen))];
  let out = "";
  for(const g of gens){
    const sub = list.filter(v=>v.gen===g);
    const yr = sub[0].ye ? `${Math.min(...sub.map(v=>v.ys))}–${Math.max(...sub.map(v=>v.ye??0))}` : `${Math.min(...sub.map(v=>v.ys))}–현재`;
    if(gens.length>1) out += `<div class="gen-head">${g} 세대 (${yr})</div>`;
    out += sub.map(engineRow).join("");
  }
  $("#engine-list").innerHTML = (showVinNudge ? NUDGE("go-vin") : "") + out;
  bindEngineList($("#engine-list"));
  if(showVinNudge) bindNudge("go-vin");
}

function decodeVIN(){
  const raw = $("#vin-input").value.trim().toUpperCase().replace(/\s/g,"");
  const out = $("#vin-result");
  $("#result").innerHTML = "";
  if(raw.length !== 17){ out.innerHTML = `<div class="info-box red">차대번호는 17자리여야 해요. (현재 ${raw.length}자리)</div>`; return; }
  if(/[IOQ]/.test(raw)){ out.innerHTML = `<div class="info-box red">차대번호에는 I·O·Q가 쓰이지 않아요. 숫자 1·0과 혼동하지 않았는지 확인해 주세요.</div>`; return; }
  const mfr = WMI[raw.slice(0,3)] || null;
  const year = YEAR_CODE[raw[9]] || null;
  if(!mfr){
    track("vin_decode", {ok: 0});
    out.innerHTML = `<div class="info-box blue">제조사 코드 <strong>${raw.slice(0,3)}</strong>는 아직 등록되지 않았어요. "차종으로 찾기"에서 직접 선택해 주세요.</div>`;
    return;
  }
  let cands = DATA.filter(v => v.mfr === mfr);
  if(year) cands = cands.filter(v => v.ys <= year && (v.ye === null || v.ye >= year));
  out.innerHTML = `
    <div class="info-box blue">해석 결과 — 제조사 <strong>${mfr}</strong>${year ? ` · 연식 <strong>${year}년형</strong>` : " · 연식 코드 미확인"}<br>
    ${cands.length ? "아래 후보 중 내 차를 선택하면 규격을 보여드려요." : "해당 연식의 차량 데이터가 아직 없어요."}</div>
    ${cands.length ? `<div class="engine-list" style="margin-top:12px">${cands.map(v=>{
      const row = engineRow(v);
      return row.replace('<span class="en">', `<span class="en">${v.model} · `);
    }).join("")}</div>` : ""}`;
  track("vin_decode", {ok: 1, candidates: cands.length});
  bindEngineList(out, true);
}
$("#vin-btn").addEventListener("click", decodeVIN);
$("#vin-input").addEventListener("keydown", e=>{ if(e.key==="Enter") decodeVIN(); });

function stripHTML(items, searchUrl){
  if(!items || !items.length){
    return `<a class="more-link" href="${searchUrl}" target="_blank" rel="noopener">쿠팡 전체 검색결과 보기 →</a>`;
  }
  return `<div class="prod-strip" role="list" aria-label="쿠팡 상품 목록">
    ${items.map(p=>`<a class="prod-card" role="listitem" href="${p.url}" target="_blank" rel="noopener">
      <span class="prod-thumb">OIL</span>
      <span class="prod-name">${p.name}</span>
      <span class="prod-price">${p.price ? p.price.toLocaleString()+'<span class="won">원</span>' : ""}</span>
      ${p.rocket ? '<span class="prod-delivery">🚀 로켓배송</span>' : ""}
    </a>`).join("")}
    <a class="prod-card more-card" href="${searchUrl}" target="_blank" rel="noopener">
      <span class="more-arrow">→</span>
      <span class="more-text">전체 검색결과<br>보기</span>
    </a>
  </div>
  <p class="prod-note">가격·상품 정보는 ${CACHE_DATE} 기준이며 실제와 다를 수 있어요.${items.some(p=>!p.manual) ? " (일부 예시 데이터)" : ""}</p>`;
}
function productStrip(keyword){
  return stripHTML(PRODUCT_CACHE[keyword],
    "https://www.coupang.com/np/search?q=" + encodeURIComponent(keyword));
}

// ── 오일필터: 브랜드 선택 → 상품 리스트 연동 ──
let resultVehicle = null;
let selectedPn = null;   // null = 전체
function renderFilterProducts(){
  const v = resultVehicle;
  if(!v) return;
  let items, searchPn;
  if(selectedPn){
    items = PRODUCT_CACHE[selectedPn + " 오일필터"] || [];
    searchPn = selectedPn;
  } else {
    items = v.filters.flatMap(f => PRODUCT_CACHE[f.pn + " 오일필터"] || []);
    const oe = v.filters.find(f=>f.brand.includes("OE"));
    searchPn = oe ? oe.pn : (v.filters[0] ? v.filters[0].pn : "오일필터");
  }
  const area = document.getElementById("filter-strip-area");
  if(area) area.innerHTML = stripHTML(items,
    "https://www.coupang.com/np/search?q=" + encodeURIComponent(searchPn + " 오일필터"));
}
function bindPnChips(){
  document.querySelectorAll(".pn-item").forEach(b=>{
    b.addEventListener("click", ()=>{
      const pn = b.dataset.pn;
      selectedPn = (selectedPn === pn) ? null : pn;   // 재클릭 시 전체로 토글
      document.querySelectorAll(".pn-item").forEach(x=>
        x.setAttribute("aria-pressed", x.dataset.pn === selectedPn));
      renderFilterProducts();
    });
  });
}

// ── 부품 섹션 (에어컨필터·와이퍼 — 동급 카드) + 부품 네비 ──
let extraSel = {};   // {부품종류: 선택 키}
function extraSectionHTML(v, tp){
  const items = (v.extras || {})[tp] || [];
  if(!items.length) return "";
  const anyEst = items.some(i=>!i.v);
  return `<div class="spec-section" id="sec-${tp}">
        <div class="sec-title">${tp}</div>
        <div id="extra-body-${tp}"></div>
        ${anyEst ? '<div class="est-caption">추정 규격 — 장착 전 확인해 주세요</div>' : ""}
      </div>`;
}
function renderExtraBody(tp){
  const area = document.getElementById("extra-body-" + tp);
  if(!area) return;
  const items = resultVehicle.extras[tp] || [];
  if(tp === "와이퍼"){
    const cur = items.find(i=>i.label === extraSel[tp]) || items[0];
    const d = items.find(i=>i.label==="운전석"), p = items.find(i=>i.label==="조수석");
    const hero = d && p ? `${parseInt(d.pn)} / ${parseInt(p.pn)} mm` : cur.pn;
    area.innerHTML = `
      <div class="visc-line"><span class="visc-value">${hero}</span>
        <span class="visc-badge">규격 사이즈</span></div>
      <div class="pn-list">
        ${items.map(i=>`<button class="pn-item" aria-pressed="${i===cur}" data-key="${i.label}">
          <span class="pn-brand">${i.label}</span><span class="pn-num">${i.pn}</span></button>`).join("")}
      </div>
      ${stripHTML(PRODUCT_CACHE[cur.pn+" 와이퍼"],
        "https://www.coupang.com/np/search?q="+encodeURIComponent(cur.pn+" 와이퍼"))}`;
  } else {
    const oe = items.find(i=>(i.brand||"").includes("OE")) || items[0];
    const cur = items.find(i=>i.pn === extraSel[tp]) || null;
    const strip = cur ? (PRODUCT_CACHE[cur.pn+" "+tp] || [])
                      : items.flatMap(i=>PRODUCT_CACHE[i.pn+" "+tp] || []);
    const searchPn = cur ? cur.pn : oe.pn;
    area.innerHTML = `
      <div class="visc-line"><span class="visc-value">${oe.pn}</span>
        ${(oe.brand||"").includes("OE") ? '<span class="visc-badge">순정(OE) 품번</span>' : ""}</div>
      <div class="pn-list">
        ${items.map(i=>`<button class="pn-item" aria-pressed="${!!cur && i.pn===cur.pn}" data-key="${i.pn}">
          <span class="pn-brand">${i.brand ?? ""}</span><span class="pn-num">${i.pn}</span></button>`).join("")}
      </div>
      ${stripHTML(strip,
        "https://www.coupang.com/np/search?q="+encodeURIComponent(searchPn+" "+tp))}`;
  }
  area.querySelectorAll(".pn-item").forEach(b=>b.addEventListener("click", ()=>{
    extraSel[tp] = (tp !== "와이퍼" && extraSel[tp] === b.dataset.key) ? null : b.dataset.key;
    renderExtraBody(tp);
  }));
}
function partNavHTML(v){
  const parts = [["all","전체"], ["oil","엔진오일"], ["filter","오일필터"]];
  for(const tp of ["에어컨필터","와이퍼"])
    if((v.extras || {})[tp]) parts.push([tp, tp]);
  return `<nav class="part-nav" id="part-nav" aria-label="부품 바로가기">
    ${parts.map(([k,l],i)=>`<button class="chip" aria-pressed="${i===0}" data-target="${k}">${l}</button>`).join("")}
  </nav>`;
}
function bindPartNav(){
  document.querySelectorAll("#part-nav .chip").forEach(b=>b.addEventListener("click", ()=>{
    document.querySelectorAll("#part-nav .chip").forEach(x=>
      x.setAttribute("aria-pressed", x === b));
    const k = b.dataset.target;
    track("nav_chip", {target: k});
    const el = k === "all" ? document.querySelector(".result-card")
                           : document.getElementById("sec-" + k);
    if(el) el.scrollIntoView({behavior:"smooth", block:"start"});
  }));
}
function resetAll(){ track("restart"); location.href = ROOT ? new URL(ROOT, location.href).href : location.pathname; }
document.addEventListener("click", e => {
  if(e.target.closest("#sum-restart")) resetAll();
  if(e.target.closest("#brand-home")){ e.preventDefault(); resetAll(); }
});

function showResult(id, opts){
  opts = opts || {};
  const v = DATA.find(x=>x.id===id);
  const o = v.oil;
  const yr = v.ye ? `${v.ys}–${v.ye}` : `${v.ys}–현재`;
  const grades = [o.api ? "API "+o.api : null, o.ilsac ? "ILSAC "+o.ilsac : null].filter(Boolean).join(" · ");
  const specRows = o.visc ? `
    <div class="spec-row"><dt>오일 종류</dt><dd>${o.type ?? "—"}</dd></div>
    ${grades ? `<div class="spec-row"><dt>품질 등급</dt><dd>${grades}</dd></div>` : ""}
    <div class="spec-row"><dt>주입량 (필터 포함)</dt><dd>${o.cap} L</dd></div>
    <div class="spec-row"><dt>표준 교환주기</dt><dd>${o.interval.toLocaleString()} km</dd></div>
    <div class="spec-row"><dt>가혹조건 주기</dt><dd>${o.severe.toLocaleString()} km</dd></div>`
    : `<div class="spec-row"><dt>엔진오일 스펙</dt><dd>데이터 준비 중</dd></div>`;
  const oe = v.filters.find(f=>f.brand.includes("OE"));

  $("#result").innerHTML = `
  <section class="result-card" aria-label="차량 규격 정보">
    <div class="result-head">
      <div class="result-headtxt">
        <${PRELOAD!==null ? "h1" : "div"} class="result-title">${v.mfr} ${v.model} ${v.gen}${v.trim!=="기본" ? " · "+v.trim : ""}</${PRELOAD!==null ? "h1" : "div"}>
        <div class="result-sub">${v.engine} · ${yr}${v.cc ? " · "+v.cc.toLocaleString()+"cc" : ""}</div>
      </div>
      ${v.path ? '<button class="share-btn" id="share-btn" type="button" aria-label="이 결과 공유하기"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></svg>공유하기</button>' : ""}
    </div>
    <div class="result-body">
      ${partNavHTML(v)}
      <div class="spec-section" id="sec-oil">
        <div class="sec-title">엔진오일</div>
        <div class="visc-line">
          <span class="visc-value">${o.visc ?? "N/A"}</span>
          ${o.visc ? '<span class="visc-badge">제조사 권장 점도</span>' : ""}
        </div>
        <dl class="spec-list">${specRows}</dl>
        ${o.visc ? productStrip(o.visc + " 합성 엔진오일") : ""}
      </div>

      <div class="section-divider"></div>

      <div class="spec-section" id="sec-filter">
        <div class="sec-title">오일필터</div>
        <div class="visc-line">
          <span class="visc-value">${oe ? oe.pn : (v.filters[0] ? v.filters[0].pn : "확인 필요")}</span>
          ${oe ? '<span class="visc-badge">순정(OE) 품번</span>' : ""}
        </div>
        <div class="pn-list">
          ${v.filters.length ? v.filters.map(f=>`<button class="pn-item" aria-pressed="false" data-pn="${f.pn}">
            <span class="pn-brand">${f.brand}</span>
            <span class="pn-num">${f.pn}</span></button>`).join("")
          : '<p class="hint">필터 품번 데이터 준비 중 — 정비소 또는 취급설명서를 확인해 주세요.</p>'}
        </div>
        <div id="filter-strip-area"></div>
      </div>
      ${extraSectionHTML(v, "에어컨필터")}
      ${extraSectionHTML(v, "와이퍼")}

      <div class="trust ${o.verified ? "v":"e"}">
        <span class="badge">${o.verified ? "검증됨":"추정치"}</span>
        <span>${o.verified
          ? "취급설명서·순정부품몰에서 확인된 규격이에요."
          : "동일 엔진 계열에서 추정한 값이 포함되어 있어요. 정비 전 취급설명서로 최종 확인해 주세요."}</span>
      </div>
    </div>
  </section>`;
  track("view_result", {maker: v.mfr, model: v.model, gen: v.gen || "",
    engine: v.engine, fuel: v.fuel, oil_verified: v.oil.verified ? 1 : 0});
  resultVehicle = v;
  const sb = document.getElementById("share-btn");
  if(sb) sb.addEventListener("click", ()=>shareResult(v));
  selectedPn = null;
  extraSel = {};
  bindPnChips();
  renderFilterProducts();
  Object.keys(v.extras || {}).forEach(tp => renderExtraBody(tp));
  bindPartNav();
  if(!opts.noScroll) $("#result").scrollIntoView({behavior:"smooth", block:"start"});
}

renderMfrs();
if(PRELOAD !== null && DATA.some(x=>x.id===PRELOAD)) showResult(PRELOAD, {noScroll:true});

// ── 쿠팡 아웃바운드 클릭 (위임 리스너) ──
document.addEventListener("click", e => {
  const a = e.target.closest('a[href*="coupang.com"]');
  if(a) track("click_coupang", {
    vehicle: resultVehicle ? resultVehicle.mfr + " " + resultVehicle.model + " " + (resultVehicle.gen||"") : "",
    text: (a.textContent || "").trim().slice(0, 40)
  });
});
if(PAGE === "index") track("view_step_maker");

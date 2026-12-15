# CLAUDE.md — 마이카핏(MyCarFit) 프로젝트 인수인계서

> 이 문서는 레포 루트에 위치하며 Claude Code가 자동으로 읽는다.
> 이전 단계(claude.ai 대화)에서 서비스 기획→개발→배포→데이터 검증 v16까지 완료된 상태를 승계한다.
> **작업 전 반드시 §8 작업 규칙을 숙지할 것.**

---

## 1. 서비스 정체성

- **마이카핏**: 차종(위저드) 또는 차대번호(VIN)로 차를 특정하면 **엔진오일 규격·오일필터·에어컨필터·와이퍼**의 정확한 품번/사이즈를 알려주고 쿠팡 구매로 연결하는 웹 서비스
- 배포: **https://bestill2026.github.io/oil-finder/** (GitHub Pages, main 브랜치 루트)
- 수익 모델: 쿠팡 파트너스 어필리에이트 (현재 가입 완료·**최종승인 대기** — 누적 매출 15만 원 필요)
- 핵심 가치: ① 핏(정확한 규격 매칭) ② 신뢰(검증됨/추정치 투명 표시) ③ 쉬움(3~4탭)
- 슬로건: "내 차에 딱 맞는 부품정보 찾기"
- 브랜드: Emerald Green `#00C389` / Deep Navy `#102A43` / Light Gray `#F4F7FA`, 서체 Pretendard(국문)·Montserrat(로고 영문). 로고 = 차 루프라인+그린 체크+MYCARFIT (헤더에 base64 임베드, 파비콘 동일 계열)

## 2. 아키텍처 (가장 중요)

```
data/car_oil.db (SQLite, 유일한 진실의 원본)
   │  scripts/coupang_batch.py  ← 쿠팡 상품 캐시 갱신 (product_cache 테이블)
   ▼
scripts/export_ui.py  ← DB 전체를 JSON으로 추출해 template.html의
   │                     __DATA__/__CACHE__/__CACHE_DATE__ 에 주입
   ▼
index.html (레포 루트, 빌드 산출물)  →  GitHub Pages가 그대로 서빙
```

**철칙:**
1. **DB는 `data/car_oil.db` 한 곳뿐이다.** 모든 스크립트가 `../data/car_oil.db`(스크립트 위치 기준)를 읽는다. scripts/에 DB 사본을 만들지 말 것 (과거 이중 보관 사고 이력 있음).
2. **index.html은 직접 수정 금지** — 빌드 산출물이다. UI 수정은 `scripts/template.html`에, 데이터 수정은 DB에 한 뒤 재빌드한다.
3. **DB나 템플릿을 바꿨으면 반드시 재빌드**해서 index.html을 함께 커밋한다. DB만 커밋하면 사이트에 반영되지 않는다 (실제 사고 이력 있음).
4. **빌드 순서**: DB 변경 → `coupang_batch.py --dry-run`(캐시 키워드 동기화) → `export_ui.py` → 커밋. 배치를 빼먹으면 새 품번의 상품 캐시가 누락된다 (사고 이력 있음).

**재빌드 명령** (레포 루트에서):
```bash
python3 scripts/coupang_batch.py --dry-run          # API 승인 전 목업 모드
python3 scripts/export_ui.py --template template.html --out ../index.html
# (인자 경로는 scripts/ 기준으로 해석됨 — 결과는 레포 루트 index.html)
```

## 3. 레포 구조

```
oil-finder/
├── CLAUDE.md                   # 이 문서
├── index.html                  # 빌드 산출물 (직접 수정 금지)
├── .github/workflows/daily-build.yml  # 매일 KST 03:00 자동 빌드 (§7 참조, 설치 대기 중일 수 있음)
├── data/
│   ├── car_oil.db              # ★ 유일한 DB
│   ├── schema.sql              # 현행 스키마 덤프
│   ├── migrate_parts_v1.sql    # oil_filters→parts 통합 마이그레이션 (완료됨)
│   └── verify_updates_v1~16.sql # 검증 원장 (불변 이력 — 수정 금지, 새 라운드는 v17+)
└── scripts/
    ├── template.html           # UI 원본 (__DATA__ 플레이스홀더)
    ├── export_ui.py            # 빌드 스크립트
    ├── coupang_batch.py        # 쿠팡 캐시 배치 (--dry-run 지원, HMAC 인증 구현됨)
    ├── add_manual_product.py   # 상품 URL 수동 등록 (manual=1 행은 배치가 보존)
    ├── generate_seed_v3.py     # 초기 차량/오일/필터 시드 원장
    ├── seed_parts_v1.py        # 에어컨필터·와이퍼 시드 원장 (국산)
    └── seed_parts_v2.py        # 〃 (수입 + KGM·르노·한국GM)
```

## 4. DB 스키마 & 현황 (2026-08-12 기준)

**테이블**: `manufacturers`(9사, 제네시스는 현대에 병합) / `vehicles`(**172대**: model·generation·연식범위·engine_code·fuel_type·body_type·trim_note) / `engine_oil_specs`(점도·등급·용량·주기·source·notes) / `parts`(범용 부품: part_type·label·brand·part_number·verified) / `product_cache`(키워드별 쿠팡 상품, manual 플래그) / `vehicle_aliases`(VIN 해석용)

**parts 설계 원칙**: 차량 중심 2축 = `engine_oil_specs`(유체 규격) + `parts`(모든 부품 품번). 새 부품 종류(배터리·전구 등)는 part_type 값 추가만으로 확장 — UI 칩·배치 키워드 자동 생성됨. 와이퍼는 label(운전석/조수석)에 위치, part_number에 사이즈('650mm').

**verified 판정**: parts.verified=1 / 오일은 `source LIKE '%verified%'` 문자열 포함 여부로 UI 배지 결정.

| 데이터 | 현황 |
|---|---|
| 차량 | 172대 (PHEV 9종 포함: E300e·330e·530e·X5 45e·GLC300e·C350e·니로/K5/쏘나타 플러그인) |
| 엔진오일 | verified 84/172 (49%) — 볼륨 세대 주력 트림은 커버됨 |
| 오일필터 | 159건 (v122, 77%) |
| 에어컨필터 | 189건 (v153, 81%) — 국산 100% 커버 |
| 와이퍼 | 344건 (v188, 55%) — 운전석/조수석만 (후방은 §9 참조) |
| 상품 캐시 | 키워드 81개, 수동 등록 1건 |

## 5. 데이터 방법론 (검증 체계 — 이 프로젝트의 심장)

**근거 위계** (높은 순): 제조사 취급설명서 원문(ownersmanual.hyundai.com 등 온라인판 접근 가능) > 모비스 공식몰(파츠로·헬로우카·현기스토어)·MANN 공식몰(mfilter.kr = 수입차의 한국판 카탈로그) > 다나와 순정품 적용차종 > 정비 커뮤니티 조견표(카쎈닷컴) > 오일 세트 상품명 > 오너 매뉴얼 인용(커뮤니티) > **해외 크로스레퍼런스(호환 목록이지 OE 아님 — v=0만 허용, '코나 D1000 오판' 교훈)**

**판정 규칙**:
1. 틀린 답 < 없는 답: 근거 없으면 verified 금지, 심하면 행 삭제(UI가 칩을 자동 숨김)
2. 동일 파워트레인 대조: 같은 엔진 코드 = 같은 오일 용량/필터 (예: R2.0 디젤 이상값 7.5L로 판정)
3. 세트 정합: |오일세트 리터 − 주입량| ≤ 1.0L이면 verified (세트는 예비 1통 포함 관행)
4. 매뉴얼 > 조견표 > 블로그 상충 시 상위 근거 채택 (예: 아반떼 MD 3.3L)
5. **삭제 이력이 있는 행에는 UPDATE가 아니라 INSERT** (UPDATE는 조용히 no-op — 싼타페 TM 버그 이력)

**원장 시스템**: 모든 데이터 변경은 `data/verify_updates_vN.sql`로 기록 (근거·판정·미처리 사유 주석 포함). 다음 라운드는 **v17부터**. 시드성 대량 추가는 seed_parts_vN.py.

**검증 이력 요약**: v1~2 수입 오일필터 / v3 에어컨필터 3계층 교정(L1100·D1000·개별)+와이퍼 다나와 전수 / v4~5 품번 수집(국산 100% 달성) / v6~7 수입 와이퍼·필터 / v8 후방 와이퍼 구조 교정(전량 삭제 — '전용 블레이드'라 사이즈 판매 부적합) / v9~10 오일 용량(카쎈 조견표+매뉴얼) / v11 MANN 카탈로그(아우디 완성) / v12~13 오일 세트 대조 / v14~16 PHEV 트림 추가(동일 파워트레인 승계 패턴)

**확정 품번 지도(요약)** — 상세는 DB가 원본:
- 현대·기아 에어컨필터: 97133-**L1100/L1000**(2019+ 3세대: CN7·DN8·DL3·MQ4·TM더뉴·NX4), **N9000**(신형 소형SUV 활성탄: NX4·NQ5·SX2·니로SG2), **D3000/D3100**(투싼TL·스포티지QL), **F2100/F2200**(아반떼AD·코나OS·벨로스터·K3BD), **C1000/G8000/G8AA0**(LF·JF·IG·YG·TM전기), **3SAA0**(HG·DM·TF·VG·YF), 07010(경차), 개별(KA4=R0100, LX2=S8100, YP=A9000, XM=2F010, CK=J5000, RG3=T6500, LX3=AR000)
- 수입: 벤츠 **내부/외부 이중**(W205/W213/X253=CUK 26023+CU 25002, GLE=CUK 26032+CU 19014, W222=CUK 27021-2, W223=CUK 25034-2) / BMW(F30=64119237555, F10=64119163329, G20·G01=64119382886/CUK 30007, G30·G05·G11=CUK 23014-2) / 아우디(MLB Evo 공용=8W0819439/CUK 31003, B8=CUK 2450, A3=CUK 26009) / 렉서스=87139-30040(est)

## 6. UI 구조 (scripts/template.html)

- **위저드**: 제조사→모델→연식(잘 모르겠어요 지원)→엔진·트림 / VIN 탭(차대번호 해석). `goStep(step)`이 전환 관문. 상단 sticky 요약칩(선택 이력+수정) + 우측 **↺ 다시 검색**(=resetAll=새로고침), 헤더 로고 클릭도 동일
- **결과 화면 (v2 카드 레이아웃)**: 차종 헤더 카드 → **부품 네비 칩** [전체|엔진오일|오일필터|에어컨필터|와이퍼] (클릭=해당 섹션 앵커 스크롤, 데이터 없는 부품 칩 자동 숨김) → 섹션별 독립 카드(흰 배경+테두리, `#sec-oil` `#sec-filter` `#sec-에어컨필터` `#sec-와이퍼`)
- 각 섹션: 히어로 규격 + 브랜드/위치 칩(`pn-item`, 선택 시 상품 스트립 필터) + 쿠팡 상품 스트립(`stripHTML`) + 추정치면 오렌지 캡션. 와이퍼는 위치 칩(운전석 기본), 에어컨필터는 OE 우선 표시(순정/MANN/활성탄 다중 칩 가능)
- 검증 배지: verified→그린 / 추정치→오렌지 (신뢰 투명성이 브랜드 핵심 — 절대 제거하지 말 것)
- extras 렌더: `extraSectionHTML(v,tp)` + `renderExtraBody(tp)` + `extraSel` 상태, 네비는 `partNavHTML/bindPartNav`

## 7. 계측 (GA4) — 활성 상태

- 측정 ID: **G-1CGZWTQ65H** (template.html 상단 `GA_ID`) — 계정은 다계정 구조로 확장 가능(계정>속성>스트림), 도메인 변경 시에도 ID 유지=데이터 연속
- 이벤트 스키마: 퍼널 `view_step_maker→select_maker→view_step_model→select_model→view_step_year→select_year→view_step_engine→select_engine→view_result→click_coupang` / 운영 `no_data`(**미보유 차종 자동 수집 — 데이터 라운드 우선순위의 원천**), `view_result`(차종+oil_verified), `click_coupang`(수익 근사), `nav_chip`, `select_year_unknown`, `vin_decode`, `restart`
- 분석: GA4 탐색>유입경로(단계 이탈률), 보고서>참여도>이벤트(no_data 파라미터)

## 8. 작업 규칙 (Claude Code가 지킬 것)

1. **데이터 변경 = 원장 필수**: DB를 고치면 반드시 `data/verify_updates_vN.sql`(v17+)에 근거 주석과 함께 기록. 근거 없는 verified 승격 금지
2. **재빌드 의무**: DB/템플릿 변경 → §2 빌드 순서 실행 → index.html 포함 커밋
3. **검증 배지 정책 보존**: est 데이터에 verified 표시하는 코드 변경 금지
4. **파트너스 규정**: 자가 구매 금지, 대가성 문구(푸터) 유지, 등록 채널 외 활동 금지
5. **커밋 컨벤션**: `data: 검증 라운드 v17 (내용)` / `ui: ...` / `build: ...` / `ops: ...`
6. **배포 확인 시 캐시 주의**: Pages는 max-age=600 — 확인은 강력 새로고침 또는 `?v=`
7. 큰 결정(스키마 변경, 새 부품 종류, 과금 서비스 도입)은 사용자에게 먼저 제안·승인

## 9. 대기 중 트리거 & 백로그

**⏳ 트리거 대기 (조건 충족 시 실행):**
- **쿠팡 API 승인 시**: ① `.github/workflows/daily-build.yml` 설치 확인(레포에 없으면 작업 산출물에 있음 — cron KST 03:00, 키 없으면 자동 스킵 설계) ② Settings>Secrets에 `COUPANG_ACCESS_KEY`/`COUPANG_SECRET_KEY` 등록 ③ 수동 Run workflow로 첫 실행 확인 → 이후 매일 자동 갱신 + `--dry-run` 시대 종료
- **파트너스 최종승인(매출 15만)**: 정산 계좌·지급 확인, Open API 활성화
- **도메인 이전 시**: 파트너스 활동 채널 URL 수정(중요) → Pages 커스텀 도메인+DNS → GA 스트림 URL 수정(데이터는 자동 연속) → (SEO 시작했다면) 서치콘솔 주소 변경

**📋 백로그 (우선순위순):**
1. **성장 트랙** ← 다음 단계: 커뮤니티(보배드림·클리앙 등)/카페 홍보 전략, 차종별 SEO 랜딩(DB에서 정적 페이지 자동 생성 — 172대×부품), 콘텐츠(예: "PHEV 엔진오일 교환주기" — PHEV 커버리지가 차별점)
2. 수요 기반 검증: GA `no_data`·`view_result` 상위 차종부터 잔여 est 검증 (오일 88건, 수입 와이퍼 다수, 미확보 3세대: 아우디 C7·벤츠 W214·BMW G60)
3. 오너 피드백 버튼("이 정보가 정확했나요 👍/👎") — 크라우드 검증 루프
4. 후방 와이퍼 재도입: 차종 전용 일체형이라 `{모델명} 리어와이퍼` 키워드 방식 필요 (배치 키워드 생성 규칙에 모델명 조합 추가)
5. 신차: 아우디 A6 C9(2026.4 국내 출시, PPC 플랫폼 — 부품 신규 검증 필요), 국산 신형 연식 갱신
6. 부품 2차 확장: 배터리(객단가 최대, DIN/JIS·AGM/EFB 규격)·전구 — parts 구조 그대로
7. 리텐션: 내 차고 저장 + 교환주기 알림 / 실시간 기능 필요 시 Cloudflare Pages+D1(SQLite 호환) 이전 검토
8. 상표: "마이카핏" 키프리스 검색 후 9류·35류 출원 검토 / GA 쿠키 고지 문구 푸터 추가

## 10. 맥락 노트

- 사용자(사장님)는 UX 기획 배경, 개발 비전공 — 명령어보다 "왜"를 설명하면 좋아함. 정직한 트레이드오프 제시 선호. 예산 0원 원칙(현재까지 총비용 0)
- 히스토리: 오일파인더로 시작 → 부품 확장하며 마이카핏 리브랜딩 → 로고는 외부 AI 제작본 확정(브랜드 가이드 시트 존재) → E300e 실사용자(사용자의 형) 신고로 PHEV 트림 9종 보강
- 이전 산출물(claude.ai 세션): oil-finder-update.zip(레포 미러), 로고 에셋(mycarfit_logo_v2.png, mycarfit_icon.png), 브랜드 가이드 이미지

---

## 11. 빌드 파이프라인 변경 (2026-12-15) — 차종별 랜딩 + 공유 기능

- 사이트 빌드는 이제 **`scripts/build_site.py`** 가 담당한다 (기존 `export_ui.py`는 DB→JSON 추출 함수만 제공하는 라이브러리로 재사용됨).
- 산출물: `index.html`, `car/*.html`(차종·엔진별 172개), `model/*.html`(모델 허브 63개), `assets/`(style.css·app.js·data.js·logo.png·favicon.png), `sitemap.xml`, `robots.txt`. **모두 빌드 산출물 — 직접 수정 금지.**
- 재빌드 명령 (scripts/ 에서): `python3 coupang_batch.py --dry-run && python3 build_site.py --out .. --site-url https://mycarfit.xyz`
- 공개 주소/도메인은 `.github/workflows/daily-build.yml` 의 `SITE_URL` 한 줄이 기준 (현재 `https://mycarfit.xyz`).
- template.html 은 여전히 UI 원본이며, `__DATA__` 등 플레이스홀더는 build_site.py 가 assets/data.js 로 분리한다. 헤더 로고·파비콘(base64)은 빌드 때 assets/ 파일로 추출된다 — **로고 교체는 template.html 의 base64를 바꾸면 된다.**
- 하위 페이지(car/·model/)는 `PAGE_ROOT`/`PRELOAD_ID`/`PAGE_KIND` 전역값으로 동작한다. 결과 카드 상단 `공유하기` 버튼(모바일 공유 시트, PC는 링크 복사).
- 이 변경 이후 export_ui.py 로 직접 index.html 을 만들면 하위 페이지·에셋과 어긋나므로 사용하지 말 것.

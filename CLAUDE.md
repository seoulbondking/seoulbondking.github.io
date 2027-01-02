# Macrobox — 한국·미국 거시경제 대시보드

> 위치: `Desktop\클로드 프로젝트\플랫폼\macrobox` (2026-12-16 `Desktop\Python\macro-dashboard` 에서 옮김).
> .bat 은 자기 위치(`%~dp0`) 기준 상대경로라 폴더를 옮겨도 그대로 돈다 — 경로를 직접 적지 말 것.
> 자매 플랫폼: **Yield Box**(국내 채권 금리·수급, 상위 폴더 `..\`, 자체 CLAUDE.md 있음).
> 두 플랫폼 비교·공통 규칙은 `..\..\플랫폼_통합요약.md`.

정적 웹 대시보드. 파이썬 수집기가 공공 API에서 데이터를 받아 `docs/data/*.json`(+ `.js`)로
저장하고, 단일 파일 `docs/index.html`이 그걸 그린다. GitHub Pages로 배포.

```
indicators.yaml          지표 정의 — 여기만 고치면 지표 추가/삭제
fetch.py                 수집 실행 (yaml → 수집기 → JSON)
fetchers/*.py            소스별 수집기
docs/index.html          대시보드 전체 (단일 파일, Chart.js)
docs/data/               수집 결과 (.json + file:// 용 .js)
tools/qa/smoke.js        스모크 테스트 (jsdom) — 작업 후 반드시 실행
tools/leadlag.py         두 계열의 선행·후행 상관 (12개월 차분, 시차 −6~+24)
tools/push.bat           코드 커밋·푸시 (daily_update.bat 은 데이터만 올린다)
```

## 작업 원칙

**숫자를 먼저 확인하고 말한다.** 기억이나 추론으로 단정하지 말 것. 특히 데이터가 이상해
보이면 **설명을 지어내지 말고 의심할 것.** (실제 사례: SEIBro 기관RP가 10배 작게 나왔을 때
"27조는 결제분만"이라는 그럴듯한 설명을 만들어냈다가 철회했다. 단위가 십억원이었다.)

**작업 후 스모크 테스트를 돌린다.** `node tools/qa/smoke.js` — 모든 화면·탭이 렌더되는지 본다.
새 탭을 만들면 smoke.js에도 추가할 것.

**샌드박스는 한국 API를 못 쓴다.** KOSIS·ECOS·부동산원·KRX·FREESIS·SEIBro와 BEA·BLS가
프록시에서 막힌다. 수집 검증은 JM PC에서 실행해 로그를 받는다. FRED·재무부·CFTC·MOF·FRBSF는
샌드박스에서도 열린다.

**분석은 임시 코드로 돌리지 말고 `tools/` 에 스크립트로 남긴다.** 샌드박스가 죽으면
임시 계산은 통째로 날아가지만 스크립트는 JM PC 에서 그대로 돌아가고 나중에 다시 쓸 수 있다.
샌드박스는 편의일 뿐 필수가 아니다 — 파이썬·node 는 JM PC 에 다 있다.

**API 키는 절대 채팅에 붙이지 않는다.** `.env`만 사용. 키가 로그에 섞여 들어오면 재발급을 권할 것.

## 데이터 소스

| source | 대상 | 비고 |
|---|---|---|
| `kosis` | 통계청 (CPI·고용·소매판매·가계부채) | 키 필요 |
| `ecos` / `ecos_xlsx` | 한국은행 (PPI·수입물가·ESI·국제수지) | 키 필요 |
| `reb` | 부동산원 (아파트 매매·전세) | 키 필요 |
| `krx` / `seibro` / `freesis` | 증시·RP·펀드 자금흐름 | 스크랩 |
| `bok` | 한은 일일 금융시장지표 엑셀 | |
| `infomax` | 인포맥스 금리 엑셀 (로컬 파일) | |
| `fred` | FRED (미국 대부분) | 키 필요. `frequency`/`aggregation_method` 로 일별→월별 집계 가능 |
| `bls` | BLS (CPI·고용) | 키 필요 |
| `bea` | BEA NIPA (PCE) | 키 필요. `tables:` 리스트 |
| `cftc` | CFTC COT (엔 투기포지션) | 키 불필요 |
| `mof` | 일본 재무성 JGB 금리 | 키 불필요. **FRED 에 일본 2년물이 없어서 필요** |
| `frbsf` | SF 연준 PCE 수요·공급 분해 | 엑셀 우선, CSV 폴백 |
| `clevelandfed` | 클리블랜드 연준 물가 나우캐스트 | 키 불필요. 차트용 JSON 직접 호출 |
| `treasurydirect` | 미 국채 입찰 (응찰률·낙찰금리·간접비중) | 키 불필요. 명목 이표물만 |
| `fiscaldata` | 유통국채 잔액(MSPD)·TGA 잔고(DTS) | 키 불필요. **지금 yaml 에서 주석 처리** |
| `acm` / `nowcast` / `pce_diffusion` | 파생 계산 | 다른 지표에서 계산 |

## 반드시 아는 함정

**단위.** 소스마다 단위가 다르고 화면마다 또 다르다. 과거에 세 번 틀렸다.
- FREESIS 예탁금만 백만원 (`DEPOSIT_TO_EOK = 100`)
- FRED `WTREGEN` 백만달러 (`params.scale`)
- SEIBro 십억원 (`BILLION_TO_EOK = 10`)

**Chart.js 그리기 순서.** 데이터셋은 order 역순으로 그려진다 — **order 가 작을수록 위**.
선이 막대 뒤에 숨으면 이걸 의심할 것. `LINE_POP` 플러그인으로 흰 후광을 줄 수 있다.

**계절조정 비가법성.** 통계청은 산업별·총괄 계절조정을 따로 한다. 산업 합계 ≠ 총괄이
정상이고 증감에서는 ±100천명까지 벌어진다. 표에 차이를 직접 보여줄 것.
**통계청 헤드라인 산업별 증감은 원계열 전년동월비**다.

**FRED 월간 관측치는 기간 첫날**(2026-08-01)로 온다. BLS·BEA 는 월말이라 그대로 섞으면
가로축이 갈라진다. `fred.py._period_end` 가 처리한다.

**증분 수집.** 아카이브에 없던 시리즈가 들어오면 fetch.py 가 `[warn]` 을 찍고 그 자리에서
전체 기간을 다시 받는다. 반대로 이번 회차에 빠진 시리즈는 지우지 않고 `[keep]` 으로 유지한다
— 시리즈 이름을 바꿨다면 옛 이름이 남으니 `--full` 로 정리할 것.
(2026-11: BEA 503·ECOS 일시 오류로 계열이 한 번 빠졌다가 다음 회차에 2년치로만 다시 채워져
us_pce 물가 31개·kr_yield_daily 통안1년·국고30년의 2024년 이전이 사라졌었다.)
BEA 는 5xx 면 재시도 후 지표 전체를 실패로 돌려 아카이브를 지키고, 오류 문구의 API 키를 가린다.

**계열 이름이 시간에 따라 바뀌면 `always_full`.** 클리블랜드 나우캐스트의 빈티지 계열은
이름에 대상 월이 들어간다(`빈티지 · 전월비 · 2026-09 · CPI`). 증분 병합하면 지나간 달이
영원히 쌓이므로 yaml 에 `always_full: true` 를 둬 매번 아카이브를 갈아엎는다.

**기준연도가 바뀌면 `base`·`rename`·`require`.** 2026-12-18 소비자물가가 2025=100 으로 개편되며
KOSIS 의 2020=100 표가 삭제됐다(err 21). yaml 의 `base` 가 아카이브와 다르면 병합하지 않고 전체를
새로 받고, `rename` 은 바뀐 계열 이름을 화면이 찾는 이름으로 되돌리며, `require` 계열이 없으면 실패로
처리해 아카이브를 지킨다. 기여도는 `cpiRel20` 으로 2020 가중치에 맞춰 되돌려 계산한다.
품목 구성·가중치(`cpi_struct.js`·`cpi_weights.js`)는 `tools/build_cpi_weights.py --write` 가 만든다.
2025년 가중치는 비교 시작월이 2025-01 이후일 때만 쓰고(`CPI_W25_FROM`), 합이 맞는지는
`tools/cpi_kr_ctb_check.py` 로 본다 (2026년 차이 0.01%p 이내가 정상).

**이상치 제거는 `drop_before`.** yaml 에 날짜를 적으면 매 수집마다 그 이전을 걸러낸다
(과거 수집분이 다른 통계였을 때).

**추정할 때 표본 길이를 본다.** 한은 BOX 를 재현하며 유의수준 10% 를 그대로 썼더니
표본이 짧아(126개월) 민감 품목이 3배로 부풀었다. 5% 로 조이니 원문과 맞았다.
다중검정(시차 4개 동시 검정)을 고려할 것.

## Bull Box 종목별 수급

`tools/bull_flow.py` 가 한국투자증권 API 로 `tools/bull_codes.json` 의 국내 상장사만 받아
`docs/data/bull_flow.enc` 로 저장한다. `fetch.py` 전체 실행의 맨 끝에 돌고, `.env` 에
`KIS_APP_KEY`/`KIS_APP_SECRET` 이 없으면 건너뛴다(모의투자 키면 `KIS_ENV=mock` 추가).
- 수급만 받아 올리기: `tools\bull_update.bat` (매크로박스 수집 없이. 스케줄러용은 `nopause` 인자)
- 숫자 대조: `python tools/bull_flow.py 005930` (저장 없이 최근 10일 표만 출력)
- 주가 일봉은 `tools/bull_price.py`. 지난달까지 1년치는 `bull_price.enc`(한 달에 한 번 갱신), 이번 달은 `bull_flow.enc` 안에 있다. 해외 종목코드는 그 파일의 `OVERSEAS`
- 기관은 유형 일곱(금융투자·투신·사모·연기금 등·보험·은행·종금)까지 나온다. 순서는 `bull_flow.py` 의 `KINDS` = 화면의 `KIND`. 회사 이름은 어디서도 공개되지 않는다. `etc` 는 기타법인이라 기관 합계에 넣지 않는다
- 단위는 금액÷(수량×종가)로 매번 확인하고, 안 맞으면 저장하지 않는다
- 동반·엇갈림(#pair): 외국인·기관 순매수가 각각 거래대금의 1% 이상일 때만 센다(화면의 `PMIN` = `bull_pair.py` 의 `MIN`). 이후 주가는 `tools/bull_pair.py` 가 2022년부터의 수급을 받아(처음 80분쯤) `docs/data/bull_pair.enc` 로 만든다(보관분으로 다시 계산만 하려면 `--calc`). 자동으로 돌지 않으니 갱신하려면 직접 실행. `tools/bull_turn.py` 는 같은 자료로 저점·추세 때 누가 샀는지 본다
- 컵앤핸들(#cup): 판정 코드는 화면의 `cupFind` 하나뿐이다. 해외는 브라우저가, 국내 전 종목(코스피·코스닥 보통주 약 2,600개)은
  `tools/bull_all.py` 가 node 로 같은 코드를 돌려 찾은 것만 `docs/data/bull_cup.enc` 로 올린다. 시세는 KIS 가 아니라
  GitHub 공개 자료(FinanceData)라 하루치가 몇 초다. 기준을 고치면 `node tools/bull_cup.js`(점검)·`--history`(과거 성과)
  2010년부터 상장폐지 종목까지 넣은 백테스트는 `python tools/bull_cup_bt.py 폴더`(시세 400MB 를 그 폴더에 받는다). 자동으로 돌지 않는다
  돌파 때 외국인·기관 수급을 붙여 비교하는 것은 `tools/bull_cup_flow.py`(JM PC 에서 `--fetch`). 수급의 종가는 훗날 분할까지 반영된 값이라 당시 종가와 다르다고 빼면 안 된다
  찾은 종목의 외국인·기관 순매수(컵 시작부터)는 `bull_all.py` 의 `net` 이 KIS 로 받아 같은 파일에 넣는다. `bull_flow.py` 가 부를 때만 새로 받는다. 판정에는 쓰지 않는다
  RS(상대강도) 백분위는 `bull_all.py` 의 `rs` 가 전 종목으로 계산해 `docs/data/bull_rs.enc` 로 따로 올린다. 3개월 40%, 6·9·12개월 20%씩의 근사식이고 컵 판정에는 쓰지 않는다. 코스피·코스닥 지수도 같은 식으로 전 종목 사이의 위치를 구해 같은 파일의 `i` 에 넣는다
  RS 를 더한 돌파 백테스트는 `python tools/bull_cup_rs.py 폴더`(`bull_cup_bt.py` 와 같은 폴더). 1분쯤 걸리고 자동으로 돌지 않는다
  RS 와 수급을 함께 본 과거 성과는 `python tools/bull_rs_flow.py 폴더`, 지금 조건에 맞는 기업 표는 `--now`. 둘 다 JM PC 의 수급 보관분(`data/bull_hist.json.gz`·`bull_flow.json`)이 있어야 한다
  섹터는 Bull Box 기업 목록이 먼저고, 나머지는 `tools/bull_sector.py` 가 업종·주요제품 낱말로 정한다
- Bull Box 자료 갱신(하루 세 번): 프로젝트 공유 폴더의 `sector-site/update_box.py` 가 텔레그램 새 글·섹터 요약·언급 순위를 만들어 `docs/bullbox/` 의 `data.enc`·`buzz.enc`·`earn.enc` 를 PR 로 올린다. `data_old.enc`·`buzz_old.enc` 는 지난 글이고 주 1회만 바뀐다. 모두 손으로 고치지 않는다
- 많이 언급된 종목(#buzz)에서 종목을 누르면 기업 화면(#co=이름)이 열린다. Bull Box 기업 목록에 없는 종목은 `stock()` 이 간단한 상세(업종·주가·RS·실적 전망·언급 글)를 그린다. 그 주가는 프로젝트 공유 폴더 `sector-site/bars.py` 가 `bull_all.py` 의 시세로 만든 `docs/bullbox/bars.enc`·`bars_old.enc`(주 1회)이고, 위 갱신에 함께 돈다. 수급과 실적 탭은 `tools/bull_codes.json` 에 있는 기업만 나온다. 기업 추가 순서: 공유 폴더 `sector-site/firms.py`(섹터·사업 한 줄, 맨 뒤 번호를 위해 `LATER` 에도) → `codes.py` 로 `tools/bull_codes.json` → PC 에서 `bull_update.bat`·`bull_biz.py` → 소개 글
- 실적 전망(#earn, 기업 화면 '실적' 탭 아래쪽의 '실적과 전망'): 텔레그램에 올라온 증권사 보고서 PDF 표·요약 글·실적 공시 알림을 프로젝트 공유 폴더 `earnings/earn.py` 가 읽어 `docs/bullbox/earn.enc` 로 만든다. 위 갱신에 함께 돌고, 잘못 읽은 숫자는 `earnings/manual.json` 에 적어 고친다
- 기업 화면의 '실적' 탭(#co=이름&fin): `tools/bull_dart.py` 가 전자공시 API 로 `tools/bull_codes.json` 의 기업 전부(관심 기업은 `tools/bull_dart.json`)를 받아 `docs/data/bull_dart.enc` 로 만든다(`bull_flow.py` 맨 끝에서 부른다, `.env` 의 `DART_API_KEY`). 숫자 대조는 `--table --nobrief`. 화면은 `docs/bullbox/dart.js`.
  4분기는 1년 전체에서 9월 누적을 뺀 값이다. 지난해 숫자는 이듬해 보고서에 실린 고친 값을 쓰되, 1년 전체와 9월 누적 중 한쪽만 고쳐졌으면 `fourth()` 가 같은 기준끼리 고르고, 가릴 수 없으면 비운다(섞으면 크게 틀린다). 매출에서 비용을 뺀 값이 영업이익과 안 맞으면 비용 칸을 비운다
  PER·PBR 은 `worth()`: 시가총액(우선주 포함, 자사주 안 뺌, FinanceData 종목표) ÷ 최근 네 분기 지배주주 순이익·최근 보고서의 지배주주 자본(신종자본증권 포함). 못 구하면 비운다. 권리락 뒤 새 주식이 상장되기 전에는 시가총액이 작게 나오므로 `Caps.at` 이 가려내 비운다
  기업 목록에 없는 회사는 탭을 열 수 없다. 관심 기업을 늘리려면 `firms.py` 와 `tools/bull_codes.json` 에도 있어야 한다
  브리핑 이유는 `tools/bull_dart_brief.json`(초안)이나 PC 의 claude 명령이 쓰고, `bull_dart_brief.py` 의 `check` 가 원문을 열어 날짜·낱말·숫자를 확인한 것만 싣는다. 기준을 느슨하게 하지 말 것
- 어떤 기업인가(기업 화면 '요약' 탭 맨 위): 소개·제품별 매출 비중. 자동 갱신되지 않는다. `tools/bull_biz.py` 가 PC 에서 공시 '사업의 내용'을 받으면, 프로젝트 공유 폴더 `biz/src/` 의 글(`t/*.txt` 국내, `fo.txt` 해외·비상장)을 고치고 `check.py`(비중을 공시 원문과 대조)·`build.py` 를 돌려 `sector-site/encrypt.py` 로 `docs/bullbox/biz.enc` 를 만든다. 확인 못 한 비중은 비워 둔다. 화면은 `docs/bullbox/biz.js`. 사진(`docs/bullbox/pics/`)은 위키미디어 공용의 자유 이용 사진만 쓰고 찍은 사람·이용 조건·원본 주소를 함께 적는다. 어느 기업에 어떤 사진을 붙일지는 `biz/src/pmap.txt`(`*` 는 그 회사 제품), 만드는 것은 `pics.py`
- 시가총액(기업 화면 '요약' 맨 위, 주가 카드의 '시가총액' 차트): `tools/bull_cap.py`(`bull_all.py` 가 부른다)가 `docs/data/bull_cap.enc` 로 만든다. 날마다의 값이 아니라 주식 수가 바뀐 날만 싣고 화면의 `capLine` 이 수정주가에 곱한다.
  국내는 거래소 상장주식 수(보통주)라 네이버 증권과 같고, '실적' 탭의 시가총액은 우선주를 더한 값이다. 권리락 뒤 새 주식이 상장되기 전 기간은 `smooth` 가 메운다. 처음 자료는 `tools/bull_shares.json.xz`(`bull_all.py --seed` 가 만든다, `bull_seed.json.xz` 와 기간이 같아야 한다)
  해외는 한국투자증권이 상장된 한 종류의 주식만 세므로 나머지를 `EXTRA`·`TOTAL` 에 손으로 적어 둔다(알파벳 클래스 B·C, CXMT 미유통 주식 등). 해외 상장사를 추가하면 주식 종류가 여럿인지 확인할 것. 추이는 지금 주식 수로 계산한 어림값이다
- 현황판(#board 국내, #board-us 미국): 지수, 상승·하락 종목 수, 그룹별 평균 등락률. `tools/bull_board.py`(`bull_all.py` 가 부른다)가 `docs/data/bull_board_kr.enc`·`bull_board_us.enc` 로 만들고 화면은 `docs/bullbox/board.js`.
  국내 그룹은 Bull Box 섹터 분류라 `firms.py` 를 고치면 따라온다. 미국 그룹과 종목(S&P 500, 나스닥 100, 관심 종목 550개)은 `tools/bull_us.txt` 이고, 지수 구성이 바뀌면 손으로 고친다. 미국 지수는 같은 지수를 따르는 ETF 와 등락률이 맞을 때만 쓰고, 아니면 ETF 를 대신 보여준다. 미국 자료는 KIS 키가 있는 PC 에서만 갱신된다
- 주도주 단계(#lead): 국내 종목을 잠복·부상·주도·집중·과열·이탈로 나눈다. 판정은 `tools/bull_lead.py` 의 `stage` 하나뿐이고(`bull_all.py` 가 부른다) 가격·거래대금만 쓴다. 결과는 `docs/data/bull_lead.enc`, 기업 목록에 없는 종목의 일봉은 `bull_lead_bars.enc`, 화면은 `docs/bullbox/lead.js`.
  기준을 고치면 `python tools/bull_lead.py --bt 폴더`(`bull_cup_bt.py` 와 같은 폴더, 30초쯤)를 다시 돌려 `lead.js` 의 `LEAD_BT` 와 설명을 함께 고친다. 자동으로 돌지 않는다
- 추천주(#picks): 날짜가 적힌 글이고 자동 갱신되지 않는다. 원본은 프로젝트 공유 폴더 `sector-site/picks/gen.py` 이고, `sector-site/encrypt.py` 로 `docs/bullbox/picks.enc` 를 만든다. 화면은 매크로 수급과 같은 `docView`
- 매크로 수급(#macro): 날짜가 적힌 분석 글이고 자동 갱신되지 않는다. 원본은 프로젝트 공유 폴더 `sector-site/macro/gen.py` 이고, `sector-site/encrypt.py` 로 `docs/bullbox/macro.enc` 를 만든다. 숫자는 `tools/bull_market.py`
- 반도체 밸류체인 그림: 기업별 위치와 설명은 `docs/bullbox/chain.js` 에 있다. 반도체 기업을 추가하면 여기에도 한 줄 넣고 `node tools/bull_chain.js` 로 점검. 맞는 칸이 없는 기업(디스플레이·전자부품 등)은 넣지 않는다
- 평문 보관분 `data/bull_*` 는 커밋 금지. 주문·잔고 API 는 부르지 않는다
- Bull Box 비밀번호 설정을 새로 만들면 `PUB`(공개키)도 바꿔야 화면에서 열린다

## 화면 구조

`docs/index.html` 하나에 전부 들어 있다. 뷰는 두 종류다.

- **일반 지표 뷰** — 카탈로그에서 고르면 차트/표로 그린다
- **전용 뷰** — 고유 화면 (소비자물가 종합, 미국 고용상황, 자금흐름, 엔캐리 등)

**IRS 시나리오만 예외다.** 독립 HTML 도구를 옮겨온 것이라 Chart.js 대신 SVG 를 직접
그리고, 전역 CSS(`button{}` 등)를 쓰던 원본을 `#irs_root` 아래로 스코프를 내렸다.
DOM id 는 전부 `irs_` 접두어이고 `$()` 가 접두어를 붙인다. 상태(경로·커브·호가)는
모듈 변수에 남고, `renderIrs()` 는 뼈대가 사라졌을 때만 다시 세운다 —
다른 화면이 `retailWrap` 을 갈아엎기 때문. 기간 선택기는 숨긴다(커브 평가일 기준).

### 전용 뷰를 새로 만들 때 — 다섯 곳을 고쳐야 한다

이걸 세 번 놓쳤다. 하나라도 빠지면 조용히 어긋난다.

1. `const XXX = { id, name, ids }` + `enterXxx()` + `renderXxx()`
2. `refresh()` 안 `const isXxx = view === 'xxx'`
3. `refresh()` 분기 `else if (isXxx) renderXxx();`
4. **컨테이너 표시** — `retailWrap.style.display = (... || isXxx) ? '' : 'none'`
5. **툴바 숨김** — `viewButtons` / `modeButtons` 조건에 `isXxx` 추가, `scrollBtns` 에는 포함

그리고 좌측 메뉴 버튼 생성(`item.id === '...'` 분기)과, 그 화면에서만 쓰는 보조 지표는
`NAV_HIDE` 에 넣어 대그룹 메뉴에서 감춘다.

**스모크 테스트의 빈틈** — `innerHTML` 길이만 재기 때문에 "내용은 채워졌는데 화면에
안 보이는" 4번 실수를 못 잡는다. 컨테이너 `display` 검사를 넣으면 좋다.

### 자주 쓰는 것

- `dateLabel(d)` 날짜 라벨 · `inRange(d)` 기간 선택기 필터 · `periodDates` 가로축
- `setPeriodStart(ym)` 특정 탭 첫 진입 시 기간 이동 · `syncPeriodSel()`
- `anaShell/anaBar/anaRank` 월별 분석 패널 · `anaBasisBar` 전월비/전년동월비 토글
- `SEASON_HUES` / `seasonHue(i, n)` 연도별 색 (겹치는 선이 많을 때)
- `REC_SHADE` NBER 침체 음영 · `LINE_POP` 선 강조 · `MONTH_SEP` 일별 축의 월 구분선
  (`options.plugins.monthSep = { dates: [...] }` 로 원본 날짜를 넘긴다)
- `Y_BAND` 세로축 정상범위 띠 (`{ from, to, label }`)
- 차트에 숫자를 얹는 것보다 **옆에 작은 표**를 붙이는 쪽이 낫다. 선 끝에 값을 그리면
  선을 가리고 겹칠 때 못 읽는다 (국채 입찰 차트에서 한 번 해봤다가 되돌렸다)
- `NAV_ORDER` 좌측 메뉴 버튼 순서. 버튼을 다 만든 뒤 DOM 자리만 옮기므로
  yaml 순서나 삽입 로직을 건드리지 않는다 — 순서를 바꾸고 싶으면 이 배열만 고칠 것
- `sec-head` 섹션 머리 행 (구분선을 **위**에 둔다 — 아래에 두면 섹션과 하위가 갈라진다)

## 알림 배지

좌측 메뉴 '자금흐름' 옆에 5영업일 변동 배지를 띄운다. `FUND_ALERTS` 배열로 관리
(현재 기관REPO ±5조, MMF ±15조). 첫 화면부터 띄우려고 `fetch.py` 가 `docs/data/alerts.js`
(감시 지표의 최근 20영업일, 17KB)를 따로 뽑는다 — `kr_fund_flow.js` 는 1.2MB 라 통째로
받을 수 없다. 분기말 구간이면 '계절 요인' 표시만 하고 억누르지 않는다.

## 현재 상태 / 남은 일

**최근 추가** — 자금흐름 계절성·월중 패턴·주간알림, 미국 PCE 시장기반·수요공급분해(Shapiro),
미국 고용 노동이동(CPS flows)·고용압력(LMCI·임금추적기)·JOLTS 서브탭, 한국 고용 분석 패널
(종합·산업별·연령별, MoM/YoY 토글), 엔캐리(미일 2년 금리차·VIX·CFTC 포지션),
시장 리스크(2026-12-16: 하이일드 B등급 OAS·금리, 10-2년 vs S&P500, 칩플레이션 전년비, CFTC 원유 포지션 —
`mkt_risk`·`us_chip`·`mkt_cot_oil`. ICE BofA 계열은 FRED 가 최근 3년만 줘서 `--full` 금지).

**되돌린 것** — 미국 PCE 품목별(`us_pce_items`)·미국 재정(`us_fiscal`/`us_debt`/`us_debt_cost`)
삭제. `fetchers/treasury.py` 도 지웠다(미 재무부 Fiscal Data, 키 불필요 — 재정을 다시
할 거면 새로 만들어야 한다). 비주거 서비스 vs 임금 검정도 중단.

**하다 만 것**
- **QRA(미국 국채 수급) 화면.** 수집기 `fiscaldata.py` 는 완성(유통잔액 종류별·Bill 비중·
  TGA 일별)이고 `indicators.yaml` 의 `us_qra` 만 주석 처리해 뒀다 — 화면이 없어서다.
  만들 것: 순발행(유통잔액 분기 변화, 종류별 누적막대) / Bill 비중 + TBAC 권고대역
  (`Y_BAND`, **대역 수치는 TBAC 문서로 확인한 뒤** 그릴 것) / TGA 경로 / 분기 발행 전망
  (us_auction 예정 합계, 추정분 구분). QRA 의 순발행 **전망치**는 보도자료 본문이라
  API 가 없다 — 넣으려면 yaml 수동 입력칸이 필요하다.
- 자금흐름 '월중 패턴' 탭에 **단기금리 오버레이**. 지금은 자금 흐름만 보인다.
  기관 자금이 월중 유입·월초 유출한다면 확약물·콜·CD 금리에도 같은 서수에서
  톱니가 찍혀야 한다 — 일별 단기금리 계열을 찾아 같은 가로축에 얹을 것
- 한국 재정건전성 (국가채무·관리재정수지). ECOS/KOSIS 에 뭐가 있는지 먼저 확인 필요
- 물가확산지수가 공표치(83.7/58.5/56.0)를 재현하지 못한다 — 미해결

## 커밋

```
tools\push.bat "메시지"      # 코드 — pull → add -A → commit → push, lock 가드 포함
tools\daily_update.bat       # 데이터만 (스케줄러 09:00/16:00)
```

`.gitattributes` 로 줄바꿈을 LF 로 정규화한다 (`.bat` 만 CRLF). 안 그러면 CRLF 차이로
파일 전체가 바뀐 것처럼 뜬다.

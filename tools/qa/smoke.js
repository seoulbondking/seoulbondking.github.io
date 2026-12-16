/* 대시보드 스모크 테스트 — 모든 화면·탭이 렌더되는지 확인한다.
 *   node tools/qa/smoke.js
 * jsdom 필요:  npm i jsdom   (프로젝트 루트나 전역 어디든)
 * Chart.js 는 스텁으로 대체하고, docs/data/*.js 를 미리 주입해 fetch 없이 돌린다.
 */
const fs = require('fs'), path = require('path');
let JSDOM;
for (const p of ['jsdom', path.resolve(__dirname, '../../node_modules/jsdom')]) {
  try { ({ JSDOM } = require(p)); break; } catch (e) { /* 다음 후보 */ }
}
if (!JSDOM) { console.error('jsdom 이 필요합니다:  npm i jsdom'); process.exit(2); }

const ROOT = path.resolve(__dirname, '../../docs');
const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const dom = new JSDOM(html, { runScripts: 'outside-only', pretendToBeVisual: true });
const w = dom.window;
w.Chart = function () { this.destroy = () => {}; };
w.Chart.register = () => {};
w.alert = m => console.log('  ALERT:', m);

const dd = path.join(ROOT, 'data');
let pre = '';
for (const f of fs.readdirSync(dd)) if (f.endsWith('.js')) pre += fs.readFileSync(path.join(dd, f), 'utf8') + '\n';
const main = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1])
  .reduce((a, b) => a.length > b.length ? a : b);
w.eval(pre);
w.eval(main.replace(/function loadScript\([^)]*\)\s*\{/,
  'function loadScript(){return Promise.resolve();} function __unused(){')
  + '\nfunction __ev(c){ return eval(c); }\n');
const ev = c => w.__ev(c);

let fail = 0;
// innerHTML 길이만 재는 검사다. 차트는 canvas 안에 그려져 길이에 안 잡히므로,
// 짧게 나온 화면이 '깨진 것'인지 '캔버스뿐인 것'인지 구분되게 canvas 수를 같이 찍는다.
// min: 차트만 있는 화면은 마크업이 짧아 기본 2000자를 못 넘는다. 그런 화면만 낮춰 준다.
const chk = (name, elId, min = 2000) => {
  const el = w.document.getElementById(elId);
  const n = el ? el.innerHTML.length : 0;
  const cv = el ? el.querySelectorAll('canvas').length : 0;
  const ok = n > min;
  if (!ok) fail++;
  console.log('  ' + name.padEnd(26) + String(n).padStart(7)
    + (cv ? ` +canvas${cv}` : '        ')
    + (ok ? '  OK' : '  ⚠ 비었거나 짧음'));
};
// 화면 안에 특정 문구가 있는지 (분해 표가 실제로 붙었는지 같은 것)
const chkHas = (name, elId, needle) => {
  const el = w.document.getElementById(elId);
  const ok = !!el && el.innerHTML.includes(needle);
  if (!ok) fail++;
  console.log('  ' + name.padEnd(26) + (ok ? '           OK' : '        ⚠ 없음: ' + needle));
};

(async () => {
  await ev('enterCard()');
  for (const t of ['month', 'week', 'real']) { ev(`cardTab='${t}'; refresh();`); chk('카드사용액 > ' + t, 'retailWrap'); }
  await ev('enterRetail()');
  for (const t of ['goods', 'type']) { ev(`retailTab='${t}'; refresh();`); chk('소매판매 > ' + t, 'retailWrap'); }
  await ev('enterCpiCombo()');
  for (const t of ['main', 'items', 'seas', 'contrib']) { ev(`cpiTab='${t}'; renderCpiCombo();`); chk('CPI > ' + t, 'multiWrap'); }
  await ev('enterKrEmp()');
  for (const t of ['main', 'industry', 'sub', 'age', 'detail', 'wage', 'vu']) { ev(`krEmpTab='${t}'; refresh();`); chk('고용 > ' + t, 'retailWrap'); }
  if (w.__MACRO__ && w.__MACRO__.us_cpi) {
    await ev('enterUsCpi()');
    for (const t of ['chg', 'ctb']) { ev(`usCpiTab='${t}'; refresh();`); chk('미국 소비자물가 > ' + t, 'retailWrap'); }
  } else {
    console.log('  미국 소비자물가              (데이터 없음 — python fetch.py us_cpi us_cpi_nsa)');
  }
  if (w.__MACRO__ && w.__MACRO__.us_ppi) {
    await ev('enterUsPpi()');
    for (const t of ['ctb', 'chg']) { ev(`usPpiTab='${t}'; refresh();`); chk('미국 생산자물가 > ' + t, 'retailWrap'); }
    ev(`usPpiFold = new Set(); usPpiTab = 'chg'; refresh();`);   // 모두 펼치기
    chkHas('미국 PPI > 운송 세부', 'retailWrap', '트럭 장거리 FTL');
    chkHas('미국 PPI > 에너지 세부', 'retailWrap', '디젤');
    chkHas('미국 PPI > 식료품 세부', 'retailWrap', '계란');
  } else { console.log('  미국 생산자물가              (데이터 없음 — python fetch.py us_ppi us_ppi_nsa)'); }
  if (w.__MACRO__ && w.__MACRO__.us_pce) {
    await ev('enterUsPce()');
    for (const t of ['price', 'mkt', 'sd']) { ev(`usPceTab='${t}'; refresh();`); chk('미국 PCE > ' + t, 'retailWrap'); }
    ev(`usPceTab='sd'; refresh();`); chkHas('미국 PCE > 공급 점검표', 'retailWrap', '공급 점검표'); chkHas('미국 PCE > 세 관점', 'retailWrap', '② 초과분'); chkHas('미국 PCE > 공급 품목', 'retailWrap', 'PPI 트럭 화물');
  } else { console.log('  미국 PCE                    (데이터 없음 — python fetch.py us_pce)'); }
  if (w.__MACRO__ && w.__MACRO__.us_ccredit) {
    await ev('enterCcr()');
    for (const t of ['sum', 'gap', 'real', 'credit', 'debt', 'rate', 'dlq']) { ev(`ccrTab='${t}'; refresh();`); chk('소비·신용 > ' + t, 'retailWrap'); }
    for (const p of ['자동차', '학자금', '전체', '카드']) { ev(`ccrTab='dlq'; ccrAgeP='${p}'; refresh();`); chkHas('소비·신용 > 연령별 ' + p, 'retailWrap', '18-29세'); }
    ev(`ccrTab='credit'; refresh();`); chkHas('소비·신용 > 신용 표', 'retailWrap', '리볼빙');
    ev(`ccrTab='gap'; refresh();`); chkHas('소비·신용 > 저축률', 'retailWrap', '개인저축률'); chkHas('소비·신용 > 명목 소득', 'retailWrap', '처분가능소득');
    ev(`ccrTab='real'; refresh();`); chkHas('소비·신용 > 실질소비 품목', 'retailWrap', '실질 소비지출');
    ev(`ccrTab='rate'; refresh();`); chkHas('소비·신용 > 금리', 'retailWrap', '카드 금리'); chkHas('소비·신용 > SLOOS', 'retailWrap', '대출기준 강화');
    ev(`ccrTab='sum'; refresh();`); chkHas('소비·신용 > 점검표', 'retailWrap', '핵심 지표 점검표'); chkHas('소비·신용 > 점검표 연체', 'retailWrap', '70세 이상');
    ev(`ccrTab='debt'; refresh();`); chkHas('소비·신용 > 가계부채', 'retailWrap', '원리금상환비율');
    ev(`ccrTab='dlq'; refresh();`); chkHas('소비·신용 > 연체', 'retailWrap', '신규 90일+ 이행률');
  } else { console.log('  소비·신용                    (데이터 없음 — python fetch.py us_ccredit us_ccredit_q)'); }
  if (w.__MACRO__ && w.__MACRO__.us_oil) {
    await ev('enterOil()');
    for (const t of ['crack', 'retail', 'refine', 'freight', 'base']) { ev(`oilTab='${t}'; refresh();`); chk('유가 흐름 > ' + t, 'retailWrap'); }
    chkHas('유가 흐름 > 기저효과 표', 'retailWrap', '가격 동결');
    ev(`oilTab='refine'; refresh();`); chkHas('유가 흐름 > 정제설비', 'retailWrap', '유휴 정제능력 (천b/d)');
    ev(`oilTab='retail'; oilDecomp='eia'; refresh();`); chkHas('유가 흐름 > EIA 분해', 'retailWrap', '휘발유 소매 · EIA');
    ev(`oilDecomp='mkt'; refresh();`); chkHas('유가 흐름 > 시장가 분해', 'retailWrap', '시장가 추정:'); ev(`oilDecomp='eia';`);
    ev(`oilTab='crack'; oilUnit='gal'; refresh();`); chkHas('유가 흐름 > 크랙 $/gal', 'retailWrap', '3-2-1 크랙 ($/gal)'); ev(`oilUnit='bbl';`);
  } else { console.log('  유가 흐름                    (데이터 없음 — python fetch.py us_oil)'); }
  await ev('enterFundFlow()');
  for (const m of ['change', 'balance']) { ev(`fundMode='${m}'; renderFundFlow();`); chk('자금흐름 > ' + m, 'retailWrap'); }
  for (const u of ['pct', 'eok']) {
    ev(`fundMode='season'; fundSeasonUnit='${u}'; renderFundFlow();`);
    chk('자금흐름 > season/' + u, 'retailWrap');
  }
  ev(`fundMode='intra'; renderFundFlow();`);
  chk('자금흐름 > intra', 'retailWrap');
  ev(`fundMode='change';`);
  await ev('enterHdebt()');
  for (const t of ['month', 'quarter']) {
    ev(`hdTab='${t}'; hdSetPeriods(); refresh();`);
    for (const m of ['lvl', 'chg']) { ev(`hdMode='${m}'; renderHdebt();`); chk(`가계부채 > ${t}/${m}`, 'retailWrap'); }
  }
  if (w.__MACRO__ && w.__MACRO__.us_fed) {
    await ev('enterFed()'); chk('연준 지급준비금', 'retailWrap');
  } else {
    console.log('  연준 지급준비금              (데이터 없음 — python fetch.py us_fed)');
  }
  await ev('enterTaylor()'); chk('테일러 준칙', 'retailWrap');
  await ev('enterYen()').catch(() => {}); chk('엔캐리', 'retailWrap');
  await ev('enterRisk()').catch(() => {}); chk('시장 리스크', 'retailWrap');
  if (w.__MACRO__ && w.__MACRO__.us_nowcast) {
    await ev('enterNowcast()');
    for (const b of ['전년동월비', '전월비']) {
      ev(`nowcBasis='${b}'; renderNowcast();`); chk('나우캐스트 > ' + b, 'retailWrap');
    }
  } else { console.log('  물가 나우캐스트              (데이터 없음 — python fetch.py us_nowcast)'); }
  if (w.__MACRO__ && w.__MACRO__.us_auction) {
    await ev('enterAuction()');
    for (const t of ['cal', 'chart']) {
      ev(`aucTab='${t}'; aucMon=null; renderAuction();`);
      chk('국채 입찰 > ' + t, 'retailWrap');
    }
    for (const wsz of ['12', "'5y'"]) {          // 비교 창 토글
      ev(`aucTab='cal'; aucWin=${wsz}; renderAuction();`);
      chk('국채 입찰 > win' + wsz.replace(/'/g, ''), 'retailWrap');
    }
    ev('aucWin=6;');
  } else { console.log('  국채 입찰                    (데이터 없음 — python fetch.py us_auction)'); }
  if (w.__MACRO__ && w.__MACRO__.kr_swap) {
    await ev('enterIrs()');
    chk('기준금리·IRS 시나리오', 'retailWrap');
    // 탭을 떠났다가 돌아와도 뼈대를 다시 세우는지 (retailWrap 을 다른 화면이 갈아엎는다)
    ev(`document.getElementById('retailWrap').innerHTML=''; renderIrs();`);
    chk('IRS 재진입', 'retailWrap');
  } else { console.log('  IRS 시나리오                 (데이터 없음 — python fetch.py kr_swap)'); }

  // 금리 흐름 / 채권 계산은 2026-09-17 에 메뉴에서 내렸다 (kr_yield.json 34MB).
  // 렌더 함수는 남아 있으니, 되살릴 때 이 자리에 검사도 같이 되살릴 것.

  await ev('enterUsEmp()').catch(() => {}); chk('미국 고용', 'retailWrap');
  await ev('enterIsm()').catch(() => {}); chk('미국 ISM PMI', 'retailWrap'); chkHas('ISM > 서비스 블록', 'retailWrap', '서비스 PMI');
  await ev('enterM2h()').catch(() => {}); chk('M2 경제주체별', 'retailWrap'); chkHas('M2 > 전월비 블록', 'retailWrap', '전월비 (%, 계절조정)');
  await ev('enterFvi()').catch(() => {}); chk('금융취약성·불안지수', 'retailWrap'); chkHas('FVI > 장기평균', 'retailWrap', '장기평균');
  for (const t of ['lf', 'industry', 'hrs', 'dur', 'flow', 'jolts', 'lmci']) {
    ev(`usEmpTab='${t}'; renderUsEmp();`); chk('미국 고용 > ' + t, 'retailWrap');
  }
  await ev("ensureUsWp().then(() => { usEmpTab = 'wp'; renderUsEmp(); })").catch(() => {});
  chk('미국 고용 > wp', 'retailWrap'); chkHas('임금→물가 > 단계별 표', 'retailWrap', '단계별 수치');

  // nav 에 나와야 할 지표가 빠지지 않았는지
  const src = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
  const own = (src.match(/own: \[(.*?)\]/s) || [, ''])[1].match(/'([^']+)'/g) || [];
  const must = ['kr_gdp_real', 'kr_cpi', 'kr_cpi_core', 'kr_retail'];
  const swallowed = must.filter(id => own.includes(`'${id}'`));
  console.log('\n  nav 흡수 점검 —', swallowed.length ? '⚠ 메뉴에서 사라짐: ' + swallowed.join(', ')
    : '공용 지표가 카드 메뉴에 흡수되지 않음 OK');
  if (swallowed.length) fail++;

  // nav 버튼이 실제로 만들어졌는지 (IIFE 가 eval 시점에 이미 돌았다)
  await new Promise(r => setTimeout(r, 200));
  const btns = [...w.document.querySelectorAll('nav button')].map(b => b.textContent.trim());
  console.log('\n  nav 버튼 ' + btns.length + '개');
  const wantBtn = ['유가 흐름', '소비·신용', '소매판매', '카드사용액', '국내총생산', '주간 아파트 매매&전세 동향'];
  wantBtn.forEach(t => {
    const ok = btns.some(b => b === t || b.indexOf(t) === 0);
    if (!ok) fail++;
    console.log('    ' + (ok ? '있음  ' : '⚠ 없음 ') + t);
  });

  // GDP: 4개 조합 전환 + 순수출 파생
  for (const key of ['real|q', 'nominal|q', 'real|a', 'nominal|a']) {
    const id = ev(`GDP.id['${key}']`);
    await ev(`select('${id}')`);
    const has = ev(`current.series.some(x => x.name === '순수출 (수출 − 수입)')`);
    const sw = w.document.getElementById('gdpSwitch').style.display;
    const ok = has && sw === 'flex';
    if (!ok) fail++;
    console.log('  GDP ' + key.padEnd(11) + (ok ? '  OK' : '  ⚠ 순수출=' + has + ' 전환바=' + sw));
  }

  console.log(fail ? `\n실패 ${fail}건` : '\n전부 통과');
  process.exit(fail ? 1 : 0);
})().catch(e => { console.log('ERR', e.message, '\n', e.stack.split('\n').slice(0, 3).join('\n')); process.exit(1); });

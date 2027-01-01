// Bull Box 컵앤핸들 판정 점검. 화면(docs/bullbox/index.html) 안의 판정 코드를 그대로 꺼내 쓴다.
//   node tools/bull_cup.js              만든 모양으로 자체 점검 + data/bull_price.json 에서 현재 해당 종목 출력
//   node tools/bull_cup.js --scan       전 종목 판정. bull_all.py 전용
//   node tools/bull_cup.js --history    전 종목의 과거 돌파 신호와 20·60거래일 뒤 성과 (bull_all.json.gz 필요)
//   node tools/bull_cup.js --signals 폴더   긴 과거 시세에서 돌파 신호만 뽑기. bull_cup_bt.py 전용
const fs = require('fs'), path = require('path'), root = path.join(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'docs/bullbox/index.html'), 'utf8');
const src = html.slice(html.indexOf('/* 컵앤핸들 판정'), html.indexOf('/* 판정 끝 */'));
const { cupFind, cupAt, CUP } = new Function(src + ';return {cupFind,cupAt,CUP}')();

// 전 종목 판정(tools/bull_all.py 가 부른다): 표준입력 {코드: [[시,고,저,종,거래량], ...]} → 표준출력 [{code, p}]
if (process.argv.includes('--scan')) {
  const S = JSON.parse(fs.readFileSync(0, 'utf8')), out = [];
  for (const code in S) {
    const p = cupFind(S[code].map(b => ({ o: b[0], h: b[1], l: b[2], c: b[3], v: b[4] })));
    if (p) out.push({ code, p });
  }
  process.stdout.write(JSON.stringify(out));
  return;
}

// 긴 과거 백테스트(tools/bull_cup_bt.py 가 부른다): bars.bin(시,고,저,종,거래량 Float64)·segs.json([시작, 개수]) → [구간, i, 기준가, 거래량배수, 미달 수, 컵깊이, 핸들깊이]
// i 는 돌파일. 판정에는 i-1 까지의 봉만, 돌파 확인에는 i 의 종가·거래량만 쓴다. 거르는 조건은 cupFind 의 '돌파'와 같다.
if (process.argv.includes('--signals')) {
  const dir = process.argv[process.argv.indexOf('--signals') + 1], raw = fs.readFileSync(path.join(dir, 'bars.bin'));
  const F = new Float64Array(raw.buffer, raw.byteOffset, raw.length / 8), out = [];
  JSON.parse(fs.readFileSync(path.join(dir, 'segs.json'), 'utf8')).forEach(([from, n], g) => {
    const A = [];
    for (let i = 0; i < n; i++) { const k = (from + i) * 5; A.push({ o: F[k], h: F[k + 1], l: F[k + 2], c: F[k + 3], v: F[k + 4] }); }
    for (let i = 80; i < n; i++) {
      if (A[i].c <= A[i - 1].c) continue;
      let skip = false, v = 0;
      for (let j = i - CUP.hmin; j < i; j++) if (A[j].h >= A[i].c) { skip = true; break; }
      for (let j = i - 4; j <= i && !skip; j++) if (!A[j].v) skip = true;
      if (skip) continue;
      const p = cupAt(A, i - 1); if (!p || !p.hand || A[i].c <= p.piv || A[i - 1].c > p.piv) continue;
      for (let j = i - 50; j < i; j++) v += A[j].v;
      out.push([g, i, p.piv, A[i].v / (v / 50), p.miss.length, p.dep, p.hd]);
    }
  });
  fs.writeFileSync(path.join(dir, 'signals.json'), JSON.stringify(out));
  console.log('신호', out.length);
  return;
}

// 자체 점검: 60 → 100 상승, 60일 동안 depth 만큼 U자, 핸들 8일, (선택) 돌파
function made({ depth = .25, v = false, handle = .06, out = 0 } = {}) {
  const c = [];
  for (let i = 0; i < 60; i++) c.push(60 + 40 * i / 59);
  for (let i = 1; i <= 60; i++) { const x = i / 30 - 1; c.push(100 * (1 - depth * (v ? Math.max(0, 1 - Math.abs(x) * 4) : 1 - x * x))); }
  for (let i = 1; i <= 8; i++) c.push(100 * (1 - handle * Math.sin(Math.PI * i / 9)));
  if (out) c.push(103);
  return c.map((x, i) => ({ d: String(i), o: x, h: x * 1.002, l: x * .998, c: x, v: i > 120 && i < 128 ? 60 : i === 128 ? 100 * out : 100 }));
}
const want = [['핸들 형성', {}, 'hand', 0], ['거래량 실린 돌파', { out: 2 }, 'out', 0], ['거래량 없는 돌파', { out: 1 }, 'out', 1],
  ['깊은 컵', { depth: .42 }, 'hand', 1], ['너무 깊은 컵', { depth: .6 }, null], ['얕은 컵', { depth: .06 }, null], ['뾰족한 V자', { v: true }, null], ['깊은 핸들', { handle: .25 }, null]];
let bad = 0;
for (const [name, o, st, miss] of want) {
  const r = cupFind(made(o)), ok = (r ? r.st : null) === st && (!r || r.miss.length === miss);
  if (!ok) { bad++; console.log('[FAIL]', name, r); }
}
console.log(`자체 점검 ${want.length - bad}/${want.length}`);

const file = path.join(root, 'data/bull_price.json');
if (fs.existsSync(file)) {
  const p = JSON.parse(fs.readFileSync(file, 'utf8')).p, P = {};
  for (const n in p) P[n] = Object.entries(p[n]).map(([d, b]) => ({ d, o: b[0], h: b[1], l: b[2], c: b[3], v: b[4] }));
  const pc = x => (x * 100).toFixed(1) + '%';
  for (const n in P) {
    const A = P[n], x = cupFind(A);
    if (x) console.log(x.st.padEnd(5), n, `왼쪽 ${A[x.l].d} 바닥 ${A[x.b].d} 오른쪽 ${A[x.r].d} 깊이 ${pc(x.dep)} 핸들 ${pc(x.hd)} 기준가 ${x.piv} 현재 ${pc(x.now)}`, '미달:', x.miss.join(', ') || '없음');
  }
}

// 돌파 뒤 성과: 전 종목 보관분(data/bull_all.json.gz)에서 돌파일마다 20·60거래일 뒤 등락률을 같은 날 전 종목 중앙값과 견준다.
// 지금 상장된 종목만 있어 상장폐지된 곳은 빠진다(실제보다 좋게 나올 수 있다).
const all = path.join(root, 'data/bull_all.json.gz');
if (process.argv.includes('--history') && fs.existsSync(all)) {
  const { days, s: S } = JSON.parse(require('zlib').gunzipSync(fs.readFileSync(all))), D = days.length;
  const mid = a => a.length ? a.slice().sort((x, y) => x - y)[a.length >> 1] : NaN, T = Object.values(S).map(e => ({ n: e.n, k: D - e.p.length, A: e.p.map(b => ({ o: b[0], h: b[1], l: b[2], c: b[3], v: b[4] })) }));
  const at = (t, d, n) => { const i = d - t.k, a = t.A[i], b = t.A[i + n]; return a && b ? b.c / a.c - 1 : null; }, memo = {};
  const base = (d, n) => memo[d + '/' + n] ??= mid(T.map(t => at(t, d, n)).filter(x => x != null));
  const sig = [];
  for (const t of T) {
    const A = t.A; let last = -99;
    for (let i = 80; i < A.length; i++) {
      if (i - last < 20 || !A[i].v) continue;
      let hi = 0; for (let j = i - CUP.hmin; j < i; j++) hi = Math.max(hi, A[j].h);
      if (A[i].c <= hi || A[i].c <= A[i - 1].c) continue;
      const p = cupAt(A, i - 1); if (!p || !p.hand || A[i].c <= p.piv || A[i - 1].c > p.piv) continue;
      let v = 0; for (let j = i - 50; j < i; j++) v += A[j].v;
      last = i; const vol = A[i].v / (v / 50) >= CUP.vol, d = i + t.k; let stop = false;
      for (let j = i + 1; j <= i + 60 && j < A.length; j++) if (A[j].c < p.piv * (1 - CUP.stop)) { stop = true; break; }
      sig.push({ d, vol, full: vol && !p.miss.length, stop, r20: at(t, d, 20), r60: at(t, d, 60) });
    }
  }
  const P = x => (x * 100).toFixed(1) + '%';
  console.log(`돌파 신호 ${sig.length}번 (${days[0]}~${days[D - 1]}, ${T.length}종목)`);
  for (const [name, f] of [['전체', x => true], ['거래량 실림', x => x.vol], ['거래량 부족', x => !x.vol], ['모든 기준 충족', x => x.full]]) for (const n of [20, 60]) {
    const a = sig.filter(x => f(x) && x['r' + n] != null), g = a.map(x => x['r' + n]), e = a.map(x => x['r' + n] - base(x.d, n));
    console.log(name, n + '일 뒤', a.length + '번', '중앙값', P(mid(g)), '평균', P(g.reduce((p, c) => p + c, 0) / g.length), '오른 비율', P(g.filter(x => x > 0).length / g.length),
      '| 같은 날 전 종목 중앙값 대비', P(mid(e)), '이긴 비율', P(e.filter(x => x > 0).length / e.length), n === 60 ? '| 60일 안에 -8% 손절 ' + P(a.filter(x => x.stop).length / a.length) : '');
  }
}
process.exit(bad ? 1 : 0);

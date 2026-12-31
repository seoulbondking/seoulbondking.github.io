// Bull Box 컵앤핸들 판정 점검. 화면(docs/bullbox/index.html) 안의 판정 코드를 그대로 꺼내 쓴다.
//   node tools/bull_cup.js              만든 모양으로 자체 점검 + data/bull_price.json 에서 현재 해당 종목 출력
//   node tools/bull_cup.js --history    지난 1년의 날짜별로 되돌려 보며 돌파 신호와 20거래일 뒤 등락률 출력
const fs = require('fs'), path = require('path'), root = path.join(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'docs/bullbox/index.html'), 'utf8');
const src = html.slice(html.indexOf('/* 컵앤핸들 판정'), html.indexOf('/* 판정 끝 */'));
const { cupFind } = new Function(src + ';return {cupFind}')();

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
  if (process.argv.includes('--history')) for (const n in P) {
    const A = P[n];
    for (let e = 120; e < A.length; e++) {
      const x = cupFind(A.slice(0, e + 1));
      if (x && x.st === 'out' && x.t === e) console.log('돌파', A[e].d, n, '20일 뒤', A[e + 20] ? pc(A[e + 20].c / A[e].c - 1) : '아직', '미달:', x.miss.join(', ') || '없음');
    }
  }
}
process.exit(bad ? 1 : 0);

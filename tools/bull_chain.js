/* 반도체 밸류체인 자료(docs/bullbox/chain.js) 점검.  node tools/bull_chain.js [기업 목록 json]
 * 모든 칸에 설명이 있고 기업이 하나 이상인지, 없는 칸을 가리키지 않는지 본다. 목록(["삼성전자",...])을 주면 빠지거나 남는 기업도 찾는다. */
const fs = require('fs'), path = require('path');
const src = path.resolve(__dirname, '../docs/bullbox/chain.js');
const bad = [], text = fs.readFileSync(src, 'utf8'), C = require(src);
const names = [...text.slice(text.indexOf('\nfirms:{')).matchAll(/'([^']+)':\[\[/g)].map(m => m[1]);
for (const n of new Set(names)) if (names.filter(x => x === n).length > 1) bad.push('두 번 적힌 기업: ' + n);
for (const k in C.cells) { const c = C.cells[k]; if (!c.t || !c.d || !c.u || c.at == null) bad.push('설명이 빠진 칸: ' + k); if (!c.f.length) bad.push('빈 칸: ' + k); if (new Set(c.f).size !== c.f.length) bad.push('한 칸에 겹친 기업: ' + k); }
if (process.argv[2]) {
  const L = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  for (const n of L) if (!C.firms[n]) bad.push('자리가 없는 기업: ' + n);
  for (const n in C.firms) if (!L.includes(n)) bad.push('목록에 없는 기업: ' + n);
}
console.log('칸', Object.keys(C.cells).length, '기업', Object.keys(C.firms).length, bad.length ? bad.join('\n') : '이상 없음');
process.exit(bad.length ? 1 : 0);

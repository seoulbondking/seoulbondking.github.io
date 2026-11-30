"""미국 CPI 기여도 — 화면의 차트(위)와 표(아래)가 왜 다른 숫자를 내는지 확인.

    python tools/cpi_ctb_check.py [YYYY-MM]

차트: 계절조정(CUSR) 지수, 가중치를 시작월 가격으로 갱신(s_i(p)) → 막대 합 = 선
표  : 원계열(CUUR) 지수, 가중치 = 2025년 12월 RI 고정 → 기여도 = RI × 변화율
"""
import json, re, sys
sys.stdout.reconfigure(encoding='utf-8')
D = 'docs/data/'
ri_txt = open(D + 'us_cpi_weights.js', encoding='utf-8').read()
W = json.loads(ri_txt[ri_txt.index('{'):ri_txt.rindex('}') + 1])
RI, ASOF = W['ri'], W['asof']


def load(fn):
    d = json.load(open(D + fn, encoding='utf-8'))
    return {re.sub(r'\s*\(.*?코드.*?\)$', '', s['name']): {p['d'][:7]: p['v'] for p in s['data']} for s in d['series']}


SA, NSA = load('us_cpi.json'), load('us_cpi_nsa.json')
m = sys.argv[1] if len(sys.argv) > 1 else max(SA['CPI'])
p = f'{int(m[:4]) - 1}{m[4:]}'
a0 = ASOF[:7]
yoy = lambda M, n: (M[n][m] / M[n][p] - 1) * 100
print(f'{m} (가중치 기준 {ASOF})\n')
print('① 전년비 자체')
for n in ('CPI', 'Core CPI'):
    print(f'  {n:9} 계절조정 {yoy(SA, n):.2f}%   원계열 {yoy(NSA, n):.2f}%')
print('\n② 표 방식: RI(고정) × 원계열 변화율  → 헤드라인에 대한 기여도(%p)')
parts = ['식료품', '에너지', 'Core CPI']
tot = 0
for n in ['CPI'] + parts:
    v = RI[n] / 100 * yoy(NSA, n)
    if n != 'CPI': tot += v
    print(f'  {n:9} RI {RI[n]:6.2f}  기여 {v:.2f}')
print(f'  식료품+에너지+Core 합 {tot:.2f}  vs CPI {yoy(NSA, "CPI"):.2f}')
print('\n③ 차트 방식: 가중치를 시작월 가격으로 갱신 s_i(p) × 계절조정 변화율')
tot = 0
for n in parts:
    s = RI[n] / RI['CPI'] * (SA[n][p] / SA[n][a0]) / (SA['CPI'][p] / SA['CPI'][a0])
    v = s * yoy(SA, n); tot += v
    print(f'  {n:9} 갱신 비중 {s*100:6.2f}  기여 {v:.2f}')
print(f'  합 {tot:.2f}  vs CPI {yoy(SA, "CPI"):.2f}')
print('\n④ 표를 갱신 가중치로 바꾸면 (원계열)')
tot = 0
for n in parts:
    s = RI[n] / RI['CPI'] * (NSA[n][p] / NSA[n][a0]) / (NSA['CPI'][p] / NSA['CPI'][a0])
    v = s * yoy(NSA, n); tot += v
    print(f'  {n:9} 갱신 비중 {s*100:6.2f}  기여 {v:.2f}')
print(f'  합 {tot:.2f}  vs CPI {yoy(NSA, "CPI"):.2f}')
print('\n⑤ 1월 개편을 안 걸치는 구간 (2026-01 → 해당월, 원계열, 갱신 가중치)')
p2 = '2026-01'; tot = 0
for n in parts:
    s = RI[n] / RI['CPI'] * (NSA[n][p2] / NSA[n][a0]) / (NSA['CPI'][p2] / NSA['CPI'][a0])
    tot += s * (NSA[n][m] / NSA[n][p2] - 1) * 100
print(f'  합 {tot:.3f}  vs CPI {(NSA["CPI"][m] / NSA["CPI"][p2] - 1) * 100:.3f}')

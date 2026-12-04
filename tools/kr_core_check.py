"""국내 근원 CPI(식료품·에너지 제외) 전년비를 품목 기여도로 분해한다.

  python tools/kr_core_check.py            # 최신월
  python tools/kr_core_check.py 2026-11    # 지정월

기여도 = 갱신 가중치 × 품목 전년비.
  갱신 가중치 share_i,p = w_i·(I_i,p / I_i,L) / Σ_j w_j·(I_j,p / I_j,L),  L = 가중치 연결월(2022-12), p = 1년 전
  (2022년 가중치, 2020=100 지수. 고정 가중치를 그대로 쓰면 합이 근원 전년비와 어긋난다.)
품목 → 묶음은 cpi_struct.js 계층(공업제품 하위·집세·공공서비스·개인서비스(외식/외식제외))을 쓴다.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = "2022-12"


def load(name):
    d = json.load(open(ROOT / "docs" / "data" / f"{name}.json", encoding="utf-8"))
    return {s["name"]: {p["d"][:7]: p["v"] for p in s["data"]} for s in d["series"]}


def ym(d, k):
    y, m = int(d[:4]), int(d[5:7]) + k
    while m <= 0:
        y, m = y - 1, m + 12
    while m > 12:
        y, m = y + 1, m - 12
    return f"{y}-{m:02d}"


def main():
    st = json.loads((ROOT / "docs/data/cpi_struct.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    items = load("kr_cpi_items")
    core = load("kr_cpi_core")
    head = load("kr_cpi")["총지수"]
    C = next(v for k, v in core.items() if k.startswith("식료품 및 에너지제외"))
    FE = next(v for k, v in core.items() if k == "식료품 및 에너지")
    t = sys.argv[1] if len(sys.argv) > 1 else max(C)

    # 품목 → 묶음 (lv2 이하 경로)
    path, grp = [], {}
    for x in st:
        path = path[:x["lv"]] + [x["n"]]
        if not x["agg"] and x.get("core"):
            p = path[1:-1]
            g = p[1] if len(p) > 1 else p[0]
            if g == "개인서비스" and len(p) > 2:
                g = "개인서비스·" + p[2]
            grp[x["n"]] = (g, x["w22"])

    yoy = lambda m, d: (m[d] / m[ym(d, -12)] - 1) * 100 if m.get(d) and m.get(ym(d, -12)) else None

    print("== 헤드라인 vs 근원 (전년비 %) ==")
    print("월        헤드라인  근원   식료품·에너지  근원−헤드라인")
    for k in range(-12, 1):
        d = ym(t, k)
        h, c, f = yoy(head, d), yoy(C, d), yoy(FE, d)
        if h is None:
            continue
        print(f"{d}   {h:5.2f}   {c:5.2f}   {f:6.2f}        {c - h:+.2f}")

    def contrib(d):
        p = ym(d, -12)
        sh, out = {}, {}
        for n, (g, w) in grp.items():
            m = items.get(n)
            if not m or not m.get(p) or not m.get(LINK) or not m.get(d):
                continue
            sh[n] = w * m[p] / m[LINK]
        tot = sum(sh.values())
        for n, s in sh.items():
            m = items[n]
            out[n] = s / tot * (m[d] / m[p] - 1) * 100
        return out

    cur, prv = contrib(t), contrib(ym(t, -1))
    print(f"\n== {t} 근원 전년비 {yoy(C, t):.2f}% 기여도 분해 (전월 {ym(t, -1)}: {yoy(C, ym(t, -1)):.2f}%) ==")
    print(f"품목 기여 합 {sum(cur.values()):.2f} (전월 {sum(prv.values()):.2f}) — 공표 근원과의 차이는 반올림·연결 오차")
    G = {}
    for n, v in cur.items():
        g = grp[n][0]
        a = G.setdefault(g, [0, 0, 0])
        a[0] += v
        a[1] += prv.get(n, 0)
        a[2] += grp[n][1]
    print("\n묶음                가중치   기여(%p)  전월    변화")
    for g, (a, b, w) in sorted(G.items(), key=lambda x: -x[1][0]):
        print(f"{g:<16} {w:7.1f}   {a:6.2f}  {b:6.2f}  {a - b:+.2f}")

    print("\n전월 대비 기여 변화 상위 (근원 가속 요인)")
    dl = sorted(((cur[n] - prv.get(n, 0), n) for n in cur), reverse=True)
    for v, n in dl[:15]:
        m = items[n]
        print(f"  {n:<14} {grp[n][0]:<12} 변화 {v:+.3f}  기여 {cur[n]:.3f}  전년비 {yoy(m, t):6.1f}% (전월 {yoy(m, ym(t, -1)) or 0:6.1f}%)  전월비 {(m[t] / m[ym(t, -1)] - 1) * 100:+.1f}%  작년 같은달 전월비 {(m[ym(t, -12)] / m[ym(t, -13)] - 1) * 100:+.1f}%")
    print("\n둔화 요인 상위")
    for v, n in dl[-8:][::-1]:
        print(f"  {n:<14} {grp[n][0]:<12} 변화 {v:+.3f}  기여 {cur[n]:.3f}  전년비 {yoy(items[n], t):6.1f}%")
    print("\n기여 상위 (수준)")
    for n, v in sorted(cur.items(), key=lambda x: -x[1])[:15]:
        print(f"  {n:<14} {grp[n][0]:<12} 기여 {v:.3f}  전년비 {yoy(items[n], t):6.1f}%  가중치 {grp[n][1]}")

    # 근원 전월비: 올해 vs 작년 같은 달 (기저효과)
    print("\n근원 전월비 (%) 올해 vs 1년 전")
    for k in range(-5, 1):
        d = ym(t, k)
        a = (C[d] / C[ym(d, -1)] - 1) * 100
        b = (C[ym(d, -12)] / C[ym(d, -13)] - 1) * 100
        print(f"  {d}: {a:+.2f}   (1년 전 {b:+.2f})")


if __name__ == "__main__":
    main()

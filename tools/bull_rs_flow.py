"""RS 와 외국인·기관 수급을 함께 보면 이후 성과가 나은지 확인하고, 지금 조건에 맞는 Bull Box 국내 기업을 뽑는다.

    pip install pandas pyarrow numba
    python tools/bull_rs_flow.py 폴더           폴더는 bull_cup_bt.py 와 같은 것(시세). 과거 성과
    python tools/bull_rs_flow.py --now          지금 조건에 맞는 기업 표

수급은 JM PC 보관분만 쓴다(새로 받지 않음): data/bull_hist.json.gz(과거), data/bull_flow.json(최근 60일).
'샀다' = 기간 순매수 합계 ÷ 거래대금 1% 이상(#pair 와 같음). 매수는 다음 거래일 시가, 비교는 같은 날 Bull Box 기업 평균.
Bull Box 목록은 2026년 말에 고른 것이라 수익률 자체는 부풀려져 있다. 같은 날 평균과의 차이만 본다.
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
MIN, AMT = 0.01, 50e8                    # 20일 평균 거래대금 50억원 이상만


def past(d):
    import pandas as pd
    from tools import bull_cup_bt as bt
    from tools.bull_cup_rs import add_rs, diff
    a, days, _, _ = bt.build(d)
    add_rs(a)
    h = json.loads(gzip.open(ROOT / "data" / "bull_hist.json.gz", "rt", encoding="utf-8").read())
    f = pd.DataFrame([(c, x, v[1], v[2]) for c, e in h.items() for x, v in e["f"].items()], columns=["Code", "Date", "fr", "og"])
    f["Date"] = pd.to_datetime(f.Date).astype(a.Date.dtype)
    g = a.groupby("g", sort=False)
    for n in (20, 60):
        a[f"ma{n}"] = g.c.transform(lambda x: x.rolling(n).mean())
    a["r20"] = a.c / g.c.shift(20) - 1
    a = a.merge(f, on=["Code", "Date"], how="left")
    g = a.groupby("g", sort=False)
    for n in (5, 20):
        s = g.Amount.transform(lambda x: x.rolling(n).sum()) / 1e8
        for k in ("fr", "og"):
            a[f"{k}{n}"] = g[k].transform(lambda x: x.rolling(n).sum()) / s
    a = a[a.fr20.notna() & a.og20.notna() & (a.amt20 >= AMT) & a.rs.notna()].copy()
    print(f"{a.Date.min():%Y-%m-%d}~{a.Date.max():%Y-%m-%d}, {a.Code.nunique()}개 기업, 하루 평균 {len(a) / a.t.nunique():.0f}개")
    rng = np.random.default_rng(0)
    hi, up = a.rs >= 80, (a.c > a.ma20) & (a.c > a.ma60)
    for hold in (20, 60):
        r = a[f"r_{hold}일 보유"]
        e = r - r.groupby(a.t).transform("mean")
        print(f"\n[{hold}거래일 보유] 묶음: 같은 날 평균 대비(95% 구간), 중앙값 대비, 하루 평균 종목 수")

        def row(name, m):
            # 날마다 평균을 낸 뒤 달 단위로 다시 뽑는다(같은 날 종목은 함께 움직인다)
            x = e[m].groupby(a.t[m]).mean().dropna()
            mo = days[x.index].astype("M8[M]").astype(int)
            q = np.unique(mo, return_inverse=True)[1]
            lo, hi_ = bt.boot(x.values, mo, rng)
            print(f"  {name:38s} {x.mean():+6.2%} ({lo:+.2%}~{hi_:+.2%}) 중앙값 {e[m].median():+6.2%} 하루 {m.sum() / max(1, a.t[m].nunique()):.1f}개, {q.max() + 1}달")

        row("RS 80 이상", hi)
        row("RS 80 미만", ~hi)
        for n in (5, 20):
            F, O = a[f"fr{n}"], a[f"og{n}"]
            both = (F >= MIN) & (O >= MIN)
            row(f"함께 매수 {n}일", both)
            row(f"RS 80 + 함께 매수 {n}일", hi & both)
            row(f"RS 80 + 외국인 매수 {n}일", hi & (F >= MIN))
            row(f"RS 80 + 기관 매수 {n}일", hi & (O >= MIN))
            row(f"RS 80 + 둘 다 안 삼 {n}일", hi & (F < MIN) & (O < MIN))
        b = hi & (a.fr20 >= MIN) & (a.og20 >= MIN)
        row("RS 80 + 20일 50% 넘게 급등", hi & (a.r20 >= .5))
        row("RS 80 + 함께 매수 20일 + 평균선 위·급등 제외", b & up & (a.r20 < .5))
        row("RS 80 + 평균선 위·급등 제외(수급 안 봄)", hi & up & (a.r20 < .5))


def now():
    from tools import bull_all as b
    arc = b.load(b.ARCHIVE)
    R, flow = b.rs(arc)["s"], json.loads((ROOT / "data" / "bull_flow.json").read_text(encoding="utf-8"))
    names = json.loads((ROOT / "tools" / "bull_codes.json").read_text(encoding="utf-8"))
    out, step = [], {k: 0 for k in ("수급 있음", "거래대금", "RS 80", "20·60일선 위", "급등 제외")}
    for c, v in flow.items():
        e = arc["s"].get(c)
        if not e or arc["days"][-1] not in v:
            continue
        p = dict(zip(arc["days"][-len(e["p"]):], e["p"]))
        x = [q[3] for q in e["p"]]
        amt = {d: q[3] * q[4] / 1e8 for d, q in p.items()}
        ds = arc["days"]
        s = {}
        for n in (5, 20, 60):
            w = [d for d in ds[-n:] if d in v]
            if len(w) >= n * .9:
                t = sum(amt[d] for d in w)
                s[n] = [sum(v[d][i] for d in w) for i in (1, 2)] + [sum(v[d][i] for d in w) / t for i in (1, 2)]
        step["수급 있음"] += 1
        ok = [sum(list(amt.values())[-20:]) / 20 >= AMT / 1e8, c in R and R[c][0] >= 80, len(x) > 60 and x[-1] > sum(x[-20:]) / 20 and x[-1] > sum(x[-60:]) / 60, len(x) > 20 and x[-1] / x[-21] < 1.5]
        for k, n in enumerate(list(step)[1:]):
            step[n] += all(ok[:k + 1])
        if all(ok) and 20 in s:
            out.append((c, names[c], R[c][0], R[c][1], x[-1], x[-1] / x[-6] - 1, x[-1] / x[-21] - 1, x[-1] / max(q[1] for q in e["p"][-250:]) - 1, sum(list(amt.values())[-20:]) / 20, e["cap"] / 1e8, s))
    print(arc["days"][-1], step)
    tag = lambda s, n: "함께" if min(s[n][2:]) >= MIN else "외" if s[n][2] >= MIN else "기" if s[n][3] >= MIN else "-"
    out.sort(key=lambda r: (tag(r[-1], 20) != "함께", -r[2]))
    for c, n, r, r0, px, r5, r20, hi, amt, cap, s in out:
        f = " ".join(f"{k}일 외{s[k][0]:+.0f}({s[k][2]:+.1%}) 기{s[k][1]:+.0f}({s[k][3]:+.1%})" for k in s)
        print(f"{tag(s, 20):2s}/{tag(s, 5):2s} {c} {n} RS {r}({r0}) {px:,.0f} 5일 {r5:+.0%} 20일 {r20:+.0%} 고점 {hi:+.0%} 대금 {amt:.0f} 시총 {cap:,.0f} | {f}")


if __name__ == "__main__":
    now() if "--now" in sys.argv else past(Path(sys.argv[1]).resolve())

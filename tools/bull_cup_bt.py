"""Bull Box 컵앤핸들 백테스트. 상장폐지 종목까지 넣은 2010년 이후 국내 전 종목.

    pip install pandas pyarrow numba
    python tools/bull_cup_bt.py 폴더        폴더에 marcap-2008.parquet ~ 를 둔다(없으면 받는다)

시세: github.com/FinanceData/marcap (날짜마다 그날 상장돼 있던 전 종목). 수정주가는 bull_all.py 와 같은 방법.
판정: 화면 코드(cupAt)를 node 로 그대로 돌린다(bull_cup.js --signals).
매매: 돌파한 날 종가로 확인하고 다음 거래일 시가에 산다. 그날 거래정지거나 상한가에 묶였으면 못 산 것으로 친다.
      팔 날에 거래정지면 풀리는 날 종가, 상장폐지면 마지막 거래 종가에 판다.
비교: 같은 날 같은 조건으로 산 다른 종목. 배당은 양쪽 모두 뺐다. 비용은 사고팔 때 합쳐 COST.
"""
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

import numba as nb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
URL = "https://raw.githubusercontent.com/FinanceData/marcap/HEAD/data/marcap-{}.parquet"
YEARS = range(2008, 2027)
START = np.datetime64("2010-01-01")
COST = 0.005
LIQ = 10e8                               # 20일 평균 거래대금 10억원
RULES = {"20일 보유": (20, 0, 0, 0), "60일 보유": (60, 0, 0, 0), "120일 보유": (120, 0, 0, 0),
         "-8% 손절·+20% 익절(최장 120일)": (120, .08, .20, 0), "-8% 손절·50일선 이탈(최장 250일)": (250, .08, 0, 1)}


def prepare(d):
    fr = []
    for y in YEARS:
        f = d / f"marcap-{y}.parquet"
        if not f.exists():
            urllib.request.urlretrieve(URL.format(y), f)
        a = pd.read_parquet(f, columns=["Code", "Name", "Market", "Open", "High", "Low", "Close", "Changes", "Volume", "Amount", "Marcap", "Date"])
        fr.append(a[a.Market.isin(["KOSPI", "KOSDAQ", "KOSDAQ GLOBAL"]) & a.Code.str.endswith("0") & ~a.Name.str.contains("스팩") & (a.Close > 0)])
    a = pd.concat(fr).drop_duplicates(["Code", "Date"]).sort_values(["Code", "Date"], kind="stable").reset_index(drop=True)
    days = np.sort(a.Date.unique())
    a["t"] = np.searchsorted(days, a.Date.values)
    new = (a.Code != a.Code.shift()) | (a.t - a.t.shift() > 20)          # 한 달 넘게 목록에서 사라졌으면 다른 구간
    a["g"] = new.cumsum() - 1
    ref, prev = a.Close - a.Changes, a.Close.shift()
    f = np.where(~new & ((ref - prev).abs() >= .5) & (ref > 0), ref / prev, 1.0)
    # 거래정지 뒤 감자 비율이 '대비'에 반영되지 않은 채 재개된 몇 곳(1원 → 67,000원)은 그날 등락을 0 으로 본다
    odd = ~new & (a.Volume.shift() == 0) & (a.Close / np.where(ref > 0, ref, prev) > 3)
    f = np.where(odd, a.Close / prev, f)
    ref = ref.where(~odd, a.Close)
    a["ret"] = np.where(new, 0, a.Close / np.where(ref > 0, ref, prev) - 1)
    # 뒤에서부터 곱해 마지막 날에 맞춘다: i 의 배수 = i 뒤에 일어난 조정의 곱
    lf = pd.Series(np.log(f)).groupby(a.g)
    a["f"] = np.exp(lf.transform("sum") - lf.cumsum())
    for c in ("Open", "High", "Low"):
        a[c] = np.where(a[c] > 0, a[c], a.Close)
    a.attrs = {}
    return a, days, f


@nb.njit(parallel=True)
def trade(o, h, l, c, v, ma, end, alive, cap, stop, take, trail):
    """날마다 '오늘 신호, 내일 시가 매수' 수익률과 판 날. 못 사거나 결과가 아직 없으면 nan."""
    n = len(o)
    r, x = np.full(n, np.nan), np.full(n, -1)
    for i in nb.prange(n):
        e, b = end[i], i + 1
        if b >= e or v[b] == 0 or (h[b] == l[b] and o[b] / c[i] > 1.14):
            continue
        p, j, got = o[b], b, 0.0
        while True:
            if j >= e:                   # 구간 끝: 상장폐지면 마지막 종가, 아직 상장 중이면 결과 없음
                if not alive[i]:
                    got, j = c[e - 1], e - 1
                break
            if v[j] > 0:
                if stop > 0 and l[j] <= p * (1 - stop):
                    got = min(o[j], p * (1 - stop)); break
                if take > 0 and h[j] >= p * (1 + take):
                    got = max(o[j], p * (1 + take)); break
                if (trail and j > b and c[j] < ma[j]) or j - b >= cap - 1:
                    got = c[j]; break
            j += 1
        if got > 0:
            r[i], x[i] = got / p - 1, j
    return r, x


def build(d):
    a, days, f = prepare(d)
    c = (a.Close * a.f).values
    A = {k: (a[n] * a.f).values for k, n in zip("ohl", ("Open", "High", "Low"))}
    size = a.groupby("g").size().values
    start = np.r_[0, size.cumsum()[:-1]]
    np.column_stack([A["o"], A["h"], A["l"], c, a.Volume / a.f]).astype("f8").tofile(d / "bars.bin")
    (d / "segs.json").write_text(json.dumps([[int(x), int(y)] for x, y in zip(start, size)]))
    subprocess.run(["node", str(ROOT / "tools" / "bull_cup.js"), "--signals", str(d)], check=True)
    s = pd.DataFrame(json.loads((d / "signals.json").read_text()), columns=["g", "i", "piv", "vr", "miss", "dep", "hd"])
    s["k"] = start[s.g] + s.i
    g = a.groupby("g", sort=False)
    a["c"], a["o"] = c, A["o"]
    a["amt20"] = g.Amount.transform(lambda x: x.rolling(20).mean())
    a["hi60"] = g.c.transform(lambda x: x.shift().rolling(60).max())
    a["v50"] = (a.Volume / a.f).groupby(a.g).transform(lambda x: x.shift().rolling(50).mean())
    a["vr"] = a.Volume / a.f / a.v50
    a["pc"] = g.c.shift()
    a["age"] = g.cumcount()
    a["mom"] = a.c / g.c.shift(120) - 1
    ma = g.c.transform(lambda x: x.rolling(50).mean()).values
    end, alive = (start + size)[a.g], (a.t.values[start + size - 1] == len(days) - 1)[a.g]
    for n, (cap, st, tk, tr) in RULES.items():
        a["r_" + n], a["x_" + n] = trade(A["o"], A["h"], A["l"], c, a.Volume.values, np.nan_to_num(ma), end, alive, cap, st, tk, tr)
    # 시장: 전날 시가총액으로 가중한 등락률(코스피+코스닥). 배당 제외
    w = g.Marcap.shift()
    m = pd.DataFrame({"t": a.t, "w": w, "x": w * a.ret}).dropna().groupby("t").sum()
    idx = (1 + (m.x / m.w).reindex(range(len(days))).fillna(0)).cumprod()
    return a, days, s, idx


def boot(x, month, rng, n=2000):
    """평균의 95% 구간. 같은 달 신호는 같이 움직이므로 달 단위로 다시 뽑는다."""
    u, k = np.unique(month, return_inverse=True)
    S, N = np.bincount(k, x), np.bincount(k)
    j = rng.integers(0, len(u), (n, len(u)))
    return np.percentile(S[j].sum(1) / N[j].sum(1), [2.5, 97.5])


def line(a, k, rule, base, rng):
    """신호 k 들의 성과 한 줄. r = 비용 뺀 수익, e = 같은 날 전 종목 평균 대비."""
    r = a["r_" + rule].values[k]
    ok = ~np.isnan(r)
    k, r = k[ok], r[ok]
    e = r - base[rule][a.t.values[k]]
    lo, hi = boot(e, a.Date.values[k].astype("M8[M]").astype(int), rng)
    net = r - COST
    return {"번": len(r), "평균": net.mean(), "중앙값": np.median(net), "이익 비율": (net > 0).mean(), "초과 평균": e.mean(), "초과 하한": lo, "초과 상한": hi,
            "초과 중앙값": np.median(e), "보유일": (a["x_" + rule].values[k] - k).mean()}


def portfolio(a, k, rule, slots, rng, days):
    """자리 slots 개에 똑같이 나눠 담는다. 자리가 없으면 넘기고, 같은 날 신호가 넘치면 무작위. 매일 종가로 평가."""
    r, x = a["r_" + rule].values[k], a["x_" + rule].values[k]
    k, r, x = k[~np.isnan(r)], r[~np.isnan(r)], x[~np.isnan(r)]
    T, C, O, G = a.t.values, a.c.values, a.o.values, a.g.values
    o = np.lexsort((rng.random(len(k)), T[k]))
    at = {}
    for j in o:
        at.setdefault(T[k[j]] + 1, []).append(j)
    cash, pos, eq, used = 1.0, {}, [], 0
    for t in range(np.searchsorted(days, START), len(days)):
        now = cash + sum(p[0] * p[1] for p in pos.values())
        for j in at.get(t, []):          # 시가에 산다. 오늘 팔 것은 오늘 밤에 팔리므로 자리는 내일 빈다
            if len(pos) < slots and G[k[j]] not in pos and cash > 1e-9:
                m = min(cash, now / slots)
                cash -= m
                pos[G[k[j]]] = [m * (1 - COST / 2), 1.0, k[j] + 1, O[k[j] + 1], x[j], r[j]]
                used += 1
        for g in list(pos):
            p = pos[g]
            i = p[2]
            while i < p[4] and T[i] < t:
                i += 1
            p[2] = i
            if i == p[4] and T[i] <= t:
                cash += p[0] * (1 + p[5]) * (1 - COST / 2)
                del pos[g]
            else:
                p[1] = C[i] / p[3]
        eq.append(cash + sum(p[0] * p[1] for p in pos.values()))
    eq = np.array(eq)
    return eq, used


def matched(a, k, on, rng, near=10):
    """신호마다 같은 날 성격이 가장 비슷한(컵 아닌) 종목 near 개와 견준다: 20·120일 등락률, 60일 변동성, 1년 고점까지 거리, 시가총액의 순위."""
    g = a.groupby("g", sort=False)
    X = pd.DataFrame({"r20": a.c / g.c.shift(20) - 1, "mom": a.mom, "sd": a.ret.groupby(a.g).transform(lambda x: x.rolling(60).std()),
                      "hi": a.c / g.c.transform(lambda x: x.rolling(250, min_periods=80).max()), "cap": a.Marcap})
    ok = on & X.notna().all(axis=1).values
    ok[k] = True
    X = X[ok].groupby(a.t[ok]).rank(pct=True)
    by, sig, out = X.groupby(a.t[ok]).indices, set(k), {n: [] for n in RULES}
    V, I, T = X.values, X.index.values, a.t.values
    R = {n: a["r_" + n].values for n in RULES}
    at = {v: j for j, v in enumerate(I)}
    for q in k:
        j = by[T[q]]
        d = ((V[j] - V[at[q]]) ** 2).sum(1)
        c = [v for v in I[j[np.argsort(d)[:near + 30]]] if v not in sig][:near]
        for n in RULES:
            b = R[n][c]
            b = b[~np.isnan(b)]
            out[n].append(R[n][q] - b.mean() if len(b) else np.nan)
    M = a.Date.values[k].astype("M8[M]").astype(int)
    for n, e in out.items():
        e = np.array(e)
        z = ~np.isnan(e)
        lo, hi = boot(e[z], M[z], rng)
        print(f"  {n:28s} {z.sum():5d}번 비슷한 종목 대비 평균 {e[z].mean():.1%} ({lo:.1%}~{hi:.1%}) 이긴 비율 {(e[z] > 0).mean():.0%}")


def curve(eq):
    y = len(eq) / 246
    return eq[-1] ** (1 / y) - 1, (eq / np.maximum.accumulate(eq) - 1).min()


def report(a, days, s, idx):
    rng = np.random.default_rng(0)
    on = (a.Date.values >= START) & (a.age.values >= 80) & (a.amt20.values >= LIQ)
    base = {n: pd.Series(a["r_" + n].values[on]).groupby(a.t.values[on]).mean().reindex(range(len(days))).values for n in RULES}
    s = s[on[s.k]].sort_values("k")
    keep, last = [], {}
    for g, i in zip(s.g, s.i):           # 같은 종목은 20일 안에 다시 세지 않는다
        keep.append(i - last.get(g, -99) >= 20)
        if keep[-1]:
            last[g] = i
    s = s[keep]
    up = (idx > idx.rolling(200).mean()).values
    hi = on & (a.c > a.hi60).values & (a.pc <= a.hi60).values & (a.vr >= 1.4).values
    hi[s.k] = False
    hi = np.flatnonzero(hi)
    full = s[(s.vr >= 1.4) & (s.miss == 0)]
    S = {"컵앤핸들 돌파 전체": s.k.values, "거래량 실린 돌파": s.k[s.vr >= 1.4].values, "모든 기준 충족": full.k.values,
         "모든 기준 + 시장 상승기": full.k[up[a.t.values[full.k]]].values, "모든 기준 + 시장 하락기": full.k[~up[a.t.values[full.k]]].values,
         "비교: 컵 없는 60일 신고가+거래량": hi}
    pd.set_option("display.width", 250, "display.unicode.east_asian_width", True)
    fmt = lambda t: t.map(lambda v: f"{v * 100:.1f}%" if isinstance(v, float) else v)
    out = {}
    for n in RULES:
        t = pd.DataFrame({k: line(a, v, n, base, rng) for k, v in S.items()}).T.astype(object)
        x = a["r_" + n].values[np.flatnonzero(on)]
        x = x[~np.isnan(x)] - COST
        out[n] = t.copy()
        t["보유일"] = t["보유일"].map(lambda v: f"{v:.0f}일")
        t["번"] = t["번"].astype(int)
        print(f"\n[{n}] 아무 날 아무 종목: 평균 {x.mean():.1%} 중앙값 {np.median(x):.1%} 이익 비율 {(x > 0).mean():.1%}")
        print(fmt(t).to_string())
    n = "60일 보유"
    k = s.k.values
    r = a["r_" + n].values[k]
    y = pd.DataFrame({"y": a.Date.dt.year.values[k], "r": r - COST, "e": r - base[n][a.t.values[k]]}).dropna()
    print("\n해마다 (돌파 전체, 60일 보유)")
    print(y.groupby("y").agg(번=("r", "size"), 평균=("r", "mean"), 초과=("e", "mean"), 초과중앙=("e", "median")).map(lambda v: v if v >= 2 else f"{v:.1%}").T.to_string())
    print("최고 5% 신호를 빼면 평균", f"{np.sort(y.r)[:-len(y) // 20].mean():.1%}", "| 상장폐지로 끝난 신호", int((a.groupby("g").t.transform("max").values[k] < len(days) - 1).sum()))
    for name in ("거래량 실린 돌파", "모든 기준 충족"):
        print(f"\n{name}: 같은 날 성격이 비슷한 종목과 비교")
        matched(a, S[name], on, rng)
    print("\n기간·규모별 (거래량 실린 돌파, 60일 보유, 초과 평균과 구간)")
    k, n = S["거래량 실린 돌파"], "60일 보유"
    yr, cap = a.Date.dt.year.values[k], a.Marcap.values[k] / 1e8
    for w, q in (("2010~2017", yr < 2018), ("2018~2026", yr >= 2018), ("시총 3천억 미만", cap < 3000), ("3천억~1조", (cap >= 3000) & (cap < 1e4)), ("1조 이상", cap >= 1e4)):
        x = line(a, k[q], n, base, rng)
        print(f"  {w:12s} {x['번']:4d}번 평균 {x['평균']:.1%} 중앙값 {x['중앙값']:.1%} 초과 {x['초과 평균']:.1%} ({x['초과 하한']:.1%}~{x['초과 상한']:.1%})")
    m = (idx / idx.shift()).values[np.searchsorted(days, START):].cumprod()
    print("\n계좌 모의(10자리) 2010~  시장(시총가중) 연 {:.1%} 최대낙폭 {:.1%}".format(*curve(m)))
    pool = pd.Series(np.flatnonzero(on)).groupby(a.t.values[on]).apply(np.array).to_dict()
    eqs = {"시장": m}
    for name in ("거래량 실린 돌파", "모든 기준 충족"):
        for n in RULES:
            A = [portfolio(a, S[name], n, 10, rng, days) for _ in range(20)]
            R = [portfolio(a, np.array([rng.choice(pool[t]) for t in a.t.values[S[name]]]), n, 10, rng, days) for _ in range(20)]
            f = lambda q: np.array([curve(e) for e, _ in q])
            p, q = f(A), f(R)
            eqs[name + "/" + n] = A[0][0]
            print(f"{name:12s} {n:28s} 연 {np.median(p[:, 0]):6.1%} 낙폭 {np.median(p[:, 1]):6.1%} 매매 {A[0][1]:5d} | 같은 날 아무 종목 연 {np.median(q[:, 0]):6.1%} ({q[:, 0].min():.1%}~{q[:, 0].max():.1%}) 낙폭 {np.median(q[:, 1]):6.1%}")
    return out, eqs


def export(a, s, f):
    """bull_cup_flow.py 용: 수급이 있는 2019-12-10 이후 신호의 수익률(r)·같은 날 평균 대비(e)와 직전 30일 거래대금(억)·종가."""
    on = ((a.Date >= START) & (a.age >= 80) & (a.amt20 >= LIQ)).values
    R = ["r_" + n for n in RULES]
    base = a.loc[on].groupby("t")[R].mean()
    s, T, last, out = s[on[s.k]].sort_values("k"), a.Date.dt.strftime("%Y-%m-%d"), {}, []
    num = lambda v: None if np.isnan(v) else round(float(v), 5)
    for r in s.itertuples():
        if r.i - last.get(r.g, -99) < 20:
            continue
        last[r.g], k = r.i, r.k
        if T[k] >= "2019-12-10":
            q = a.loc[k - 29:k]
            out.append({"code": a.Code[k], "n": a.Name[k], "d": T[k], "vr": round(r.vr, 2), "miss": r.miss, "cap": round(a.Marcap[k] / 1e8),
                        "r": {c[2:]: num(a.at[k, c]) for c in R}, "e": {c[2:]: num(a.at[k, c] - base.at[a.t[k], c]) for c in R},
                        "amt": {x: round(y / 1e8, 2) for x, y in zip(T.loc[q.index], q.Amount)}, "px": dict(zip(T.loc[q.index], q.Close.tolist()))})
    Path(f).write_text(json.dumps({"rows": out}, ensure_ascii=False), encoding="utf-8")
    print("신호", len(out), f)


if __name__ == "__main__":
    d = Path(sys.argv[1]).resolve()
    a, days, s, idx = build(d)
    if "--signals" in sys.argv:
        export(a, s, sys.argv[sys.argv.index("--signals") + 1])
    else:
        report(a, days, s, idx)

"""컵앤핸들 돌파에 RS(상대강도)를 더하면 성과가 나은지 본다. 시세·매매·비용은 bull_cup_bt.py 그대로.

    pip install pandas pyarrow numba
    python tools/bull_cup_rs.py 폴더        폴더는 bull_cup_bt.py 와 같은 것(시세 400MB, 없으면 받는다)
    python tools/bull_cup_rs.py 폴더 --check rs.csv    마지막 날 RS 를 bull_all.py 의 값(코드, RS 열)과 대조

RS: bull_all.py 의 rs 와 같은 식(RS_W)을 날마다 그날 상장돼 있던 종목으로 다시 계산한다. 나중에 상장폐지된 종목도 들어간다.
    돌파한 날 종가까지만 쓰고 매수는 다음 거래일 시가라 미리 알 수 없는 정보는 쓰지 않는다.
주 비교는 오닐 기준인 RS 80 이상과 미만의 60일 초과수익 차이 하나다. 나머지는 참고로 본다(여러 번 견주면 우연히 벗어나는 것이 나온다).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import bull_cup_bt as bt  # noqa: E402
from tools.bull_all import RS_W  # noqa: E402

HOLD = ("20일 보유", "60일 보유", "120일 보유")
N60 = HOLD[1]


def add_rs(a):
    """a["rs"]: 그날 종가까지의 RS(0~99, 없으면 nan). a["rs1"]: 하루 전 값."""
    g = a.groupby("g", sort=False)
    score = sum(w * a.c / g.c.shift(n) for n, w in RS_W)
    traded = (a.Volume > 0).groupby(a.g).transform(lambda x: x.rolling(5).sum()) > 0
    score = score.where(traded)
    r = score.groupby(a.t)
    a["rs"] = np.floor((r.rank(method="min") - 1) * 100 / r.transform("count"))
    a["rs1"] = a.groupby("g", sort=False).rs.shift()


def diff(x, hi, month, rng, n=4000):
    """hi 인 신호와 아닌 신호의 평균 차이와 95% 구간(달 단위로 다시 뽑음)."""
    u, k = np.unique(month, return_inverse=True)
    b = [np.bincount(k, w, len(u)) for w in (x * hi, hi, x * ~hi, ~hi)]
    j = rng.integers(0, len(u), (n, len(u)))
    p, q, r, s = (v[j].sum(1) for v in b)
    with np.errstate(all="ignore"):
        d = p / q - r / s
    return x[hi].mean() - x[~hi].mean(), *np.nanpercentile(d, [2.5, 97.5])


def main(d):
    a, days, s, idx = bt.build(d)
    add_rs(a)
    if "--check" in sys.argv:
        q = pd.read_csv(sys.argv[sys.argv.index("--check") + 1], dtype={"코드": str}).query("코드 != '지수'").set_index("코드").RS
        z = a[(a.t == a.t.max()) & a.rs.notna()].set_index("Code")
        m = pd.concat([z.rs, q], axis=1, join="inner")
        print(f"RS 대조 {z.Date.iloc[0]:%Y-%m-%d}: 공통 {len(m)}개, 같음 {(m.rs == m.RS).sum()}개, 가장 큰 차이 {(m.rs - m.RS).abs().max():.0f}")
    rng = np.random.default_rng(0)
    on = (a.Date.values >= bt.START) & (a.age.values >= 80) & (a.amt20.values >= bt.LIQ)
    T, rs, M = a.t.values, a.rs.values, a.Date.values.astype("M8[M]").astype(int)
    mean = lambda w, n: pd.Series(a["r_" + n].values[w]).groupby(T[w]).mean().reindex(range(len(days))).values
    base = {n: mean(on, n) for n in bt.RULES}
    s = s[on[s.k]].sort_values("k")
    keep, last = [], {}
    for g, i in zip(s.g, s.i):           # 같은 종목은 20일 안에 다시 세지 않는다(bull_cup_bt.report 와 같음)
        keep.append(i - last.get(g, -99) >= 20)
        if keep[-1]:
            last[g] = i
    s = s[keep]
    print(f"돌파 {len(s)}번 중 RS 있음 {int((~np.isnan(rs[s.k])).sum())}번(나머지는 상장 1년 미만)")
    s = s[~np.isnan(rs[s.k])]
    k, vol, full = s.k.values, s.vr.values >= 1.4, (s.vr.values >= 1.4) & (s.miss.values == 0)

    def row(name, k, n, b=base, than="같은 날 평균"):
        if len(k) < 10:
            return
        x = bt.line(a, k, n, b, rng)
        print(f"  {name:22s} {x['번']:5d}번 평균 {x['평균']:+6.1%} 중앙값 {x['중앙값']:+6.1%} 이익 {x['이익 비율']:4.0%} | {than} 대비 {x['초과 평균']:+6.1%} ({x['초과 하한']:+.1%}~{x['초과 상한']:+.1%})")

    def versus(name, k, hi, n):
        e = a["r_" + n].values[k] - base[n][T[k]]
        z = ~np.isnan(e)
        if min((hi & z).sum(), (~hi & z).sum()) < 10:
            return
        m, lo, up = diff(e[z], hi[z], M[k][z], rng)
        print(f"  {name:30s} {(hi & z).sum():4d}번 대 {(~hi & z).sum():4d}번 차이 {m:+6.1%}p ({lo:+.1%}~{up:+.1%}){' *' if lo * up > 0 else ''}")

    print("돌파 때 RS 분포(10·25·50·75·90%)", np.percentile(rs[k], [10, 25, 50, 75, 90]).round())
    G = (("전체", 0, 100), ("RS 70 미만", 0, 70), ("RS 70~79", 70, 80), ("RS 80~89", 80, 90), ("RS 90 이상", 90, 100), ("RS 80 이상", 80, 100), ("RS 80 미만", 0, 80))
    for lab, q in (("돌파 전체", vol | True), ("거래량 실린 돌파", vol), ("모든 기준 충족", full)):
        for n in bt.RULES if lab == "돌파 전체" else (N60,):
            print(f"\n[{lab}, {n}]")
            for name, lo, hi in G:
                row(name, k[q & (rs[k] >= lo) & (rs[k] < hi)], n)

    print("\nRS 높은 돌파와 낮은 돌파의 차이(같은 날 평균 대비 수익끼리, * 는 구간이 0 을 벗어남)")
    for n in bt.RULES:
        versus(f"RS 80 이상, {n}", k, rs[k] >= 80, n)
    for c in (70, 90):
        versus(f"RS {c} 이상, {N60}", k, rs[k] >= c, N60)
    versus(f"돌파 전날 RS 80 이상, {N60}", k, a.rs1.values[k] >= 80, N60)
    cap, yr = a.Marcap.values[k] / 1e8, a.Date.dt.year.values[k]
    for name, q in (("거래량 실린 돌파", vol), ("모든 기준 충족", full), ("2010~2017", yr < 2018), ("2018~2026", yr >= 2018), ("시총 3천억 미만", cap < 3000), ("시총 3천억 이상", cap >= 3000)):
        versus(f"{name}, RS 80, 60일", k[q], rs[k[q]] >= 80, N60)

    print("\n컵 없이 RS 만: 거래대금 10억원 이상 전 종목의 날마다 평균(비용 전, 같은 날 전 종목 평균 대비)")
    for n in HOLD:
        for name, lo, hi in (("RS 80 미만", 0, 80), ("RS 80 이상", 80, 100), ("RS 90 이상", 90, 100)):
            e = mean(on & (rs >= lo) & (rs < hi), n) - base[n]
            z = np.flatnonzero(~np.isnan(e))
            l, u = bt.boot(e[z], days[z].astype("M8[M]").astype(int), rng)
            print(f"  {n} {name}: {e[z].mean():+.1%} ({l:+.1%}~{u:+.1%})")
    print("\n같은 RS 끼리: 컵 돌파를 같은 날 RS 가 같은 구간(80 이상이면 80 이상)인 종목 평균과 견줌")
    for n in HOLD:
        for name, lo, hi in (("RS 80 이상", 80, 100), ("RS 80 미만", 0, 80)):
            b = {n: mean(on & (rs >= lo) & (rs < hi), n)}
            row(f"{n} {name}", k[(rs[k] >= lo) & (rs[k] < hi)], n, b, "같은 날 같은 RS 구간")

    print("\n성격이 비슷한 종목과 비교(추세·변동성·시총, bull_cup_bt.matched)")
    for name, q in (("RS 80 이상 돌파", rs[k] >= 80), ("모든 기준 + RS 80 이상", full & (rs[k] >= 80))):
        print(name)
        bt.matched(a, k[q], on, rng)

    print("\n계좌 모의(10자리, 20번 중앙값)")
    for name, q in (("돌파 전체", vol | True), ("RS 80 이상", rs[k] >= 80), ("RS 80 미만", rs[k] < 80), ("모든 기준", full), ("모든 기준 + RS 80 이상", full & (rs[k] >= 80))):
        for n in ("60일 보유", "-8% 손절·+20% 익절(최장 120일)"):
            p = [bt.portfolio(a, k[q], n, 10, rng, days) for _ in range(20)]
            c = np.array([bt.curve(e) for e, _ in p])
            print(f"  {name:20s} {n:24s} 연 {np.median(c[:, 0]):+.1%} 최대낙폭 {np.median(c[:, 1]):.1%} 매매 {p[0][1]}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())

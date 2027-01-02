"""Bull Box 주도주 단계(#lead) 자료. bull_all.py 의 run 이 부르고 화면은 docs/bullbox/lead.js. 결과는 docs/data/bull_lead.enc 와
bull_lead_bars.enc(Bull Box 기업 목록에 없는 종목의 일봉, 상세 화면을 열 때만 받는다)

국내 보통주 중 20일 평균 거래대금 30억원 이상(LIQ)을 날마다 여섯 단계로 나눈다. 가격·거래대금만 쓴다(수급은 화면에서 붙인다).
위에서부터 먼저 맞는 것으로 정한다. 초과 = 종목의 20거래일 등락률 - 소속 시장 지수의 20거래일 등락률
    과열  20일선보다 15% 넘게 위 + 20일 20% 넘게 상승, 또는 20일 50% 넘게 상승
    이탈  최근 60일 안에 RS 80 이상이었는데 지금 20일선 아래 + 초과 0 미만
    집중  주도 조건 + 20일 평균 거래대금이 60일 평균의 1.5배 이상
    주도  20·60일선 위 + 초과 5%p 이상 + 최근 5일 안에 거래대금이 실린(앞 20일 평균의 1.5배) 20일 종가 신고가
    부상  20일선 위 + 초과 0 초과 + 5일 등락률 0 초과
    잠복  나머지
기준은 2026-12-30 시황 글 한 편의 분류(산식은 공개되지 않음)를 보고 정했고, 과거 수익률을 보고 고치지 않았다.
    python tools/bull_lead.py --bt 폴더     과거 성과. 폴더는 bull_cup_bt.py 와 같은 것(pandas·pyarrow·numba 필요)
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
STAGES = ("잠복", "부상", "주도", "집중", "과열", "이탈")
LIQ = 30e8
RS_HI, RS_BACK = 80, 60
KEEP = 20                                # 화면에 보여 줄 단계 기록(거래일)
BARS = 130                               # 목록 밖 종목 상세 화면의 일봉 수


def features(c, v, k):
    """c 종가, v 거래대금, k 같은 날의 지수 종가(모두 오래된 것부터, 빈 날 없음). 값이 모자란 앞쪽은 nan."""
    n = len(c)

    def mean(x, w):
        s = np.r_[0, np.cumsum(x, dtype=float)]
        return np.r_[np.full(min(w - 1, n), np.nan), (s[w:] - s[:-w]) / w] if n >= w else np.full(n, np.nan)

    def lag(x, w):
        return np.r_[np.full(min(w, n), np.nan), x[:-w]] if n > w else np.full(n, np.nan)

    def top(x, w):                       # 오늘을 뺀 앞 w 일의 최고
        return lag(np.r_[np.full(w - 1, np.nan), np.lib.stride_tricks.sliding_window_view(x, w).max(1)], 1) if n >= w else np.full(n, np.nan)

    hit = ((c > top(c, 20)) & (v >= 1.5 * lag(mean(v, 20), 1))).astype(float)
    return {"d20": c / mean(c, 20) - 1, "d60": c / mean(c, 60) - 1, "r5": c / lag(c, 5) - 1, "r20": c / lag(c, 20) - 1,
            "x20": c / lag(c, 20) - k / lag(k, 20), "va": mean(v, 20) / mean(v, 60), "amt": mean(v, 20),
            "brk": mean(hit, 5) > 0}


def was_strong(rs):
    """최근 RS_BACK 일 안에 RS_HI 이상인 날이 있었는지. rs 는 없는 날 nan."""
    s = np.r_[0, np.cumsum(rs >= RS_HI)]
    i = np.arange(1, len(rs) + 1)
    return s[i] - s[np.maximum(0, i - RS_BACK)] > 0


def stage(f, strong):
    """STAGES 의 번호. 상장 60일이 안 돼 계산할 수 없는 날은 -1."""
    with np.errstate(invalid="ignore"):
        lead = (f["d20"] > 0) & (f["d60"] > 0) & (f["x20"] >= .05) & f["brk"]
        out = np.select([((f["d20"] >= .15) & (f["r20"] >= .2)) | (f["r20"] >= .5), strong & (f["d20"] < 0) & (f["x20"] < 0),
                         lead & (f["va"] >= 1.5), lead, (f["d20"] > 0) & (f["x20"] > 0) & (f["r5"] > 0)], [4, 5, 3, 2, 1], 0)
    return np.where(np.isnan(f["va"]), -1, out)


def build(arc, idx, desc):
    """화면용 꾸러미. Bull Box 기업 목록에 없는 종목은 상세 화면에서 쓸 일봉과 업종(bars)도 넣는다."""
    from tools import bull_all, bull_flow
    from tools.bull_sector import EXTRA, sector
    names, D, codes = json.loads(bull_flow.CODES.read_text(encoding="utf-8")), arc["days"], list(arc["s"])
    if any(k not in idx for k in ("코스피", "코스닥")):
        print("  [warn] bull_lead: 지수가 없어 지난 자료를 그대로 둡니다")
        return None
    C, V = (np.full((len(codes), len(D)), np.nan) for _ in range(2))
    for i, c in enumerate(codes):
        p = np.array(arc["s"][c]["p"], float)
        C[i, -len(p):], V[i, -len(p):] = p[:, 3], p[:, 4]
    R, far = np.full(C.shape, np.nan), bull_all.RS_W[-1][0]
    for t in range(max(far, len(D) - RS_BACK - KEEP), len(D)):       # bull_all.rs 와 같은 식을 날마다
        s = sum(w * C[:, t] / C[:, t - n] for n, w in bull_all.RS_W)
        ok = ~np.isnan(s) & (V[:, t - 4:t + 1].sum(1) > 0)
        R[ok, t] = np.searchsorted(np.sort(s[ok]), s[ok]) * 100 // ok.sum()
    rows, bars = [], {}
    for i, c in enumerate(codes):
        e, m = arc["s"][c], ~np.isnan(C[i])
        with np.errstate(all="ignore"):
            f = features(C[i][m], C[i][m] * V[i][m], np.array(idx[e["m"]], float)[m])
            st = stage(f, was_strong(R[i][m]))[-KEEP:]
        if not f["amt"][-1] >= LIQ or st[-1] < 0 or not V[i, -1] > 0:     # 거래대금이 적은 종목, 새 종목, 거래정지
            continue
        pc = lambda k: round(float(f[k][-1]) * 100, 1)
        rows.append([c, names.get(c, e["n"]), "".join("-" if x < 0 else str(x) for x in st).rjust(KEEP, "-"),
                     round(float(C[i, -1] / C[i, -2] - 1) * 100, 1), pc("r5"), pc("r20"), pc("x20"), pc("d20"),
                     round(float(f["amt"][-1]) / 1e8), None if np.isnan(R[i, -1]) else int(R[i, -1]), e["m"],
                     "" if c in names else sector(*desc.get(c, ("", "")))])
        if c not in names:
            d = desc.get(c, ("", ""))
            bars[c] = [e["m"], round(e["cap"] / 1e8), *d, [[int(x) if x == int(x) else x for x in b] for b in e["p"][-BARS:]]]
    return {"days": D[-BARS:], "i": {k: [round((v[-1] / v[-1 - n] - 1) * 100, 2) for n in (1, 5, 20)] for k, v in idx.items()},
            "liq": round(LIQ / 1e8), "secs": EXTRA, "rows": rows, "bars": bars}


def run(arc, idx, desc):
    from tools import bull_all
    o = build(arc, idx, desc)
    if o:
        data = ROOT / "docs" / "data"
        bull_all.put({"days": o["days"], "s": o.pop("bars")}, data / "bull_lead_bars.enc", "bull_lead_bars_out.json")
        bull_all.put(o, data / "bull_lead.enc", "bull_lead_out.json")
        n = [sum(r[2][-1] == str(i) for r in o["rows"]) for i in range(6)]
        print(f"[ok]   bull_lead: {len(o['rows'])}개 종목 ({o['days'][-1]} 종가)", ", ".join(f"{s} {k}" for s, k in zip(STAGES, n)))


def past(d):
    """2010년부터 상장폐지 종목까지 넣은 과거 성과. 그날 종가로 단계를 정하고 다음 거래일 시가에 산다. 비용·배당 제외."""
    import urllib.request
    import pandas as pd
    from tools import bull_cup_bt as bt
    from tools.bull_cup_rs import add_rs
    a, days, _ = bt.prepare(d)
    a["c"], start = a.Close * a.f, np.r_[0, a.groupby("g").size().cumsum().values[:-1]]
    size = a.groupby("g").size().values
    add_rs(a)
    ix = {}
    for m, k in (("KOSPI", "ks11"), ("KOSDAQ", "kq11")):
        q = []
        for y in bt.YEARS:
            f = d / f"{k}_{y}.csv"
            if not f.exists():
                urllib.request.urlretrieve(f"https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/HEAD/data/index/year_{k}/{y}.csv", f)
            q.append(pd.read_csv(f, encoding="utf-8-sig", usecols=["Date", "Close"]))
        q = pd.concat(q).drop_duplicates("Date").set_index("Date").Close
        ix[m] = q.reindex(pd.to_datetime(days).strftime("%Y-%m-%d")).ffill().values
        print(m, "지수 빈 날", int(np.isnan(ix[m]).sum()))
    a["k"] = np.where(a.Market == "KOSPI", ix["KOSPI"][a.t], ix["KOSDAQ"][a.t])
    st, amt, C, V, K, R = np.full(len(a), -1), np.zeros(len(a)), a.c.values, a.Amount.values.astype(float), a.k.values, a.rs.values
    with np.errstate(all="ignore"):
        for s, n in zip(start, size):
            z = slice(s, s + n)
            f = features(C[z], V[z], K[z])
            st[z], amt[z] = stage(f, was_strong(R[z])), f["amt"]
    end, alive = (start + size)[a.g], (a.t.values[start + size - 1] == len(days) - 1)[a.g]
    o, h, l = ((a[x] * a.f).values for x in ("Open", "High", "Low"))
    on = (a.Date.values >= bt.START) & (amt >= LIQ) & (st >= 0)
    T, M, Y = a.t.values, a.Date.values.astype("M8[M]").astype(int), a.Date.dt.year.values
    rng, g = np.random.default_rng(0), a.g.values
    prev = np.r_[-1, st[:-1]]
    prev[start] = -1
    print(f"{on.sum():,}건, 하루 평균 {on.sum() / len(np.unique(T[on])):.0f}종목, 단계 비중", {STAGES[i]: f"{(st[on] == i).mean():.0%}" for i in range(6)})
    move = pd.crosstab(pd.Series(prev[on], name="전날"), pd.Series(st[on], name="오늘"), normalize="index")
    print((move * 100).round(0).to_string())

    def fresh(k, gap=20):                # 같은 종목은 gap 일 안에 다시 세지 않는다
        last, out = {}, []
        for i in k:
            if i - last.get(g[i], -99) >= gap:
                out.append(i)
                last[g[i]] = i
        return np.array(out)

    recent = np.zeros(len(a), bool)      # 앞 5일 안에 부상이었고 주도·집중·과열은 아니었다
    for j in range(1, 6):
        q = np.r_[np.full(j, -1), st[:-j]]
        q[np.r_[np.full(j, -1), g[:-j]] != g] = -1
        recent |= q == 1
        if j == 1:
            hot = np.isin(q, (2, 3, 4))
        else:
            hot |= np.isin(q, (2, 3, 4))
    sets = {f"{s} 단계": on & (st == i) for i, s in enumerate(STAGES)}
    ev = {"부상→주도 전환": on & np.isin(st, (2, 3)) & recent & ~hot, "잠복→부상 전환": on & (st == 1) & (prev == 0),
          "과열 진입": on & (st == 4) & (prev != 4), "이탈 진입": on & (st == 5) & (prev != 5)}
    for hold in (5, 20, 60):
        r, _ = bt.trade(o, h, l, C, a.Volume.values, C, end, alive, hold, 0, 0, 0)
        ok = on & ~np.isnan(r)
        base = np.bincount(T[ok], r[ok], len(days)) / np.maximum(1, np.bincount(T[ok], minlength=len(days)))
        e = r - base[T]
        print(f"\n[{hold}거래일 보유] 전 종목 평균 {r[ok].mean():+.2%} 중앙값 {np.median(r[ok]):+.2%}")
        for name, m in sets.items():     # 날마다 평균을 낸 뒤 달 단위로 다시 뽑는다
            q = pd.Series(e[ok & m]).groupby(T[ok & m]).mean()
            lo, hi = bt.boot(q.values, days[q.index].astype("M8[M]").astype(int), rng)
            print(f"  {name:12s} {(ok & m).sum():8,d}건 같은 날 평균 대비 {q.mean():+.2%} ({lo:+.2%}~{hi:+.2%}) 종목 평균 {r[ok & m].mean():+.2%} 중앙값 {np.median(r[ok & m]):+.2%} 오른 비율 {(r[ok & m] > 0).mean():.0%}")
        for name, m in ev.items():
            k = fresh(np.flatnonzero(m))
            k = k[~np.isnan(r[k])]
            lo, hi = bt.boot(e[k], M[k], rng)
            half = [e[k][(Y[k] < 2018) == x].mean() for x in (True, False)]
            print(f"  {name:12s} {len(k):8,d}번 같은 날 평균 대비 {e[k].mean():+.2%} ({lo:+.2%}~{hi:+.2%}) 종목 평균 {r[k].mean():+.2%} 중앙값 {np.median(r[k]):+.2%} 오른 비율 {(r[k] > 0).mean():.0%} | 2010~17 {half[0]:+.2%} 2018~ {half[1]:+.2%}")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if "--bt" in sys.argv:
        past(Path(sys.argv[sys.argv.index("--bt") + 1]).resolve())

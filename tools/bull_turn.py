"""'외국인이 바닥을 만들고 기관이 추세를 만든다'가 Bull Box 국내 기업의 과거 자료에서도 맞는지 본다.

    python tools/bull_turn.py          # bull_pair.py 가 받아 둔 data/bull_hist.json.gz 로 계산해 표로 출력
    python tools/bull_turn.py --test   # 자체 점검: 저점 뒤 외국인, 상승 중 기관이 사도록 심은 가짜 자료

1. 지나고 나서 고른 저점: 앞 60일 고점보다 20% 이상 내린 뒤 앞뒤 60일의 최저 종가였고 60일 안에 20% 이상 오른 날.
   그 앞뒤로 누가 샀는지 본다. 저점인 줄 그때는 알 수 없으므로 매매에 쓸 수 있는 결과가 아니다.
2. 상승 추세(종가 > 60일 평균, 20일 평균 > 60일 평균, 60일 수익률 20% 이상) 동안 누가 샀는지.
3. 그때 알 수 있던 정보만 쓴 결과: 20% 이상 내린 종목·상승 추세 종목을 누가 사고 있었는지로 나누고, 다음 거래일 시가에
   사서 5·20·60거래일 뒤까지 같은 날 같은 처지의 종목 평균과 견준다. 외국인이 먼저, 기관이 나중에 산 순서도 본다.
4. 비교: 저점이 아닌 아무 날에서 '누가 먼저'를 세어 견주고, 반등이 실제 저점이었던 때와 다시 무너진 때를 누가 샀는지로 가를 수
   있는지 본다. 산 순서에 따른 성과는 직전 60일 수익률이 비슷한 종목끼리(그날 3등분)도 견준다.
값은 순매수 ÷ 거래대금(%)이고 '평소'는 그 투자자의 전체 기간 평균이다. t 값은 겹치는 기간을 보정한다(bull_pair.tval).
"""
import json
import math
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import bull_flow, bull_pair  # noqa: E402

WHO = ("외국인", "기관", "금융투자", "개인", "투신", "사모", "연기금")
LOOK, FALL, RISE, STEP = 60, 0.20, 0.20, 5
BUCKET = [(a, a + STEP - 1) for a in range(-40, 60, STEP)]


class Firm:
    def __init__(self, code, o, c, amt, flow):
        self.code, self.o, self.c, self.D = code, o, c, len(c)
        ok = [a is not None and all(f[t] is not None for f in flow) and c[t] is not None for t, a in enumerate(amt)]
        run = lambda x: [0, *self._cum(x)]
        self.n = run([1 if k else 0 for k in ok])
        self.a = run([a if k else 0 for a, k in zip(amt, ok)])
        self.f = [run([v if k else 0 for v, k in zip(f, ok)]) for f in flow]
        self.k = run([1 if v is not None else 0 for v in c])
        self.s = run([v or 0 for v in c])

    @staticmethod
    def _cum(x):
        s = 0
        for v in x:
            s += v
            yield s

    def share(self, w, a, b):
        """a~b(포함) 순매수 ÷ 거래대금 %. 빠진 날이 5분의 1을 넘으면 None."""
        if a < 0 or b >= self.D or self.n[b + 1] - self.n[a] < 0.8 * (b - a + 1):
            return None
        s = self.a[b + 1] - self.a[a]
        return (self.f[w][b + 1] - self.f[w][a]) / s * 100 if s > 0 else None

    def mean(self, t, n):
        return (self.s[t + 1] - self.s[t + 1 - n]) / n if t + 1 >= n and self.k[t + 1] - self.k[t + 1 - n] == n else None

    def ret(self, t, n):
        return self.c[t + n] / self.o[t + 1] - 1 if t + n < self.D and self.o[t + 1] and self.c[t + n] else None

    def state(self, t):
        """그날까지의 값만으로: 'fall' 60일 고점보다 20% 이상 아래, 'up' 상승 추세, 그 밖은 None."""
        c = self.c[t]
        if t < LOOK or not c or self.k[t + 1] - self.k[t - LOOK] != LOOK + 1:
            return None
        if c / max(self.c[t - LOOK:t + 1]) - 1 <= -FALL:
            return "fall"
        m2, m6 = self.mean(t, 20), self.mean(t, 60)
        return "up" if c > m6 and m2 > m6 and c / self.c[t - LOOK] - 1 >= RISE else None

    def lows(self):
        out = []
        for t in range(LOOK, self.D - LOOK):
            w = self.c[t - LOOK:t + LOOK + 1]
            if None in w or w[LOOK] != min(w) or w.index(w[LOOK]) != LOOK:
                continue
            if w[LOOK] / max(w[:LOOK]) - 1 <= -FALL and max(w[LOOK:]) / w[LOOK] - 1 >= RISE:
                out.append(t)
        return out


def cluster(v, days):
    """[(날짜 번호, 값)] → (평균, t). 저점은 몰려서 나오므로 달마다 평균 낸 값들로 t 를 구한다."""
    g = {}
    for t, x in v:
        g.setdefault(days[t][:7], []).append(x)
    m = [sum(x) / len(x) for x in g.values()]
    if len(m) < 8:
        return (sum(x for _, x in v) / len(v) if v else None), None, len(m)
    a = sum(m) / len(m)
    sd = math.sqrt(sum((x - a) ** 2 for x in m) / (len(m) - 1))
    return a, a / (sd / math.sqrt(len(m))) if sd else 0, len(m)


def study(h):
    days, S, cut = bull_pair.series(h)
    D = len(days)
    F = [Firm(c, o, cl, amt, [fr, og, sc, pr, iv, pe, fu]) for c, o, cl, amt, fr, og, sc, pr, iv, pe, fu in S]
    usual = [(lambda v: sum(v) / len(v))([x for f in F for t in range(4, D, 5) if (x := f.share(w, t - 4, t)) is not None]) for w in range(len(WHO))]
    out = {"from": days[0], "to": days[-1], "mid": days[D // 2], "days": D, "n": len(F), "usual": [round(x, 2) for x in usual]}

    # 1. 지나고 나서 고른 저점
    ev = [(f, t) for f in F for t in f.lows()]
    curve = []
    for w in range(len(WHO)):
        row = []
        for a, b in BUCKET:
            v = [(t, x - usual[w]) for f, t in ev if (x := f.share(w, t + a, t + b)) is not None]
            m, tv, n = cluster(v, days)
            row.append([None if m is None else round(m, 2), None if tv is None else round(tv, 1), len(v)])
        curve.append(row)
    def order(where):                    # 0일부터 60일 뒤까지 5일 합계가 처음으로 거래대금의 1% 이상 순매수가 된 때
        n = {"외국인 먼저": 0, "기관 먼저": 0, "같은 때": 0, "둘 다 아님": 0}
        for f, t in where:
            turn = [next((k for k in range(0, 60, 5) if (x := f.share(w, t + k, t + k + 4)) is not None and x >= 1), 999) for w in (0, 1)]
            n["둘 다 아님" if turn == [999, 999] else "같은 때" if turn[0] == turn[1] else "외국인 먼저" if turn[0] < turn[1] else "기관 먼저"] += 1
        return {k: round(v / max(1, len(where)) * 100, 1) for k, v in n.items()}
    g = random.Random(1)
    first = {"low": order(ev), "any": order([(f, g.randrange(LOOK, D - LOOK)) for f in F for _ in range(20)])}

    # 4. 20% 이상 내려 60일 최저 종가를 찍고 5일 동안 그 아래로 가지 않은 때(5일 뒤면 알 수 있다) 가운데 진짜 저점의 비율
    tri = []
    for f in F:
        for t in range(LOOK, D - LOOK):
            w = f.c[t - LOOK:t + LOOK + 1]
            if None in w or w[LOOK] != min(w[:LOOK + 6]) or w[LOOK] / max(w[:LOOK]) - 1 > -FALL:
                continue
            a, b = f.share(0, t, t + 4), f.share(1, t, t + 4)
            if a is None or b is None:
                continue
            tri.append((t, min(w[LOOK:]) == w[LOOK] and max(w[LOOK:]) / w[LOOK] - 1 >= RISE, a, b, w[LOOK + 5] / w[LOOK] - 1))
    med = sorted(x[4] for x in tri)[len(tri) // 2] if tri else 0

    def odds(pick):
        m, tv, n = cluster([(t, ok * 100) for t, ok, *z in tri if pick(*z)], days)
        q = [(t, ok) for t, ok, *z in tri if pick(*z)]
        return [None if m is None else round(m, 1), len(q), round(sum(k for _, k in q) / max(1, len(q)) * 100, 1)]

    def gap(pick):
        """같은 달 안에서 고른 때와 나머지의 진짜 저점 비율 차이(%p)와 t"""
        mon = {}
        for t, ok, *z in tri:
            mon.setdefault(days[t][:7], ([], []))[0 if pick(*z) else 1].append(ok * 100)
        d = [sum(a) / len(a) - sum(b) / len(b) for a, b in mon.values() if len(a) >= 3 and len(b) >= 3]
        if len(d) < 8:
            return [None, None, len(d)]
        m = sum(d) / len(d)
        sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1))
        return [round(m, 1), round(m / (sd / math.sqrt(len(d))), 1) if sd else 0, len(d)]
    fb, ib = lambda a, b, r: a >= 1, lambda a, b, r: b >= 1
    out["test"] = {"med": round(med * 100, 1), "rows": [[k, *odds(p), *gap(p)] for k, p in (
        ("전체", lambda a, b, r: True), ("외국인이 삼", fb), ("기관이 삼", ib),
        ("외국인만 삼", lambda a, b, r: a >= 1 and b < 1), ("기관만 삼", lambda a, b, r: a < 1 and b >= 1),
        ("둘 다 삼", lambda a, b, r: a >= 1 and b >= 1), ("크게 반등", lambda a, b, r: r >= med),
        ("크게 반등 + 외국인이 삼", lambda a, b, r: r >= med and a >= 1), ("크게 반등 + 외국인이 안 삼", lambda a, b, r: r >= med and a < 1))]}
    out["low"] = {"n": len(ev), "months": len({days[t][:7] for _, t in ev}), "bucket": BUCKET, "curve": curve, "first": first}

    # 2·3. 그날의 상태별
    st = [[f.state(t) for t in range(D)] for f in F]
    R = {n: [[f.ret(t, n) for t in range(D)] for f in F] for n in bull_pair.HOLD}
    out["trend"] = {}
    for s in ("fall", "up"):
        rows = []
        for w in range(len(WHO)):
            x = []
            for t in range(D):
                v = [y - usual[w] for i, f in enumerate(F) if st[i][t] == s and (y := f.share(w, t, t)) is not None]
                x.append(sum(v) / len(v) if len(v) >= 3 else None)
            m, tv = bull_pair.tval(x, 20)
            rows.append([None if m is None else round(m, 2), None if tv is None else round(tv, 1)])
        out["trend"][s] = {"n": sum(q == s for a in st for q in a), "who": rows}

    # 직전 60일 수익률이 비슷한 종목끼리 견주기 위해 그날 3등분 평균을 뺀 수익률
    adj = {n: [[None] * D for _ in F] for n in R}
    for t in range(LOOK, D):
        v = sorted((f.c[t] / f.c[t - LOOK], i) for i, f in enumerate(F) if f.c[t] and f.c[t - LOOK])
        for q in range(3):
            part = [i for _, i in v[len(v) * q // 3:len(v) * (q + 1) // 3]]
            for n, r in R.items():
                z = [r[i][t] for i in part if r[i][t] is not None]
                if len(z) >= 10:
                    m = sum(z) / len(z)
                    for i in part:
                        if r[i][t] is not None:
                            adj[n][i][t] = r[i][t] - m

    def after(pick, pool, R=R):
        """pick(i,t)·pool(i,t) → 보유 기간별 [같은 처지 평균과의 차이 %p, t, 이긴 비율, 건수, 앞 절반, 뒤 절반]"""
        cell, P = {}, [[i for i in range(len(F)) if pool(i, t)] for t in range(D)]
        K = [{i for i in p if pick(i, t)} for t, p in enumerate(P)]
        for n, r in R.items():
            x, N, win = [], 0, 0
            for t in range(D):
                a = {i: r[i][t] for i in P[t] if r[i][t] is not None}
                v = [a[i] for i in K[t] if i in a]
                if not v or len(a) < 10:
                    x.append(None)
                    continue
                md = sorted(a.values())[len(a) // 2]
                x.append(sum(v) / len(v) - sum(a.values()) / len(a))
                N, win = N + len(v), win + sum(y > md for y in v)
            m, tv = bull_pair.tval(x, n)
            if m is None:
                continue
            half = [sum(z) / len(z) if (z := [y for y in q if y is not None]) else None for q in (x[:D // 2], x[D // 2:])]
            cell[n] = [round(m * 100, 2), round(tv, 1), round(win / N * 100, 1), N, *(None if y is None else round(y * 100, 2) for y in half)]
        return cell

    sh = {(w, a, b): [[f.share(w, t - a, t - b) for t in range(D)] for f in F] for w, a, b in
          ((0, 19, 0), (1, 19, 0), (0, 39, 20), (1, 39, 20), (6, 19, 0))}
    buy = lambda w, a=19, b=0: (lambda i, t: (sh[w, a, b][i][t] or 0) >= 1)
    sell = lambda w, a=19, b=0: (lambda i, t: (sh[w, a, b][i][t] or 0) <= -1)
    both = lambda *q: (lambda i, t: all(k(i, t) for k in q))
    is_ = lambda s: (lambda i, t: st[i][t] == s)
    alls = lambda i, t: st[i][t] is not None or F[i].c[t] is not None and t >= LOOK
    out["now"] = [[name, note, after(p, q)] for name, note, p, q in (
        ("내린 종목을 외국인이 삼", "20% 이상 내린 종목끼리", buy(0), is_("fall")),
        ("내린 종목을 외국인이 팖", "20% 이상 내린 종목끼리", sell(0), is_("fall")),
        ("내린 종목을 기관이 삼", "20% 이상 내린 종목끼리", buy(1), is_("fall")),
        ("내린 종목을 기관이 팖", "20% 이상 내린 종목끼리", sell(1), is_("fall")),
        ("오르는 종목을 외국인이 삼", "상승 추세 종목끼리", buy(0), is_("up")),
        ("오르는 종목을 기관이 삼", "상승 추세 종목끼리", buy(1), is_("up")),
        ("오르는 종목을 기관이 팖", "상승 추세 종목끼리", sell(1), is_("up")),
        ("오르는 종목을 연기금이 삼", "상승 추세 종목끼리", buy(6), is_("up")),
        ("외국인이 먼저, 기관이 뒤따름", "전체 종목", both(buy(0, 39, 20), lambda i, t: not buy(1, 39, 20)(i, t), buy(1)), alls),
        ("기관이 먼저, 외국인이 뒤따름", "전체 종목", both(buy(1, 39, 20), lambda i, t: not buy(0, 39, 20)(i, t), buy(0)), alls))]
    out["now"] += [[name, "직전 60일 수익률이 비슷한 종목끼리", after(p, alls, adj)] for name, p in (
        ("외국인이 먼저, 기관이 뒤따름", both(buy(0, 39, 20), lambda i, t: not buy(1, 39, 20)(i, t), buy(1))),
        ("기관이 먼저, 외국인이 뒤따름", both(buy(1, 39, 20), lambda i, t: not buy(0, 39, 20)(i, t), buy(0))),
        ("최근 20일 외국인이 삼(기관은 무관)", buy(0)), ("최근 20일 기관이 삼(외국인은 무관)", buy(1)))]
    return out, cut


def show(o, cut):
    p = lambda x, u="": "  -  " if x is None else f"{x:+.2f}{u}"
    print(f"{o['from']}~{o['to']} {o['days']}거래일, {o['n']}개 기업 (날짜가 어긋난 {cut}일 제외)")
    print("평소 순매수/거래대금 %:", dict(zip(WHO, o["usual"])))
    L = o["low"]
    print(f"\n[1. 지나고 나서 고른 저점 {L['n']}번, {L['months']}개 달] 저점 전후 5일 묶음별 순매수/거래대금, 평소와의 차이 %p (t)")
    print("  날짜     " + " ".join(f"{w:>11}" for w in WHO))
    for i, (a, b) in enumerate(L["bucket"]):
        print(f"  {a:+3d}~{b:+3d} " + " ".join(f"{p(r[i][0])}({'-' if r[i][1] is None else format(r[i][1], '+.1f')})".rjust(13) for r in L["curve"]))
    print("  0일부터 5일 순매수가 처음으로 거래대금 1%를 넘은 순서 %:", "저점", L["first"]["low"], "| 아무 날", L["first"]["any"])
    print(f"\n[4. 60일 최저가 뒤 5일을 버틴 때, 진짜 저점의 비율] (5일 반등 중앙값 {o['test']['med']}%)")
    for k, m, n, a, g, tv, c in o["test"]["rows"]:
        print(f"  {k}: {a}% ({n:,}건, 달마다 평균 {m}%), 같은 달 나머지와의 차이 {g}%p t{tv} ({c}개 달)")
    for s, x in (("fall", "20% 이상 내린 상태"), ("up", "상승 추세")):
        t = o["trend"][s]
        print(f"\n[2. {x}인 동안 {t['n']:,}건] 평소와의 차이 %p (t): " + ", ".join(f"{w} {p(m)}({v})" for w, (m, v) in zip(WHO, t["who"])))
    print("\n[3. 그때 알 수 있던 정보만] 최근 20일 순매수가 거래대금의 1% 이상(이하). 값 = 같은 처지 평균과의 차이 %p, t, 이긴 비율, 건수, 앞/뒤 절반")
    for name, note, cell in o["now"]:
        print(f"  {name} ({note})\n     " + " | ".join(f"{n}일 {c[0]:+.2f} t{c[1]:+.1f} {c[2]:.0f}% {c[3]:,}건 ({c[4]}/{c[5]})" for n, c in cell.items()))


def test():
    """160일 주기로 30% 내렸다 오르는 주가. 저점 0~19일은 외국인, 20~59일은 기관이 거래대금의 5%씩 산다."""
    g, h = random.Random(3), {}
    ds = [f"{datetime(2023, 1, 2) + timedelta(days=i):%Y-%m-%d}" for i in range(700)]
    for k in range(40):
        off, f, p, last = g.randrange(160), {}, {}, None
        for i, d in enumerate(ds):
            q = (i + off) % 160              # 0 = 저점
            px = 10000 * math.exp(.4 * min(q, 160 - q) / 80 + g.gauss(0, .004))
            p[d] = [last or px, px, px, px, 1e6]
            last, a = px, px * 1e6 / 1e8
            x, y = g.gauss(0, .02) * a + (.05 * a if q < 20 else 0), g.gauss(0, .02) * a + (.05 * a if 20 <= q < 60 else 0)
            f[d] = [px, x, y, -x - y, 0, y, 0, 0, 0, 0, 0]
        h[str(k)] = {"f": f, "p": p}
    o, cut = study(h)
    show(o, cut)
    L = o["low"]
    at = lambda w, a: L["curve"][w][[b[0] for b in L["bucket"]].index(a)][0]
    ok = L["n"] >= 80 and at(0, 5) > 3 and at(1, 5) < 0 and at(1, 30) > 3 and at(0, 30) < 0 and L["first"]["low"]["외국인 먼저"] > 80 > L["first"]["any"]["외국인 먼저"]
    print("\n자체 점검", "통과" if ok else "실패")
    return ok


if __name__ == "__main__":
    if "--test" in sys.argv:
        sys.exit(0 if test() else 1)
    names = json.loads(bull_flow.CODES.read_text(encoding="utf-8"))
    hist = {c: e for c, e in bull_pair.load().items() if c in names}
    if not hist:
        sys.exit("[fail] bull_turn: data/bull_hist.json.gz 가 없습니다. 먼저 python tools/bull_pair.py --dry")
    show(*study(hist))

"""Bull Box '동반·엇갈림'(#pair): 외국인과 기관이 같은 쪽·반대쪽이었던 뒤 주가가 어땠는지 과거 자료로 계산한다.

    python tools/bull_pair.py                # 과거 수급·주가를 받아(처음 한 번 오래 걸림) 계산하고 bull_pair.enc 로 저장
    python tools/bull_pair.py --from 20220103  # 시작일 바꾸기 (앞쪽이 모자라면 더 받는다)
    python tools/bull_pair.py --calc         # 받지 않고 보관분으로 계산만
    python tools/bull_pair.py --dry          # 표만 출력하고 저장하지 않음
    python tools/bull_pair.py --test         # 자체 점검: 효과를 심은 가짜 자료에서 그 효과를 찾는지

재는 방법
- 신호: 최근 N일(1·5·20) 외국인·기관 순매수 합계가 각각 그 기간 거래대금의 1% 이상일 때만 센다.
  기관은 '전체'와 '금융투자 제외' 두 가지로 본다. 기준은 화면의 PAIR 와 같아야 한다.
- 수급은 장 마감 뒤에 나오므로 다음 거래일 시가에 산 것으로 치고 5·20·60거래일째 종가까지 잰다.
- 같은 날 같은 기업들 평균과의 차이를 본다. 기업 목록이 2026년 말에 고른 것이라 그냥 수익률은 부풀려져 있다.
- 날짜별 평균을 내고 그 평균들의 t 값을 겹치는 기간만큼 보정(Newey-West)해 구한다. 종목 수를 표본 수로 치지 않는다.

보관: data/bull_hist.json.gz (평문, 커밋 금지)   결과: docs/data/bull_pair.enc
"""
import gzip
import json
import math
import random
import sys
import threading
import time
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import bull_flow, bull_price  # noqa: E402

HIST = ROOT / "data" / "bull_hist.json.gz"
OUT = ROOT / "docs" / "data" / "bull_pair.enc"
START = "20220103"
WIN, HOLD, MIN = (1, 5, 20), (5, 20, 60), 0.01
STATES = ("함께 매수", "함께 매도", "외국인 매수·기관 매도", "기관 매수·외국인 매도")
KINDS = {"all": "기관 전체", "ex": "금융투자 제외"}


def dash(s):
    return f"{s[:4]}-{s[4:6]}-{s[6:]}"


def load():
    try:
        with gzip.open(HIST, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, EOFError):
        return {}


def save(h):
    HIST.parent.mkdir(exist_ok=True)
    tmp = HIST.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=5) as f:
        json.dump(h, f, separators=(",", ":"))
    tmp.replace(HIST)


def walk(call, last, start):
    """call(YYYYMMDD) = {날짜: 값} 을 start 까지 거슬러 부른다."""
    out, end = {}, last
    while end >= start:
        got = call(end)
        if not any(d not in out for d in got):
            break
        out.update(got)
        end = bull_price.ymd(bull_price.day(min(got)) - timedelta(days=1))
    return {d: v for d, v in out.items() if d >= dash(start)}


def flows(call, ds):
    """수급을 끝까지 거슬러 받는다. 휴장일을 넣으면 빈 응답이 올 수 있어 주가가 있는 날(ds)만 넣고,
    오래 거래정지된 구간(빈 응답)은 30거래일 건너뛴다."""
    out, i = {}, len(ds) - 1
    while i >= 0:
        got = call(ds[i].replace("-", ""))
        out.update(got)
        i = min(i, bisect_left(ds, min(got))) - 1 if got else i - 30
    return {d: v for d, v in out.items() if d >= ds[0]}


def collect(names, start):
    kis = bull_flow.Kis()
    if kis.mock:
        raise bull_flow.KisError("모의투자 키로는 과거 수급을 받을 수 없습니다")
    last = datetime.now(bull_flow.KST) - timedelta(days=0 if datetime.now(bull_flow.KST).hour >= 16 else 1)
    while not (probe := bull_flow.parse(kis.rows("005930", bull_price.ymd(last)), bull_price.ymd(last))):
        last -= timedelta(days=1)
    last, (div, _) = max(probe).replace("-", ""), bull_flow.unit(probe.values())
    h, lock, done, bad, t0 = load(), threading.Lock(), [0], [], time.time()

    def price(code):
        def call(end):
            a = bull_price.ymd(datetime.strptime(end, "%Y%m%d") - timedelta(days=140))
            return bull_price.bars(kis.get("domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100", {
                "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": a, "FID_INPUT_DATE_2": end,
                "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"}).get("output2") or [], bull_price.KR_KEYS, last)
        return call

    def one(code):
        if len(bad) >= 5 and len(bad) == done[0]:
            return
        if not (h.get(code, {}).get("from", "9") <= start and h[code]["to"] >= last):
            try:
                p = walk(price(code), last, start)
                f = flows(lambda e: bull_flow.to_eok(bull_flow.parse(kis.rows(code, e), last), div), sorted(p)) if p else {}
                with lock:
                    h[code] = {"from": start, "to": last, "f": f, "p": p}
            except bull_flow.KisError as e:
                bad.append(names[code])
                print(f"  [warn] {names[code]}: {e}")
        with lock:
            done[0] += 1
            if done[0] % 20 == 0:
                save(h)
                print(f"  bull_pair {done[0]}/{len(names)} ({time.time() - t0:.0f}초)", flush=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, names))
    save(h)
    if bad:
        print(f"  [warn] 실패 {len(bad)}개 {bad[:8]} — 다시 실행하면 이어서 받습니다")
    return h


def series(h):
    """[(code, 시가, 종가, 거래대금(억), 외국인, 기관, 금융투자, 개인, 투신, 사모, 연기금)] 을 공통 날짜 축에 맞춘다. 없는 날은 None."""
    days = sorted({d for e in h.values() for d in e["p"]})
    out, cut = [], 0
    for c, e in h.items():
        f, p = e["f"], e["p"]
        ds = sorted(p)
        if len(ds) < 30:
            continue
        # 날짜가 하루 밀려 온 수급은 뺀다: 수급의 종가(수정 전)와 주가의 비율이 앞뒤 20일과 다르고 옆 날과 맞는 날
        r = [f[d][0] / p[d][3] if d in f else None for d in ds]
        drop = set()
        for i, d in enumerate(ds):
            if r[i] is None:
                continue
            near = sorted(x for x in r[max(0, i - 20):i + 21] if x)
            m = near[len(near) // 2]
            if abs(r[i] / m - 1) > 0.004 and any(0 <= j < len(ds) and abs(f[d][0] / m / p[ds[j]][3] - 1) < 0.001 for j in (i - 1, i + 1)):
                drop.add(d)
        cut += len(drop)
        g = lambda d, i: f[d][i] if d in f and d not in drop and len(f[d]) > 4 else None
        out.append((c, [p[d][0] if d in p and p[d][4] else None for d in days], [p[d][3] if d in p else None for d in days],
                    # 수정 종가 × 수정 거래량. 분할·병합이 있어도 곱은 그대로다
                    [p[d][3] * p[d][4] / 1e8 if d in p else None for d in days],
                    *([g(d, i) for d in days] for i in (1, 2, 4, 3, 5, 6, 7))))
    return days, out, cut


def tval(x, lag):
    """날짜별 값(없는 날 None)의 평균과 t. 보유 기간이 겹치는 만큼 자기상관을 보정한다."""
    v = [a for a in x if a is not None]
    if len(v) < 40:
        return None, None
    m = sum(v) / len(v)
    e = [0 if a is None else a - m for a in x]
    s = sum(a * a for a in e)
    for k in range(1, min(lag, len(e) - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * sum(a * b for a, b in zip(e, e[k:]))
    return m, m / math.sqrt(s) * len(v) if s > 0 else 0


def study(h):
    days, S, cut = series(h)
    D, R, base = len(days), {}, {}
    ret = {}
    for n in HOLD:
        for c, o, cl, *_ in S:
            ret[c, n] = [cl[t + n] / o[t + 1] - 1 if t + n < D and o[t + 1] and cl[t + n] else None for t in range(D)]
        A = [[r for c, *_ in S if (r := ret[c, n][t]) is not None] for t in range(D)]
        base[n] = [(sum(a) / len(a), sorted(a)[len(a) // 2]) if len(a) >= 20 else None for a in A]
    for kind in KINDS:
        for w in WIN:
            hit = [[[] for _ in range(D)] for _ in STATES]
            for c, _, _, amt, fr, og, sc, *_ in S:
                inst = og if kind == "all" else [None if a is None or b is None else a - b for a, b in zip(og, sc)]
                for t in range(w - 1, D):
                    a, f, i = amt[t - w + 1:t + 1], fr[t - w + 1:t + 1], inst[t - w + 1:t + 1]
                    if None in a or None in f or None in i or not amt[t] or (s := sum(a)) <= 0:
                        continue
                    f, i = sum(f) / s, sum(i) / s
                    if abs(f) >= MIN and abs(i) >= MIN:
                        hit[(0 if i > 0 else 2) if f > 0 else (3 if i > 0 else 1)][t].append(c)
            for q, _ in enumerate(STATES):
                row = R.setdefault(f"{kind}|{w}", [])
                cell = {}
                for n in HOLD:
                    x, N, win = [], 0, 0
                    for t in range(D):
                        b = base[n][t]
                        v = [r for c in hit[q][t] if (r := ret[c, n][t]) is not None] if b else []
                        x.append(sum(v) / len(v) - b[0] if v else None)
                        N += len(v)
                        win += sum(r > b[1] for r in v)
                    m, t = tval(x, n)
                    if m is None:
                        continue
                    half = [sum(z) / len(z) if (z := [a for a in part if a is not None]) else None for part in (x[:D // 2], x[D // 2:])]
                    cell[n] = [round(m * 100, 2), round(t, 1), round(win / N * 100, 1), N, *(None if a is None else round(a * 100, 2) for a in half)]
                row.append(cell)
    flat = {n: round(sum(b[0] for b in base[n] if b) / max(1, sum(1 for b in base[n] if b)) * 100, 1) for n in HOLD}
    return {"from": days[0], "to": days[-1], "mid": days[D // 2], "days": D, "n": len(S), "min": MIN, "base": flat, "R": R}, cut


def show(o, cut):
    print(f"{o['from']}~{o['to']} {o['days']}거래일, {o['n']}개 기업, 날짜가 어긋난 {cut}일 제외. 전체 평균 수익률 {o['base']}")
    print("값 = 같은 날 평균과의 차이(%), t, 그날 중앙값을 이긴 비율, 건수, 앞 절반 / 뒤 절반")
    for k, rows in o["R"].items():
        kind, w = k.split("|")
        print(f"\n[{KINDS[kind]}, {w}일 합계]")
        for q, cell in enumerate(rows):
            print(f"  {STATES[q]:<12}", " | ".join(f"{n}일 {c[0]:+.2f} t{c[1]:+.1f} {c[2]:.0f}% {c[3]:,}건 ({c[4]}/{c[5]})" for n, c in cell.items()))


def test():
    """함께 산 다음 5일에만 +1% 씩 심는다 → 1일 신호의 '함께 매수' 5일이 +1% 근처, 나머지는 뚜렷하지 않아야 한다."""
    g = random.Random(7)
    ds = [f"{datetime(2024, 1, 1) + timedelta(days=i):%Y-%m-%d}" for i in range(420)]
    h = {}
    for k in range(60):
        px, push, f, p = 10000.0, [0] * 430, {}, {}
        for i, d in enumerate(ds):
            op = px
            px *= math.exp(g.gauss(0, .015) + push[i])
            p[d] = [op, max(op, px), min(op, px), px, 1e6]
            a = px * 1e6 / 1e8
            x, y, z = (g.gauss(0, .05) * a for _ in range(3))
            f[d] = [px, x, y + z, -x - y - z, z, y, 0, 0, 0, 0, 0]
            if x / a >= MIN and (y + z) / a >= MIN:
                for j in range(1, 6):
                    push[i + j] += .002
        h[str(k)] = {"f": f, "p": p}
    o, _ = study(h)
    show(o, 0)
    c = o["R"]["all|1"]
    ok = 0.5 < c[0][5][0] < 1.1 and c[0][5][1] > 4 and all(abs(o["R"]["all|1"][q][5][0]) < .5 for q in (1, 2, 3))
    print("\n자체 점검", "통과" if ok else "실패")
    return ok


def main(args):
    if "--test" in args:
        return test()
    names = json.loads(bull_flow.CODES.read_text(encoding="utf-8"))
    start = args[args.index("--from") + 1] if "--from" in args else START
    h = load() if "--calc" in args else collect(names, start)
    if not h:
        print("[fail] bull_pair: 보관분이 없습니다")
        return False
    o, cut = study({c: e for c, e in h.items() if c in names})
    show(o, cut)
    from tools import bull_turn          # 같은 자료로 저점·추세 때 누가 샀는지도 계산해 한 파일에 넣는다
    o["turn"], cut = bull_turn.study({c: e for c, e in h.items() if c in names})
    print("\n===== 저점과 추세 (bull_turn.py) =====")
    bull_turn.show(o["turn"], cut)
    if "--dry" not in args:
        OUT.write_text(bull_flow.seal(o), encoding="utf-8")
        print(f"[ok]   bull_pair: {OUT.name} 저장")
    return True


if __name__ == "__main__":
    from fetch import load_dotenv
    load_dotenv()
    try:
        sys.exit(0 if main(sys.argv[1:]) else 1)
    except bull_flow.KisError as e:
        sys.exit(f"[fail] bull_pair: {e}")

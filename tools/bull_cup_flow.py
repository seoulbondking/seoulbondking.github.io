"""컵앤핸들 돌파에 외국인·기관 순매수가 붙었을 때 성과가 나은지 본다.

    python tools/bull_cup_bt.py 폴더 --signals data/bull_cup_sig.json   돌파 신호와 이후 수익률 뽑기(아무 PC)
    python tools/bull_cup_flow.py --fetch     신호마다 직전 수급을 한 번씩 조회(JM PC, .env 키 필요, 1~3분)
    python tools/bull_cup_flow.py             보관한 수급으로 계산만

수급은 2019-11 부터 나온다. 돌파일까지의 N일 순매수 합계 ÷ 같은 기간 거래대금이 1% 이상이면 '샀다', -1% 이하면 '팔았다'(#pair 와 같은 기준).
수급은 장이 끝난 뒤 나오고 매수는 다음 날 시가라 미리 알 수 없는 정보는 쓰지 않는다.
보관: data/bull_cup_sig.json, data/bull_cup_flow.json (커밋 금지)
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SIG, FLOW = ROOT / "data" / "bull_cup_sig.json", ROOT / "data" / "bull_cup_flow.json"
MIN = 0.01


def fetch():
    from fetch import load_dotenv
    from tools import bull_flow
    load_dotenv()
    sig, kis = json.loads(SIG.read_text(encoding="utf-8"))["rows"], bull_flow.Kis()
    if kis.mock:
        sys.exit("모의투자 키로는 과거 수급을 받을 수 없습니다")
    got = json.loads(FLOW.read_text(encoding="utf-8")) if FLOW.exists() else {}
    div, name = bull_flow.unit(bull_flow.parse(kis.rows("005930", "20261230"), "20261230").values())
    print("원자료 단위", name)
    bad = []

    def one(s):
        k, d = f"{s['code']}|{s['d']}", s["d"].replace("-", "")
        if k in got:
            return
        try:
            got[k] = bull_flow.to_eok(bull_flow.parse(kis.rows(s["code"], d), d), div)
        except bull_flow.KisError as e:
            bad.append(f"{k} {e}")

    t = time.time()
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, sig))
    FLOW.write_text(json.dumps(got, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"신호 {len(sig)}개, 받음 {sum(1 for v in got.values() if v)}, 빈 응답 {sum(1 for v in got.values() if not v)}, 실패 {len(bad)} {bad[:5]} ({time.time() - t:.0f}초)")


def boot(x, g, m, n=4000):
    """g 인 신호와 아닌 신호의 평균 차이와 95% 구간(달 단위로 다시 뽑음)."""
    import numpy as np
    rng = np.random.default_rng(0)
    u, k = np.unique(m, return_inverse=True)
    a = [np.bincount(k, w, len(u)) for w in (x * g, g, x * ~g, ~g)]
    j = rng.integers(0, len(u), (n, len(u)))
    b = [v[j].sum(1) for v in a]
    with np.errstate(all="ignore"):
        d = b[0] / b[1] - b[2] / b[3]
    return x[g].mean() - x[~g].mean(), *np.nanpercentile(d, [2.5, 97.5])


def calc():
    import numpy as np
    sig, flow = json.loads(SIG.read_text(encoding="utf-8"))["rows"], json.loads(FLOW.read_text(encoding="utf-8"))
    S, why = [], {"수급 없음": 0, "날짜·종가 불일치": 0}
    for s in sig:
        f = flow.get(f"{s['code']}|{s['d']}") or {}
        ds = [d for d, v in s["amt"].items() if v > 0][-20:]
        if len(ds) < 20 or any(d not in f for d in ds):
            why["수급 없음"] += 1
            continue
        # 수급의 종가는 나중의 분할·증자까지 반영한 값이다. 비율이 1 이 아니라고 빼면 훗날 분할한 종목만 빠지므로, 날마다 같은지만 본다
        q = [f[d][0] / s["px"][d] for d in ds]
        m = sorted(q)[len(q) // 2]
        if any(abs(x / m - 1) > .004 for x in q):
            why["날짜·종가 불일치"] += 1
            continue
        for w in (1, 5, 20):
            a = sum(s["amt"][d] for d in ds[-w:])
            s[f"f{w}"], s[f"i{w}"] = (sum(f[d][j] for d in ds[-w:]) / a for j in (1, 2))
            s[f"x{w}"] = s[f"i{w}"] - sum(f[d][4] for d in ds[-w:]) / a if all(len(f[d]) > 4 for d in ds[-w:]) else None
        S.append(s)
    print(f"신호 {len(sig)}개 중 {len(S)}개 사용, 제외 {why}, {min(s['d'] for s in S)}~{max(s['d'] for s in S)}" if S else why)
    M = np.array([s["d"][:7] for s in S])
    G = {"함께 매수": lambda f, i: (f >= MIN) & (i >= MIN), "외국인 매수": lambda f, i: f >= MIN, "기관 매수": lambda f, i: i >= MIN,
         "외국인만 매수(기관 매도)": lambda f, i: (f >= MIN) & (i <= -MIN), "기관만 매수(외국인 매도)": lambda f, i: (i >= MIN) & (f <= -MIN),
         "둘 다 안 삼": lambda f, i: (f < MIN) & (i < MIN)}
    cap = np.array([s["cap"] for s in S])
    day = np.array([s["d"] for s in S])
    vol = np.array([s["vr"] >= 1.4 for s in S])
    P = (("돌파 전체", vol | True, ("20일 보유", "60일 보유", "120일 보유"), (1, 5, 20)), ("거래량 실린 돌파", vol, ("60일 보유",), (1, 5, 20)),
         ("모든 기준 충족", vol & np.array([not s["miss"] for s in S]), ("60일 보유",), (5, 20)), ("시총 3천억 이상", cap >= 3000, ("60일 보유",), (5,)),
         ("시총 3천억 미만", cap < 3000, ("60일 보유",), (5,)), ("2022년까지", day < "2023", ("60일 보유",), (5,)), ("2023년부터", day >= "2023", ("60일 보유",), (5,)))
    print("묶음: 번수 / 비용 뺀 평균 / 중앙값 / 이익 비율 / 같은 날 전 종목 평균 대비 | 나머지 신호: 같은 순서 | 대비 차이와 95% 구간(* 는 0 을 벗어남)")
    for pick, ok, N, W in P:
        for n in N:
            r, e = (np.array([np.nan if s[k][n] is None else s[k][n] for s in S]) for k in "re")
            z = ok & ~np.isnan(r)
            q = lambda g: f"{g.sum():3d} {r[z][g].mean() - .005:+6.1%} {np.median(r[z][g]) - .005:+6.1%} {(r[z][g] > .005).mean():4.0%} {e[z][g].mean():+6.1%}"
            print(f"\n[{pick}, {n}] {q(np.ones(z.sum(), bool))}")
            for w in W:
                f, i, x = (np.array([np.nan if s[f"{k}{w}"] is None else s[f"{k}{w}"] for s in S]) for k in "fix")
                H = {k: fn(f, i) for k, fn in G.items()} | {"함께 매수(금융투자 제외)": (f >= MIN) & (x >= MIN)}
                for name, g in H.items():
                    g = g[z]
                    if min(g.sum(), (~g).sum()) < 10:
                        continue
                    d, lo, hi = boot(e[z], g, M[z])
                    print(f"  {w}일 {name}: {q(g)} | {q(~g)} | {d:+.1%} ({lo:+.1%}~{hi:+.1%}){' *' if lo * hi > 0 else ''}")
    h = ROOT / "data" / "bull_hist.json.gz"
    if h.exists():                       # 따로 받아 둔 보관분과 같은 값인지
        import gzip
        H = json.loads(gzip.open(h, "rt", encoding="utf-8").read())
        v = [abs(a - b) for s in sig if s["code"] in H for d, y in flow[f"{s['code']}|{s['d']}"].items() if d in H[s["code"]]["f"] for a, b in zip(y[1:4], H[s["code"]]["f"][d][1:4])]
        print(f"\n보관분 대조 {len(v)}건, 0.01억 넘게 다른 것 {sum(a > .011 for a in v)}건")
    return S


if __name__ == "__main__":
    if "--fetch" in sys.argv:
        fetch()
    else:
        calc()

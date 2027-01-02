"""Bull Box 현황판(#board) 자료. bull_all.py 의 run 이 부른다. 화면은 docs/bullbox/board.js.

국내 docs/data/bull_board_kr.enc  거래소 전 종목 시세(bull_all 의 arc)로 만든다. 기업 그룹은 Bull Box 섹터 분류를 화면이 붙인다.
미국 docs/data/bull_board_us.enc  bull_us.txt 의 종목(S&P 500, 나스닥 100, 관심 종목). 한국투자증권 API 가 있어야 하고, 없으면 지난 파일을 그대로 둔다.
      bull_price.py 가 이미 받은 종목은 보관분을 쓰고 나머지만 종목당 1회(최근 100일) 받는다. 550종목에 2분 안팎.
      그날 종가를 이미 다 받았으면(오후 수집) 다시 받지 않는다.
등락률은 화면이 종가로 계산한다. 2026-12-31 미국 종가 20종목을 다른 시황 자료와 대조해 모두 맞았다.
따로 실행: python tools/bull_board.py (현황판만 새로 받는다)
미국 지수 코드는 문서에 목록이 없어, 같은 지수를 따르는 ETF 와 하루 등락률이 맞을 때만 쓴다. 안 맞으면 ETF 를 대신 싣는다.
"""
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

N = 21                                   # 20거래일 추이에 필요한 종가 수
# 이름: (지수 코드 후보, 견줄 ETF, ETF 거래소)
INDEX = {"S&P 500": (("SPX",), "SPY", "AMS"), "나스닥 종합": (("COMP",), "ONEQ", "NAS"),
         "나스닥 100": (("NDX",), "QQQ", "NAS"), "다우": ((".DJI",), "DIA", "AMS"),
         "필라델피아 반도체": (("SOX", ".SOX"), "SOXX", "NAS")}


def groups():
    """[(그룹, [(종목코드, 거래소, 지수, 이름), ...]), ...]"""
    out = []
    for line in Path(__file__).with_name("bull_us.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("["):
            out.append((line.strip()[1:-1], []))
        elif line and not line.startswith("#"):
            out[-1][1].append(tuple(line.strip().split(" ", 3)))
    return out


def firms():
    return {t: ex for _, v in groups() for t, ex, _, _ in v}


def kr(arc, idx, names):
    """거래가 없던 날(정지)과 어제 종가가 없는 새 종목은 상승·하락에서 뺀다."""
    days, br, c, halt = arc["days"][-N:], {"코스피": [0, 0, 0], "코스닥": [0, 0, 0]}, {}, []
    for code, e in arc["s"].items():
        p = e["p"][-N:]
        if code in names:
            c[names[code]] = [None] * (len(days) - len(p)) + [int(b[3]) if b[3] == int(b[3]) else b[3] for b in p]
            if not p[-1][4]:
                halt.append(names[code])
        if len(p) > 1 and p[-1][4]:
            d = p[-1][3] - p[-2][3]
            br[e["m"]][0 if d > 0.005 else 1 if d < -0.005 else 2] += 1
    return {"days": days, "i": {k: v[-N:] for k, v in idx.items()}, "br": br, "c": c, "halt": halt}


def index(kis, code, last):
    a = f"{datetime.strptime(last, '%Y%m%d') - timedelta(days=60):%Y%m%d}"
    r = kis.get("overseas-price/v1/quotations/inquire-daily-chartprice", "FHKST03030100", {
        "FID_COND_MRKT_DIV_CODE": "N", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": a, "FID_INPUT_DATE_2": last,
        "FID_PERIOD_DIV_CODE": "D"}).get("output2") or []
    out = {}
    for x in r:
        d = str(x.get("stck_bsop_date", ""))
        try:
            v = float(x.get("ovrs_nmix_prpr") or 0)
        except ValueError:
            continue
        if len(d) == 8 and d <= last and v:
            out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = v
    return out


def same(a, b, days, loose=1):
    """지수 a 와 ETF b 의 하루 등락률이 맞는지. 배당락 하루쯤은 어긋나므로 중앙값과 마지막 날을 본다."""
    if any(d not in a or d not in b for d in days[-2:]):
        return False
    q = [abs(a[y] / a[x] - b[y] / b[x]) for x, y in zip(days, days[1:]) if all(d in s for d in (x, y) for s in (a, b))]
    return len(q) >= 10 and statistics.median(q) < 0.0015 * loose and q[-1] < 0.004 * loose


def us(px, idx, etf):
    """px {종목코드: {날짜: 종가}}. 거래일은 절반 넘는 종목에 있는 날로 정한다."""
    cnt = {}
    for p in px.values():
        for d in p:
            cnt[d] = cnt.get(d, 0) + 1
    days = sorted(d for d, k in cnt.items() if k > len(px) / 2)[-N:]
    at = lambda p: [p.get(d) for d in days]
    ok = {t: at(p) for t, p in px.items() if p.get(days[-1]) and p.get(days[-2])}
    I = []
    for n, (_, t, _) in INDEX.items():
        e = etf.get(t, {})
        # SOXX 는 비슷하지만 다른 반도체 지수를 따라 조금 더 어긋난다
        if idx.get(n) and same(idx[n], e, days, 3 if t == "SOXX" else 1):
            I.append([n, at(idx[n])])
        elif len(days) > 1 and all(e.get(d) for d in days[-2:]):
            print(f"  [warn] bull_board: {n} 지수를 {'확인하지 못해' if idx.get(n) else '받지 못해'} ETF({t})를 싣습니다")
            I.append([f"{'반도체' if t == 'SOXX' else n} ETF({t})", at(e)])
    return {"days": days, "i": I, "want": len(firms()),
            "g": [[g, [[n, t, ok[t], k] for t, _, k, n in v if t in ok]] for g, v in groups()]}


def fetch_us(kis, now):
    from tools import bull_flow, bull_price
    last = bull_price.closed("US", now)
    try:
        kept = json.loads(bull_flow.PRICE_ARCHIVE.read_text(encoding="utf-8"))["p"]
    except (OSError, ValueError, KeyError):
        kept = {}
    have = {sym: kept[n] for n, (ex, sym) in bull_price.OVERSEAS.items() if ex in bull_price.US and kept.get(n)}
    want = firms()
    want.update({t: ex for _, t, ex in INDEX.values()})
    newest = max((max(p) for p in have.values()), default="")
    px, bad = {}, []

    def one(j):
        t, ex = j
        if newest and newest in have.get(t, {}):
            px[t] = {d: b[3] for d, b in have[t].items()}
            return
        try:
            got = bull_price.overseas(kis, ex, t, {}, "9999", True, now)      # start 를 뒤로 두어 한 번만 부른다
            if got:
                px[t] = {d: b[3] for d, b in got.items()}
            else:
                bad.append(t)
        except bull_flow.KisError as e:
            bad.append(f"{t}({e})")

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, want.items()))
    idx = {}
    for n, (codes, _, _) in INDEX.items():
        for c in codes:
            try:
                idx[n] = index(kis, c, last)
            except bull_flow.KisError as e:
                print(f"  [warn] bull_board: 지수 {n} {c}: {e}")
            if idx.get(n):
                break
    if bad:
        print(f"  [warn] bull_board: 시세를 받지 못한 종목 {len(bad)}개 {bad[:8]}")
    etf = {t: px.pop(t, {}) for _, t, _ in INDEX.values()}
    return us(px, idx, etf) if len(px) >= 20 else None


def stamp(now):
    """이 값이 같으면 다시 받을 것이 없다: 미국 기준일과 종목 파일의 내용."""
    from tools import bull_price
    return bull_price.closed("US", now) + bull_price.digest(groups())


def run(arc, idx, kis, now):
    from tools import bull_all, bull_flow
    data = bull_all.ROOT / "docs" / "data"
    k = kr(arc, idx, json.loads(bull_flow.CODES.read_text(encoding="utf-8")))
    bull_all.put(k, data / "bull_board_kr.enc", "bull_board_kr_out.json")
    print(f"[ok]   bull_board: 국내 {len(k['c'])}개 기업 ({k['days'][-1]}), 상승·하락·보합 {k['br']}")
    if not kis:
        return
    mark, last = bull_all.ARCHIVE.with_name("bull_board_us_last.txt"), stamp(now)
    if mark.exists() and mark.read_text() == last and (data / "bull_board_us.enc").exists():
        print("[ok]   bull_board: 미국은 오늘 이미 받았습니다")
        return
    u = fetch_us(kis, now)
    if not u:
        print("  [warn] bull_board: 미국 시세를 거의 받지 못해 지난 자료를 그대로 둡니다")
        return
    bull_all.put(u, data / "bull_board_us.enc", "bull_board_us_out.json")
    n = len({f[1] for _, v in u["g"] for f in v})
    if n >= u["want"] * 0.98 and len(u["i"]) == len(INDEX):
        mark.write_text(last)
    print(f"[ok]   bull_board: 미국 {n}/{u['want']}개 종목 ({u['days'][-1]}), 지수 "
          + ", ".join(f"{a} {(v[-1] / v[-2] - 1) * 100:+.2f}%" for a, v in u["i"] if v[-1] and v[-2]))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from fetch import load_dotenv
    from tools import bull_all, bull_flow
    load_dotenv()
    t = datetime.now(bull_all.KST)
    a = bull_all.refresh(t)
    run(a, bull_all.indices(a["days"]), bull_flow.Kis(), t)

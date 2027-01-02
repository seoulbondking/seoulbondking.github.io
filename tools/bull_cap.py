"""Bull Box 시가총액. bull_all.py 가 불러 docs/data/bull_cap.enc 를 만든다 (따로 실행하지 않는다).

날마다의 시가총액을 모두 싣지 않고 주식 수가 바뀐 날만 싣는다. 화면이 수정주가에 곱해 추이를 그린다.
    s[코드] = [[날짜, 주식 수], ...]   그날부터의 주식 수. 분할·증자로 고친 주가에 맞춰 놓아 곱하면 그날의 실제 시가총액이 된다
    p[코드] = 우선주 시가총액(억원), 우선주가 있는 회사만
    w       = 권리락 뒤 새 주식이 아직 상장되지 않은 종목(주식 수를 어림한 것)
    o[기업] = 해외 기업의 [[날짜, 주식 수], ...]. 한국투자증권이 지금 값만 줘서, 처음 받은 날 이전은 그 수를 그대로 쓴다
국내: 거래소 전 종목표의 상장주식 수(bull_all.py 의 "sh"). 네이버 증권처럼 보통주만이다.
보관: data/bull_cap_os.json (커밋 금지)
"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data" / "bull_cap.enc"
KEEP = ROOT / "data" / "bull_cap_os.json"
WAIT = 90                                # 권리락 뒤 새 주식이 상장되기까지 기다려 볼 거래일

# 한국투자증권은 상장된 한 종류의 주식만 센다(알파벳이면 클래스 A 만). 빠진 주식을 여기서 더한다.
# 분기 보고서 표지·투자설명서에 적힌 값(2026-09~11월)이라 가끔 새 보고서로 고칠 것
EXTRA = {
    "알파벳": 827_000_000 + 5_579_000_000,       # 클래스 B + C, 10-21
    "메타": 341_768_886, "코어위브": 90_277_992, "쿠팡": 158_000_000, "클라우드플레어": 33_298_000,     # 클래스 B
    "옥타": 7_631_561, "센티넬원": 5_804_576, "네비우스": 33_305_053, "스페이스X": 5_334_522_491,
    "앤트로픽": 5_636_538_278,                   # 클래스 N (투자설명서 424B4)
    "CATL": 218_300_300, "BYD": 3_683_400_000,   # 홍콩 상장 주식. 중국 관행대로 본토 주가로 친다
}
# 유통 주식만 세는 곳은 전체 주식 수로 바꾼다 (CXMT 3분기 보고서 678.84억 주, 유니트리 상장 공고)
TOTAL = {"CXMT": 67_884_000_000, "유니트리": 404_464_340}


def smooth(ev, days):
    """([[날짜, 주식 수]], 아직 새 주식을 기다리는지). 권리락으로 주가만 먼저 내려간 기간에는 시가총액이 반토막 난 것처럼
    나오므로, 새 주식이 상장되면 그 주식 수를 권리락일부터 쓴다. 상장 전이면 조정 비율로 어림한 앞의 값을 그대로 둔다."""
    out, i, wait = [], 0, False
    while i < len(ev):
        d, n, *mark = ev[i]
        if mark and out:
            base, j = out[-1][1], i + 1
            while j < len(ev) and ev[j][1] < base * 0.985:
                j += 1
            gap = sum(d <= x < (ev[j][0] if j < len(ev) else "9") for x in days)
            if gap <= WAIT:
                if j == len(ev):
                    wait = True
                    break
                out.append([d, ev[j][1]])
                i = j + 1
                continue
        out.append([d, n])
        i += 1
    return [[d, round(n)] for d, n in out], wait


def overseas(kis, now):
    """해외 기업의 주식 수. EXTRA·TOTAL 로 회사 전체에 맞춘다."""
    from tools import bull_price
    try:
        old = json.loads(KEEP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    if not kis:
        return old
    bad, day = [], f"{now:%Y-%m-%d}"

    def one(j):
        n, (ex, sym) = j
        try:
            for x in [ex] + [u for u in bull_price.US if ex in bull_price.US and u != ex]:
                o = kis.get("overseas-price/v1/quotations/price-detail", "HHDFS76200200", {"AUTH": "", "EXCD": x, "SYMB": sym}).get("output") or {}
                sh = bull_price.num(o.get("shar"))
                if sh and bull_price.num(o.get("last")):
                    return n, round(TOTAL.get(n) or sh + EXTRA.get(n, 0))
        except Exception as e:
            print(f"  [warn] 주식 수 {n}: {type(e).__name__} {e}") if len(bad) < 3 else None
        bad.append(n)
        return n, None

    with ThreadPoolExecutor(4) as ex:
        for n, sh in ex.map(one, bull_price.OVERSEAS.items()):
            ev = old.get(n)
            if not sh or ev and ev[-1][1] == sh:
                continue
            # 크게 바뀌면 액면분할로 보고 새로 시작한다. 주가도 1년치가 분할에 맞춰 고쳐진다
            old[n] = ev + [[day, sh]] if ev and 0.7 < sh / ev[-1][1] < 1.4 else [[day, sh]]
    if bad:
        print(f"  [warn] 주식 수를 받지 못한 해외 기업 {len(bad)}곳 {bad[:5]}")
    KEEP.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    return old


def build(arc):
    days, s, wait = arc["days"], {}, []
    for c, e in arc["s"].items():
        if not e["sh"]:
            continue
        ev, w = smooth(e["sh"], days)
        k = sum(d <= days[0] for d, _ in ev)             # 보관 기간보다 오래된 기록은 마지막 하나만
        s[c] = ev[max(0, k - 1):]
        if w:
            wait.append(c)
    return {"last": days[-1], "s": s, "w": wait, "p": {c: round(e["pf"] / 1e8) for c, e in arc["s"].items() if e.get("pf")}}


def run(arc, kis, now):
    from tools import bull_all
    o = build(arc)
    o["o"] = overseas(kis, now)
    bull_all.put(o, OUT, "bull_cap_out.json")
    print(f"[ok]   bull_cap: 시가총액 국내 {len(o['s'])}개(새 주식 상장 대기 {len(o['w'])}개), 해외 {len(o['o'])}개 ({o['last']} 종가)")

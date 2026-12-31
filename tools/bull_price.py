"""Bull Box 기업별 일봉. bull_flow.py 가 불러 쓴다 (따로 실행하지 않는다).

국내: 평소에는 수급 응답에 같이 오는 시가·고가·저가·종가·거래량을 그대로 써서 추가 호출이 없다.
      처음이거나 액면분할처럼 값이 튀면 기간별시세(수정주가)로 1년치를 다시 받는다.
      작은 수정(무상증자 등)도 놓치지 않게 날마다 20곳 중 1곳씩 돌아가며 1년치를 새로 받는다.
      마지막 거래일 종가는 정규장 종가와 1% 안쪽으로 다를 수 있다. 다음 거래일에 받으면 정규장 종가로
      바뀐다 (2026-12-30 거래소 자료와 12곳 대조: 12-28·29 는 모두 일치, 12-30 은 10곳이 다름).
해외: 기업당 1회(최근 100일). 아직 장이 안 끝난 날은 뺀다. 겹치는 날 종가가 달라졌으면 1년치를 다시 받는다.

저장이 둘로 나뉜다. 매번 1년치를 새로 잠가 올리면 저장소가 금방 커지기 때문이다.
    docs/data/bull_price.enc   지난달 말까지 1년치. 달이 바뀌거나 값이 고쳐질 때만 바뀐다
    bull_flow.enc 의 price     이번 달 것만
보관: data/bull_price.json (평문, 커밋 금지)
"""
import hashlib
import json
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

# 기업명: (거래소, 종목코드). 미국은 거래소가 틀려도 셋을 차례로 찾는다.
# 라이너스(호주)는 API 가 다루지 않고, 비상장사는 뺐다. 새로 상장하면 여기에 한 줄 더할 것
OVERSEAS = {
    "마이크론": ("NAS", "MU"), "샌디스크": ("NAS", "SNDK"), "엔비디아": ("NAS", "NVDA"), "AMD": ("NAS", "AMD"),
    "브로드컴": ("NAS", "AVGO"), "TSMC": ("NYS", "TSM"), "인텔": ("NAS", "INTC"), "ASML": ("NAS", "ASML"),
    "AMAT": ("NAS", "AMAT"), "램리서치": ("NAS", "LRCX"), "KLA": ("NAS", "KLAC"), "루멘텀": ("NAS", "LITE"),
    "코히런트": ("NYS", "COHR"), "이튼": ("NYS", "ETN"), "GE버노바": ("NYS", "GEV"), "블룸에너지": ("NYS", "BE"),
    "테슬라": ("NAS", "TSLA"), "팔로알토": ("NAS", "PANW"), "크라우드스트라이크": ("NAS", "CRWD"),
    "옥타": ("NAS", "OKTA"), "포티넷": ("NAS", "FTNT"), "클라우드플레어": ("NYS", "NET"), "센티넬원": ("NYS", "S"),
    "알파벳": ("NAS", "GOOGL"), "마이크로소프트": ("NAS", "MSFT"), "아마존": ("NAS", "AMZN"), "메타": ("NAS", "META"),
    "오라클": ("NYS", "ORCL"), "코어위브": ("NAS", "CRWV"), "네비우스": ("NAS", "NBIS"), "앤트로픽": ("NAS", "ANT"),
    "스페이스X": ("NAS", "SPCX"), "로켓랩": ("NAS", "RKLB"), "MP머티리얼즈": ("NYS", "MP"),
    "USA레어어스": ("NAS", "USAR"), "크리티컬메탈스": ("NAS", "CRML"), "쿠팡": ("NYS", "CPNG"),
    "키옥시아": ("TSE", "285A"), "CXMT": ("SHS", "688825"), "유니트리": ("SHS", "688836"),
    "CATL": ("SZS", "300750"), "BYD": ("SZS", "002594"),
}
US = ("NAS", "NYS", "AMS")
MARKET = {"TSE": "JP", "SHS": "CN", "SZS": "CN"}
YEAR = 366


def closed(market, now):
    """장이 끝난 마지막 날짜. now 는 한국 시각이고, 미국 마감은 겨울 06시, 중국은 16시, 일본은 15시 30분이다."""
    d = now - timedelta(days=1 if now.hour >= 7 else 2) if market == "US" else \
        now if now.hour >= 17 else now - timedelta(days=1)
    return ymd(d)


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def bars(raw, keys, last="99999999"):
    out = {}
    for r in raw:
        d = str(r.get(keys[0], ""))
        o, h, l, c, v = (num(r.get(k)) for k in keys[1:])
        if len(d) != 8 or d > last or not c or v is None or None in (o, h, l):
            continue
        if not (o and h and l):          # 거래정지일은 시·고·저가가 0 으로 온다
            o = h = l = c
        out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = [int(x) if x == int(x) else round(x, 4) for x in (o, h, l, c, v)]
    return out


KR_KEYS = ("stck_bsop_date", "stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol")
OS_KEYS = ("xymd", "open", "high", "low", "clos", "tvol")
ymd = lambda d: f"{d:%Y%m%d}"
day = lambda s: datetime.strptime(s, "%Y-%m-%d")


def back(call, last, start):
    """100일씩 거슬러 올라가며 start 까지 받는다."""
    out, end = {}, last
    for _ in range(6):
        got = call(end)
        if not any(d not in out for d in got):
            break
        out.update(got)
        if min(got) <= start:
            break
        end = ymd(day(min(got)) - timedelta(days=1))
    return out


def joins(old, got):
    """보관분에 이어 붙여도 되는지: 날짜가 맞닿고, 겹치는 날 종가가 그대로인지(수정주가가 바뀌지 않았는지)."""
    edge = max(old)
    return min(got) <= edge and all(abs(got[d][3] / old[d][3] - 1) < 0.005 for d in got if d in old and d < edge)


def kr(kis, code, old, raw, last, start, full):
    """raw: 이번에 받은 수급 응답(최근 약 30일). 이어 붙일 수 있으면 그것으로 끝낸다."""
    if old and not full:
        got = bars(raw, KR_KEYS, last)
        edge = max(old)
        if got and min(got) <= edge:
            new = {**old, **{d: v for d, v in got.items() if d >= edge}}
            ds = sorted(d for d in new if d >= edge or d == max((x for x in old if x < edge), default=edge))
            # 하루 가격제한폭이 30% 라 그보다 크게 뛰면 분할·병합 등으로 본다
            if all(0.69 < new[b][3] / new[a][3] < 1.31 for a, b in zip(ds, ds[1:])):
                return new

    def call(end):
        a = ymd(datetime.strptime(end, "%Y%m%d") - timedelta(days=140))
        return bars(kis.get("domestic-stock/v1/quotations/inquire-daily-itemchartprice", "FHKST03010100", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": a, "FID_INPUT_DATE_2": end,
            "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"}).get("output2") or [], KR_KEYS, last)
    got = call(last)                     # 모의투자처럼 응답에 시·고·저가가 없거나 값이 튄 때
    if old and not full and got and joins(old, got):
        return {**old, **got}
    return {**(back(call, ymd(day(min(got)) - timedelta(days=1)), start) if got and min(got) > start else {}), **got} or old


def overseas(kis, ex, sym, old, start, full, now):
    last = closed(MARKET.get(ex, "US"), now)
    old = {d: v for d, v in old.items() if d.replace("-", "") <= last}
    def fetch(x):
        return lambda end: bars(kis.get("overseas-price/v1/quotations/dailyprice", "HHDFS76240000", {
            "AUTH": "", "EXCD": x, "SYMB": sym, "GUBN": "0", "BYMD": end, "MODP": "1"}).get("output2") or [], OS_KEYS, last)
    for x in [ex] + [u for u in US if ex in US and u != ex]:
        got = fetch(x)("")
        if not got:
            continue
        if old and not full and joins(old, got):
            return {**old, **got}
        return {**back(fetch(x), ymd(day(min(got)) - timedelta(days=1)), start), **got} if min(got) > start else got
    return old


def pack(p, market, lo, hi):
    days, firms = {}, {}
    for n, a in p.items():
        days.setdefault(market[n], set()).update(d for d in a if lo <= d < hi)
    days = {m: sorted(s) for m, s in days.items()}
    for n, a in p.items():
        ds = days[market[n]]
        if any(d in a for d in ds):
            firms[n] = {"m": market[n], **{k: [a[d][i] if d in a else None for d in ds] for i, k in enumerate("ohlcv")}}
    return {"days": days, "firms": firms}


def digest(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()


def update(kis, names, raws, last, archive, out, seal, now, full=False):
    """(이번 달 꾸러미, 실패한 기업 목록). 지난달까지는 바뀌었을 때만 out 에 새로 잠가 쓴다."""
    try:
        arc = json.loads(archive.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        arc = {}
    cut = f"{last[:4]}-{last[4:6]}-01"
    turn = datetime.strptime(last, "%Y%m%d").toordinal() % 20
    if arc.get("turn") == last:
        turn = -1                        # 오늘 몫은 이미 받았다
    start = f"{day(cut) - timedelta(days=YEAR):%Y-%m-%d}"
    p, bad, lock = arc.get("p", {}), [], threading.Lock()
    jobs = [(n, "KR", c) for c, n in names.items()] + [(n, *v) for n, v in OVERSEAS.items()]

    def one(j):
        n, ex, sym = j
        old = p.get(n, {})
        again = full or zlib.crc32(n.encode()) % 20 == turn
        try:
            new = (kr(kis, sym, old, raws.get(sym, []), last, start, again) if ex == "KR"
                   else overseas(kis, ex, sym, old, start, again, now))
            err = "" if new else "시세 없음"
        except Exception as e:
            new, err = old, f"{type(e).__name__} {e}"
        with lock:
            if new:
                p[n] = {d: new[d] for d in sorted(new) if d >= start}
            if err:
                bad.append(n)
                if len(bad) <= 5:
                    print(f"  [warn] 주가 {n}: {err}")

    if full or not p:
        print("  주가 1년치를 받습니다 (처음 한 번)")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, jobs))
    market = {n: MARKET.get(ex, "KR" if ex == "KR" else "US") for n, ex, _ in jobs}
    p = {n: a for n, a in p.items() if n in market}
    base = pack(p, market, start, cut)
    h = digest(base)
    if base["firms"] and (h != arc.get("base") or not out.exists()):
        out.write_text(seal(base), encoding="utf-8")
    tmp = archive.with_suffix(".tmp")
    tmp.write_text(json.dumps({"cut": cut, "turn": last, "base": h, "p": p}, separators=(",", ":")), encoding="utf-8")
    tmp.replace(archive)
    return pack(p, market, cut, "9999"), bad, p

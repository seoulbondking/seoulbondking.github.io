"""Bull Box 현황판(#board) 자료. bull_all.py 의 run 이 부른다. 화면은 docs/bullbox/board.js.

국내 docs/data/bull_board_kr.enc  거래소 전 종목 시세(bull_all 의 arc)로 만든다. 기업 그룹은 Bull Box 섹터 분류를 화면이 붙인다.
미국 docs/data/bull_board_us.enc  아래 GROUPS 의 종목. 한국투자증권 API 가 있어야 하고, 없으면 지난 파일을 그대로 둔다.
      bull_price.py 가 이미 받은 종목은 보관분을 쓰고 나머지만 종목당 1회(최근 100일) 받는다.
등락률은 화면이 종가로 계산한다. 2026-12-31 미국 종가 20종목을 다른 시황 자료와 대조해 모두 맞았다.
미국 지수 코드는 문서에 목록이 없어, 같은 지수를 따르는 ETF 와 하루 등락률이 맞을 때만 쓴다. 안 맞으면 ETF 를 대신 싣는다.
"""
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

N = 21                                   # 20거래일 추이에 필요한 종가 수
# 그룹: "종목코드 거래소 이름". Bull Box 에 있는 기업은 이름을 똑같이 적어야 기업 화면으로 이어진다
GROUPS = {
    "AI 반도체": "NVDA NAS 엔비디아|AMD NAS AMD|AVGO NAS 브로드컴|MRVL NAS 마벨|ARM NAS Arm",
    "메모리·스토리지": "MU NAS 마이크론|SNDK NAS 샌디스크|WDC NAS 웨스턴디지털|STX NAS 씨게이트",
    "파운드리·범용 반도체": "TSM NYS TSMC|INTC NAS 인텔|QCOM NAS 퀄컴|TXN NAS 텍사스인스트루먼트",
    "반도체 장비": "ASML NAS ASML|AMAT NAS AMAT|LRCX NAS 램리서치|KLAC NAS KLA|TER NAS 테라다인",
    "반도체 설계·아날로그": "SNPS NAS 시놉시스|CDNS NAS 케이던스|ADI NAS 아날로그디바이스|MCHP NAS 마이크로칩|NXPI NAS NXP|MPWR NAS 모놀리식파워|ON NAS 온세미",
    "광통신·네트워크": "LITE NAS 루멘텀|COHR NYS 코히런트|ANET NYS 아리스타|CSCO NAS 시스코|CIEN NYS 시에나|CRDO NAS 크레도|ALAB NAS 아스테라랩스|FN NYS 패브리넷",
    "빅테크": "AAPL NAS 애플|MSFT NAS 마이크로소프트|GOOGL NAS 알파벳|AMZN NAS 아마존|META NAS 메타|NFLX NAS 넷플릭스",
    "AI 클라우드": "ORCL NYS 오라클|CRWV NAS 코어위브|NBIS NAS 네비우스|IREN NAS 아이렌|APLD NAS 어플라이드디지털|CORZ NAS 코어사이언티픽",
    "소프트웨어": "PLTR NAS 팔란티어|CRM NYS 세일즈포스|NOW NYS 서비스나우|ADBE NAS 어도비|SNOW NYS 스노우플레이크|DDOG NAS 데이터독|INTU NAS 인튜이트",
    "사이버보안": "PANW NAS 팔로알토|CRWD NAS 크라우드스트라이크|FTNT NAS 포티넷|ZS NAS 지스케일러|NET NYS 클라우드플레어|OKTA NAS 옥타|S NYS 센티넬원",
    "양자컴퓨팅": "IONQ NYS 아이온큐|RGTI NAS 리게티|QBTS NYS 디웨이브|QUBT NAS 퀀텀컴퓨팅",
    "전력기기·데이터센터": "GEV NYS GE버노바|ETN NYS 이튼|VRT NYS 버티브|HUBB NYS 허벨|PWR NYS 콴타서비스|NVT NYS 엔벤트|BE NYS 블룸에너지",
    "원전·발전": "CEG NAS 컨스텔레이션|VST NYS 비스트라|TLN NAS 탈렌에너지|OKLO NYS 오클로|SMR NYS 뉴스케일|CCJ NYS 카메코",
    "전기차·배터리": "TSLA NAS 테슬라|RIVN NAS 리비안|GM NYS GM|F NYS 포드|ALB NYS 앨버말",
    "우주": "SPCX NAS 스페이스X|RKLB NAS 로켓랩|ASTS NAS AST스페이스모바일|LUNR NAS 인튜이티브머신스",
    "방산·항공": "LMT NYS 록히드마틴|RTX NYS RTX|NOC NYS 노스롭그루먼|GD NYS 제너럴다이내믹스|BA NYS 보잉|GE NYS GE에어로스페이스",
    "희토류": "MP NYS MP머티리얼즈|USAR NAS USA레어어스|CRML NAS 크리티컬메탈스",
    "제약·바이오": "LLY NYS 일라이릴리|NVO NYS 노보노디스크|JNJ NYS 존슨앤드존슨|MRK NYS 머크|ABBV NYS 애브비|AMGN NAS 암젠|VRTX NAS 버텍스",
    "핀테크·가상자산": "COIN NAS 코인베이스|MSTR NAS 스트래티지|HOOD NAS 로빈후드|PYPL NAS 페이팔",
    "은행·카드": "JPM NYS JP모건|BAC NYS 뱅크오브아메리카|GS NYS 골드만삭스|V NYS 비자|MA NYS 마스터카드",
    "에너지": "XOM NYS 엑손모빌|CVX NYS 셰브론|COP NYS 코노코필립스|SLB NYS SLB",
    "소비·유통": "COST NAS 코스트코|WMT NAS 월마트|HD NYS 홈디포|MCD NYS 맥도날드|NKE NYS 나이키|KO NYS 코카콜라|CPNG NYS 쿠팡",
}
# 이름: (지수 코드 후보, 견줄 ETF, ETF 거래소)
INDEX = {"S&P 500": (("SPX",), "SPY", "AMS"), "나스닥 종합": (("COMP",), "ONEQ", "NAS"),
         "나스닥 100": (("NDX",), "QQQ", "NAS"), "다우": ((".DJI",), "DIA", "AMS"),
         "필라델피아 반도체": (("SOX", ".SOX"), "SOXX", "NAS")}


def firms():
    return {t: (ex, n) for v in GROUPS.values() for t, ex, n in (x.split(" ", 2) for x in v.split("|"))}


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


def same(a, b, days):
    """지수 a 와 ETF b 의 하루 등락률이 맞는지. 배당락 하루쯤은 어긋나므로 중앙값과 마지막 날을 본다."""
    if any(d not in a or d not in b for d in days[-2:]):
        return False
    q = [abs(a[y] / a[x] - b[y] / b[x]) for x, y in zip(days, days[1:]) if all(d in s for d in (x, y) for s in (a, b))]
    return len(q) >= 10 and statistics.median(q) < 0.0015 and q[-1] < 0.004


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
        if idx.get(n) and same(idx[n], e, days):
            I.append([n, at(idx[n])])
        elif len(days) > 1 and all(e.get(d) for d in days[-2:]):
            I.append([f"{n} ETF({t})", at(e)])
    return {"days": days, "i": I, "want": len(firms()),
            "g": [[g, [[n, t, ok[t]] for t, _, n in (x.split(" ", 2) for x in v.split("|")) if t in ok]] for g, v in GROUPS.items()]}


def fetch_us(kis, now):
    from tools import bull_flow, bull_price
    last = bull_price.closed("US", now)
    try:
        kept = json.loads(bull_flow.PRICE_ARCHIVE.read_text(encoding="utf-8"))["p"]
    except (OSError, ValueError, KeyError):
        kept = {}
    have = {sym: kept[n] for n, (ex, sym) in bull_price.OVERSEAS.items() if ex in bull_price.US and kept.get(n)}
    want = {t: ex for t, (ex, _) in firms().items()}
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


def run(arc, idx, kis, now):
    from tools import bull_all, bull_flow
    data = bull_all.ROOT / "docs" / "data"
    k = kr(arc, idx, json.loads(bull_flow.CODES.read_text(encoding="utf-8")))
    bull_all.put(k, data / "bull_board_kr.enc", "bull_board_kr_out.json")
    print(f"[ok]   bull_board: 국내 {len(k['c'])}개 기업 ({k['days'][-1]}), 상승·하락·보합 {k['br']}")
    if not kis:
        return
    u = fetch_us(kis, now)
    if not u:
        print("  [warn] bull_board: 미국 시세를 거의 받지 못해 지난 자료를 그대로 둡니다")
        return
    bull_all.put(u, data / "bull_board_us.enc", "bull_board_us_out.json")
    n = len({f[1] for _, v in u["g"] for f in v})
    print(f"[ok]   bull_board: 미국 {n}/{u['want']}개 종목 ({u['days'][-1]}), 지수 "
          + ", ".join(f"{a} {(v[-1] / v[-2] - 1) * 100:+.2f}%" for a, v in u["i"] if v[-1] and v[-2]))

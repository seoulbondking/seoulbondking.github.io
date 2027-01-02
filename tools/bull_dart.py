"""Bull Box 'DART 실적' 수집 (전자공시 Open API + 네이버 증권 주가).

bull_flow.py 가 맨 끝에 부른다. 따로 돌릴 때:
    python tools/bull_dart.py            # 새 보고서가 있으면 받고, 화면 자료를 만든다
    python tools/bull_dart.py --table    # 위와 같고, 분기별 숫자를 표로 보여 준다
    python tools/bull_dart.py --full     # 보관분을 버리고 보고서를 모두 다시 받는다
    python tools/bull_dart.py --nobrief  # 브리핑(claude)은 건너뛴다

.env 에 DART_API_KEY 가 필요하다. 없으면 조용히 건너뛴다. 키를 채팅이나 저장소에 적지 말 것.

기업: tools/bull_codes.json    Bull Box 의 국내 상장사 전부. 처음 한 번은 10분쯤, 다음부터는 2~3분
      tools/bull_dart.json     {종목코드: 이름} 관심 기업. 목록 맨 위에 나오고 브리핑을 자동으로 쓴다
결과: docs/data/bull_dart.enc  Bull Box 비밀번호로만 열린다
보관: data/bull_dart.csv       분기별 숫자(원). data/bull_* 는 커밋하지 않는다
      data/bull_dart_raw.json  보고서별 손익계산서 원자료, data/bull_dart_brief.json 브리핑

숫자 규칙
- 연결 재무제표. 자회사가 없어 연결을 내지 않는 회사만 별도 재무제표를 쓰고 화면에 '별도 기준'이라고 적는다. 모든 값은 그 분기 석 달치다.
- 1~3분기는 보고서의 석 달 값. 이듬해 같은 분기 보고서에 실린 지난해 값이 있으면 그것을 쓴다(고친 숫자).
- 4분기 = 1년 전체 - 9월까지 누적. 둘 다 가장 나중 보고서에 적힌 값.
  한쪽만 나중에 고쳤으면(사업 분할·중단사업 등) 섞이지 않게 고른다. 섞으면 삼성바이오로직스 2024Q4 매출이
  1.26조 대신 2,063억이 되는 식으로 크게 틀린다. 고르는 법은 fourth() (2027-01-02, 51개 분기에서 확인).
- 영업이익 위의 비용 줄이 여럿이면(연구개발비·대손상각비 등) 판관비에 더하고, 더한 줄을 화면에 적는다.
- 매출 - 비용 = 영업이익이 안 맞으면 비용 칸을 비우고 이유를 적는다.
"""
import csv
import hashlib
import io
import json
import os
import re
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path
from statistics import median
from xml.etree import ElementTree

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
KST = timezone(timedelta(hours=9))
DATA = ROOT / "data"
FIRMS = ROOT / "tools" / "bull_dart.json"
RAW = DATA / "bull_dart_raw.json"
CODES = ROOT / "tools" / "bull_codes.json"
CSV = DATA / "bull_dart.csv"
MARK = DATA / "bull_dart_out.json"
OUT = ROOT / "docs" / "data" / "bull_dart.enc"
NQ = 12
LISTING = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/HEAD/data/listing/krx/{}.csv"   # bull_all.py 와 같은 자료
API = "https://opendart.fss.or.kr/api/"
REPRT = {1: "11013", 2: "11012", 3: "11014", 4: "11011"}
ITEMS = ("rev", "cogs", "sga", "opex", "op", "pre", "net")
NAMES = {"rev": "매출", "cogs": "매출원가", "sga": "판관비", "opex": "영업비용", "op": "영업이익", "pre": "세전이익", "net": "순이익"}


class DartError(RuntimeError):
    pass


class DartStop(DartError):
    """키나 하루 한도 문제라 더 불러도 소용없는 오류."""


def qstr(y, q):
    return f"{y}Q{q}"


def qadd(p, n):
    k = int(p[:4]) * 4 + int(p[5]) - 1 + n
    return qstr(k // 4, k % 4 + 1)


def won(x):
    s = str(x or "").replace(",", "").strip()
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    return int(s) if re.fullmatch(r"-?\d+", s) else None


# ---------- 받기 ----------
class Dart:
    def __init__(self):
        self.key = os.environ["DART_API_KEY"].strip()
        self.local = threading.local()
        self.lock = threading.Lock()
        self.next = 0.0

    def get(self, path, **p):
        """오류 문구에 주소를 넣지 않는다. 주소에 인증키가 들어 있다."""
        if not hasattr(self.local, "s"):
            self.local.s = requests.Session()
        for n in range(4):
            with self.lock:                              # 1분에 1,000번을 넘기면 차단될 수 있어 600번쯤으로 맞춘다
                t = max(time.time(), self.next)
                self.next = t + 0.1
            time.sleep(max(0, t - time.time()))
            try:
                r = self.local.s.get(API + path, params={"crtfc_key": self.key, **p}, timeout=60)
                r.raise_for_status()
                return r
            except requests.RequestException as e:
                err = type(e).__name__
            time.sleep(1 + n * 2)
        raise DartError(f"DART 서버에서 {path} 를 받지 못했습니다 ({err})")

    def json(self, path, **p):
        j = self.get(path, **p).json()
        if j.get("status") == "013":                     # 조회된 자료 없음
            return None
        if j.get("status") in ("010", "011", "012", "020", "800", "901"):
            raise DartStop(f"DART {j.get('status')} {j.get('message')}")
        if j.get("status") != "000":
            raise DartError(f"DART {path}: {j.get('status')} {j.get('message')}")
        return j

    def corps(self, codes):
        b = self.get("corpCode.xml").content
        if b[:2] != b"PK":
            m = re.search(r"<message>(.*?)</message>", b.decode("utf-8", "replace"))
            raise DartError("DART 회사 목록: " + (m.group(1) if m else "알 수 없는 응답") + " (.env 의 DART_API_KEY 확인)")
        x = ElementTree.fromstring(zipfile.ZipFile(io.BytesIO(b)).read("CORPCODE.xml"))
        out = {}
        for e in x.iter("list"):
            c = (e.findtext("stock_code") or "").strip()
            if c in codes:
                out[c] = e.findtext("corp_code").strip()
        return out

    def filings(self, corp, kind, since):
        out, page = [], 1
        while True:
            j = self.json("list.json", corp_code=corp, bgn_de=since, pblntf_ty=kind, last_reprt_at="N",
                          page_no=page, page_count=100)
            if not j:
                return out
            out += j["list"]
            if page >= int(j.get("total_page", 1)):
                return out
            page += 1


def reports(filed):
    """{분기: 가장 나중에 낸 접수번호}. 정정 보고서도 포함한다."""
    out = {}
    if any("사업보고서" in f["report_nm"] and re.search(r"\(\d{4}\.(?!12)\d{2}\)", f["report_nm"]) for f in filed):
        raise DartError("12월 결산이 아니어서 분기를 맞출 수 없습니다")
    for f in filed:
        m = re.search(r"(분기|반기|사업)보고서\s*\((\d{4})\.(\d{2})\)", f["report_nm"])
        if m and m[3] in ("03", "06", "09", "12"):
            k = qstr(int(m[2]), int(m[3]) // 3)
            out[k] = max(out.get(k, ""), f["rcept_no"])
    return out


def announced(filed):
    """{분기: [발표일, 접수번호]}. 연결 잠정실적 공시 중 가장 이른 것.

    정정 공시는 뺀다: 다음 분기가 끝난 뒤에 나온 정정이 엉뚱한 분기의 발표일이 될 수 있다."""
    out = {}
    for f in sorted(filed, key=lambda f: f["rcept_no"]):
        n = f["report_nm"].replace(" ", "")
        if "연결재무제표기준" not in n or "잠정" not in n or "정정" in n or "자회사" in n:
            continue
        d = datetime.strptime(f["rcept_dt"], "%Y%m%d")
        p = qadd(qstr(d.year, (d.month - 1) // 3 + 1), -1)
        out.setdefault(p, [f"{d:%Y-%m-%d}", f["rcept_no"]])
    return out


FIELDS = ("sj_div", "account_id", "account_nm", "ord", "thstrm_amount", "thstrm_add_amount",
          "frmtrm_amount", "frmtrm_q_amount", "frmtrm_add_amount")


def statement(api, corp, p, fs):
    j = api.json("fnlttSinglAcntAll.json", corp_code=corp, bsns_year=p[:4], reprt_code=REPRT[int(p[5])], fs_div=fs)
    if not j:
        return None
    cur = {r.get("currency") for r in j["list"]} - {None, "", "KRW"}
    if cur:
        raise DartError(f"{p}: 원화가 아닌 재무제표 {cur}")
    rows = [r for r in j["list"] if r["sj_div"] == "IS"] or [r for r in j["list"] if r["sj_div"] == "CIS"]
    rows.sort(key=lambda r: int(r.get("ord") or 0))
    # 접수번호가 목록보다 늦게 따라올 수 있어, 실제로 받은 자료의 번호를 함께 둔다
    bs = [{k: r.get(k) for k in FIELDS[1:3] + ("thstrm_amount",)} for r in j["list"]
          if r["sj_div"] == "BS" and re.search("Equity|controllingInterest|자본총계|지배", (r.get("account_id") or "") + clean(r.get("account_nm")))]
    return {"no": j["list"][0].get("rcept_no", ""), "rows": [{k: r.get(k) for k in FIELDS} for r in rows], "bs": bs}


def listing(day):
    """{종목코드: (종가, 상장주식 수, 시가총액)}. 그날 파일이 없거나 휴장일이라 값이 비었으면 None."""
    r = requests.get(LISTING.format(day), timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    out = {}
    for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))):
        v = [re.sub(r"[^\d.]", "", x[k] or "") for k in ("Close", "Stocks", "Marcap")]
        if all(v) and x["Market"].startswith("KOS"):
            out[x["Code"]] = tuple(float(i) for i in v)
    return out if len(out) > 2000 else None


class Caps:
    """시가총액과, 분기 말 뒤에 주식 수가 어떻게 바뀌었는지. 수정주가는 bull_all.py 보관분에서 읽는다."""
    def __init__(self, now):
        try:
            try:
                from tools import bull_all
            except ImportError:
                import bull_all
            arc = bull_all.load(bull_all.ARCHIVE)
            self.days, self.adj = arc["days"], {c: [b[3] for b in e["p"]] for c, e in arc["s"].items()}
        except (OSError, ValueError, EOFError, KeyError):
            self.days, self.adj = [], {}                 # 보관분이 없으면 주식 수 확인만 건너뛴다
        last = datetime.strptime(self.days[-1], "%Y-%m-%d") if self.days else now
        for k in range(12):
            self.day = f"{last - timedelta(days=k):%Y-%m-%d}"
            self.now = listing(self.day)
            if self.now:
                break
        else:
            raise ValueError("시가총액 파일을 찾지 못함")
        self.old = {}

    def at(self, c, p):
        """(시가총액, 이유, 알림). 우선주까지 더한다. 우선주는 보통주와 앞 다섯 자리가 같다."""
        cap = int(sum(v[2] for k, v in self.now.items() if k[:5] == c[:5]))
        end = f"{p[:4]}-{('03-31', '06-30', '09-30', '12-31')[int(p[5]) - 1]}"
        i = sum(d <= end for d in self.days) - 1
        if i < 0 or c not in self.adj or c not in self.now:
            return cap, "", ""
        if end not in self.old:
            # 목록 파일의 종가가 날에 따라 몇 % 어긋나는 일이 있어 분기 말 앞뒤 사흘의 가운데 값을 쓴다
            self.old[end] = {k: listing(self.days[k]) or {} for k in range(max(0, i - 3), min(len(self.days), i + 4))}
        f = [self.adj[c][k - len(self.days)] / v[c][0] for k, v in self.old[end].items()
             if c in v and len(self.adj[c]) >= len(self.days) - k]
        if not f or c not in self.old[end][i]:           # 분기 말 뒤에 상장한 회사
            return cap, "", ""
        was, f = self.old[end][i][c][1], median(f)       # f: 권리락·액면분할 등으로 조정된 주가 비율
        grow = self.now[c][1] / was                      # 주식 수가 몇 배가 됐나
        if f < 0.97 and grow * f < 0.97:
            return None, "무상증자 등으로 주가는 조정됐지만 새 주식이 아직 상장되지 않아 시가총액을 구할 수 없습니다", ""
        if grow > 1.03 and grow * f > 1.03:
            return cap, "", (f"{p[:4]}년 {p[5]}분기 말 뒤에 상장주식 수가 {was / 1e4:,.0f}만 주에서 {self.now[c][1] / 1e4:,.0f}만 주로 늘었습니다. "
                             "유상증자 등으로 새 돈이 들어왔다면 PBR이 실제보다 높게 보일 수 있습니다")
        return cap, "", ""


def prices(code, today):
    u = "https://api.finance.naver.com/siseJson.naver"
    r = requests.get(u, timeout=30, headers={"User-Agent": "Mozilla/5.0"}, params={
        "symbol": code, "requestType": 1, "startTime": f"{today - timedelta(days=1100):%Y%m%d}",
        "endTime": f"{today:%Y%m%d}", "timeframe": "week"})
    r.raise_for_status()
    # [["날짜","시가","고가","저가","종가",...],["20240105", 1, 2, 3, 4, ...]]
    got = re.findall(r'\[\s*["\'](\d{8})["\']\s*,\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*,\s*([\d.]+)', r.text)
    return [[f"{d[:4]}-{d[4:6]}-{d[6:]}", float(c)] for d, c in got if float(c) > 0]


# ---------- 계산 ----------
def clean(n):
    return re.sub(r"\(.*?\)|^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩIVX]+\.|[\s.·]", "", n or "")


WANT = {   # 표준 계정 이름이 먼저, 없으면 한글 이름
    "rev": ({"Revenue"}, r"매출액|매출|영업수익|수익"),
    "cogs": ({"CostOfSales"}, r"매출원가"),
    "gp": ({"GrossProfit"}, r"매출총이익|매출총손익|매출총손실"),
    "sga": ({"TotalSellingGeneralAdministrativeExpenses", "SellingGeneralAndAdministrativeExpense"}, r"판매비와관리비|판매비와일반관리비|판매비및관리비"),
    "opex": ({"OperatingExpense"}, r"영업비용"),
    "op": ({"OperatingIncomeLoss", "ProfitLossFromOperatingActivities"}, r"영업이익|영업손익|영업손실"),
    "pre": ({"ProfitLossBeforeTax"}, r"(법인세비용?차감전)(계속영업)?(순이익|순손익|순손실|이익|손익|손실)|세전이익"),
    "net": ({"ProfitLoss"}, r"(당기|분기|반기)?(연결)?(순이익|순손익|순손실)|(당기|분기|반기)연결순이익"),
}


def pick(rows, k, field):
    """값이 적힌 줄만 본다. 제목만 있고 금액이 빈 줄을 먼저 두는 회사가 있다."""
    ids, name = WANT[k]
    rows = [r for r in rows if won(r[field]) is not None]
    for r in rows:
        if re.split(r"[_:]", r["account_id"] or "")[-1] in ids:
            return r
    for r in rows:
        if re.fullmatch(name, clean(r["account_nm"])):
            return r
    return None


SIDE = re.compile(r"연구|개발비|대손|손상|판매비|관리비|물류|운반|서비스비|광고|기타영업|기타수익|기타비용|기타이익|기타손실|지분법|관계기업|보증|로열티|수출|매출원가를제외한")
NOSIDE = re.compile(r"자본변동|영업외")


def side(rows, field, used, gap, tol, sign):
    """차이(gap)를 메우는 비용 줄들 [이름...]. 줄 순서는 손익계산서 순서가 아닐 수 있어 쓰지 않는다.
    줄 수가 가장 적은 것, 그중 차이가 가장 작은 것을 고른다. sign 은 금액의 부호를 읽는 법."""
    c = []
    for r in rows:
        n, v = clean(r["account_nm"]), won(r[field])
        if v and SIDE.search(n) and not NOSIDE.search(n) and not any(r is u for u in used):
            # 수익·이익·환입 줄은 비용을 줄인다. '손익' 줄은 부호가 이미 이익 기준이다
            c.append((n, -v if re.search(r"수익|이익|손익", n) or ("환입" in n and v > 0) else sign(v)))
    for k in range(1, 5):
        g = min(combinations(c[:14], k), key=lambda g: abs(sum(v for _, v in g) - gap), default=None)
        if g and abs(sum(v for _, v in g) - gap) <= tol:
            return [n for n, _ in g]
    return None


def split(rows, field, at, v, left, tol, sign):
    """영업비용 전체(left)를 매출원가와 판관비로 나눈다. 안 맞으면 None."""
    cogs, sga, opex = (None if v[k] is None else sign(v[k]) for k in ("cogs", "sga", "opex"))
    used = [r for r in at.values() if r]
    if opex is not None and cogs is None and abs(left - opex) <= tol:
        return {"opex": opex}
    if cogs is not None and abs(left - cogs) <= tol:
        return {"opex": cogs}                            # '매출원가' 줄이 사실은 영업비용 전체
    base, add = left - (cogs or 0), None                 # 판관비가 되어야 할 금액
    if sga is not None:
        if abs(base - sga) <= tol:
            add = []
        else:
            add = side(rows, field, used, base - sga, tol, sign)
            add = add and [clean(at["sga"]["account_nm"])] + add
    if add is None:
        add = side(rows, field, used, base, tol, sign)
    if add is None:
        return None
    return {"opex": base} if cogs is None else {"cogs": cogs, "sga": base, "add": add if len(add) > 1 else []}


def col(rows, field):
    """한 보고서의 한 칸(field)에서 항목별 금액과, 비용을 나눌 수 없을 때의 이유를 뽑는다."""
    at = {k: pick(rows, k, field) for k in WANT}
    v = {k: won(r[field]) if r else None for k, r in at.items()}
    if v["net"] is None:
        # 순이익 합계 줄이 없는 회사: 계속영업 + 중단영업, 또는 지배 + 비지배
        part = {re.split(r"[_:]", r["account_id"] or "")[-1]: won(r[field]) for r in rows}
        for x, y in (("ProfitLossFromContinuingOperations", "ProfitLossFromDiscontinuedOperations"),
                     ("ProfitLossAttributableToOwnersOfParent", "ProfitLossAttributableToNoncontrollingInterests")):
            if part.get(x) is not None and part.get(y) is not None:
                v["net"] = part[x] + part[y]
                break
    o = {k: v[k] for k in ("rev", "op", "pre", "net")}
    o.update(cogs=None, sga=None, opex=None, why="", add=[])
    rev, op = v["rev"], v["op"]
    if rev is None or op is None:
        return o
    tol = max(2_000_000, abs(rev) // 1_000_000)          # 반올림 차이만 허용
    # 환입으로 비용이 음수인 회사가 있어 공시 부호 그대로 먼저 맞춰 보고, 안 맞으면 크기만 쓴다(비용을 음수로 적는 회사)
    for sign in (int, abs):
        got = split(rows, field, at, v, rev - op, tol, sign)
        if got:
            o.update(got)
            return o
    o["why"] = ("매출에서 매출원가와 판관비를 빼도 영업이익과 맞지 않아 두 칸을 비웠습니다" if v["cogs"] is not None
                else "매출에서 영업비용을 빼도 영업이익과 맞지 않아 비웠습니다")
    return o


def moved(a, b):
    """두 보고서의 같은 기간 값이 달라졌는지. 반올림·사소한 정정은 무시한다."""
    return any(a[k] is not None and b[k] is not None and abs(a[k] - b[k]) > max(1e8, abs(a[k]) * 0.001)
               for k in ("rev", "op", "pre", "net"))


def less(fy, nine):
    """4분기 = 1년 전체 - 9월 누적. 비용 구분이 서로 다르면 비용 칸을 비우고 why 에 이유를 적는다."""
    o = {k: fy[k] - nine[k] if None not in (fy[k], nine[k]) else None for k in ITEMS}
    o.update(why=fy["why"] or nine["why"], add=fy["add"] or nine["add"])
    if o["why"] or (o["opex"] is None and None in (o["cogs"], o["sga"])):
        o.update(cogs=None, sga=None, opex=None, why=o["why"] or "1년 전체와 9월 누적의 비용 구분이 달라 비웠습니다")
    return o


def sane(o):
    """기준이 섞인 뺄셈에서 나오는, 있을 수 없는 숫자가 없는지."""
    return not (any(o[k] is not None and o[k] < 0 for k in ("rev", "cogs", "sga", "opex"))
                or (None not in (o["rev"], o["op"]) and o["op"] > o["rev"]))


def fourth(fy, first, nine, nine0, final):
    """4분기 숫자와 이유. first·nine0 은 그해 보고서의 처음 값, final 은 이듬해 사업보고서가 나왔는지.

    두 값이 같은 기준일 때만 뺄 수 있다. 고쳐지는 순서는 9월 누적(처음) → 1년 전체(처음) → 9월 누적(고침) → 1년 전체(고침).
    - 1년 전체만 고쳐짐: 처음 값끼리.
    - 9월 누적만 고쳐짐: 이듬해 사업보고서에서도 1년 전체가 그대로면 처음부터 새 기준이었으므로 최신 값끼리.
      이듬해 사업보고서가 아직 없으면 알 수 없다. 한쪽만 말이 되면 그것을 쓰고, 아니면 차이 나는 칸을 비운다.
    - 둘 다 고쳐졌는데 4분기 매출만 크게 달라짐: 고친 기준이 서로 다르다. 처음 값끼리.
    """
    new = less(fy, nine)
    if not first or not nine0:
        return new, ["처음 보고서가 하나 없어 고친 값과 섞였을 수 있습니다"] if final and bool(first) != bool(nine0) else []
    old, a, b = less(first, nine0), moved(fy, first), moved(nine, nine0)
    if not a and not b:
        return new, []
    OLD, NEW = (old, ["1년 전체와 9월 누적의 고친 기준이 달라, 둘 다 처음 공시한 값으로 구했습니다"]), (new, ["회사가 나중에 고친 숫자로 구했습니다"])
    if b and not a and not final:
        if sane(old) != sane(new):
            return OLD if sane(old) else NEW
        out = dict(new)
        off = [k for k in ("rev", "op", "pre", "net") if None not in (old[k], new[k])
               and abs(old[k] - new[k]) > max(1e8, abs(new[k]) * 0.01)]
        if not off:
            return NEW
        for k in off:
            out[k] = None
        if "rev" in off or "op" in off:
            out.update(cogs=None, sga=None, opex=None, why="", add=[])
        return out, ["회사가 9월 누적을 나중에 고쳐 4분기를 확정할 수 없어 비웠습니다(" + ", ".join(
            f"{NAMES[k]} {old[k] / 1e8:,.0f}억원 또는 {new[k] / 1e8:,.0f}억원" for k in off) + "). 다음 사업보고서가 나오면 채워집니다"]
    pick_old = a and not b
    if a and b and all(x["rev"] and x["rev"] > 0 for x in (old, new, nine, nine0)):
        pick_old = abs(new["rev"] / old["rev"] - nine["rev"] / nine0["rev"]) > 0.1
    one, two = (OLD, NEW) if pick_old else (NEW, OLD)
    return two if sane(two[0]) and not sane(one[0]) else one


def rep(raw, p):
    return (raw.get(p) or {}).get("rows") or []


def quarter(raw, p):
    """한 분기의 숫자와 화면에 적을 이유 목록. 못 구한 칸은 None."""
    y, q = int(p[:4]), int(p[5])
    own, nxt, note = rep(raw, p), rep(raw, qadd(p, 4)), []
    blank = {k: None for k in ITEMS}

    def latest(now, later, fields, lfields):
        """{항목: 값}. 이듬해 보고서의 지난해 칸이 있으면 그것을 쓴다.
        비용 나누기는 한 보고서 안에서만 맞으므로 통째로 고른다."""
        a = next((c for f in fields for c in [col(now, f)] if c["op"] is not None), None) if now else None
        b = next((c for f in lfields for c in [col(later, f)] if c["op"] is not None), None) if later else None
        if b and a:
            for k in ("rev", "pre", "net"):
                b[k] = a[k] if b[k] is None else b[k]
            if b["cogs"] is None and b["opex"] is None and all(a[k] == b[k] for k in ("rev", "op")):
                b.update({k: a[k] for k in ("cogs", "sga", "opex", "why", "add")})
        return b or a, a

    if q < 4:
        # 반기·3분기 보고서의 석 달 칸에 누적을 적은 회사가 있으면 앞 분기까지의 누적을 뺀다
        v, first = latest(own, nxt, ("thstrm_amount",), ("frmtrm_q_amount",) if q > 1 else ("frmtrm_q_amount", "frmtrm_add_amount", "frmtrm_amount"))
        if not v:
            return blank, ["DART에 손익계산서 자료가 없습니다"] if p in raw else ["이 분기 보고서가 없습니다"]
        if q > 1 and own:
            same = lambda x, y: x["op"] is not None and x["op"] == y["op"] and x["rev"] == y["rev"]
            a, c = col(own, "thstrm_amount"), col(own, "thstrm_add_amount")
            if same(a, c):
                # 석 달 칸에 누적을 적은 보고서: 앞 분기까지의 누적을 뺀다
                before = col(rep(raw, qstr(y, q - 1)), "thstrm_add_amount" if q > 2 else "thstrm_amount")
                if before["op"] is None:
                    return blank, ["보고서에 석 달 값이 없고 누적만 있어 비웠습니다"]
                v = {**c, **{k: c[k] - before[k] if None not in (c[k], before[k]) else None for k in ITEMS}}
                if v["opex"] is None and None in (v["cogs"], v["sga"]):
                    v.update(cogs=None, sga=None)
                first = v
                note.append("보고서에 누적만 있어 앞 분기까지의 누적을 빼서 구했습니다")
            elif same(v, c):
                v = a                                    # 이듬해 보고서가 지난해 칸에 누적을 적었다
            elif c["rev"] is not None:
                parts = [col(rep(raw, qstr(y, i)), "thstrm_amount")["rev"] for i in range(1, q + 1)]
                if None not in parts and abs(sum(parts) - c["rev"]) > abs(c["rev"]) * 0.001:
                    note.append(f"분기 매출을 더한 값이 보고서의 누적과 {abs(sum(parts) - c['rev']) / 1e8:,.0f}억원 다릅니다(앞 분기를 나중에 고친 경우)")
        out, why = {k: v[k] for k in ITEMS}, v["why"]
        add = v["add"]
    else:
        # 누적 칸이 빈 보고서가 있으면 석 달 값을 누적으로 잘못 쓰지 않도록 비운다
        fy, first = latest(own, nxt, ("thstrm_amount",), ("frmtrm_amount",))
        nine, nine0 = latest(rep(raw, qstr(y, 3)), rep(raw, qstr(y + 1, 3)), ("thstrm_add_amount",), ("frmtrm_add_amount",))
        if not fy or not nine:
            return blank, ["이 해 사업보고서가 없습니다" if not own else "1년 전체나 9월까지 누적이 없어 4분기를 구하지 못했습니다"]
        out, more = fourth(fy, first, nine, nine0, bool(nxt))
        note += more
        why, add = out.pop("why"), out.pop("add")
        if any(out[k] is not None and out[k] < 0 for k in ("cogs", "sga", "opex")):
            # 회사가 연말에 매출원가와 판관비 사이에서 금액을 옮긴 경우
            out.update(cogs=None, sga=None, opex=None)
            why = "1년 전체의 비용이 9월 누적보다 작아(연말에 분류를 바꾼 경우) 매출원가와 판관비를 비웠습니다"
    if first and q < 4 and first["op"] is not None and out["op"] is not None and abs(first["op"] - out["op"]) > abs(out["op"]) * 0.001:
        note.append(f"회사가 이듬해에 고친 숫자입니다(처음 영업이익 {first['op'] / 1e8:,.0f}억원)")
    if why:
        note.append(why)
    elif add and out["sga"] is not None:
        note.append("판관비는 " + ", ".join(add) + " 줄을 더한 값입니다")
    gone = [NAMES[k] for k in ("rev", "op", "pre", "net") if out[k] is None]
    if gone and not any("확정할 수 없어" in x for x in note):
        note.append("공시에서 찾지 못한 칸: " + ", ".join(gone))
    return out, note


# ---------- PER·PBR ----------
def tail(r):
    return re.split(r"[_:]", r["account_id"] or "")[-1]


def part(rows, field, mine, other):
    """(지배주주 몫, 비지배 몫). 표준 계정 이름이 먼저, 없으면 한글 이름. 포괄손익 줄은 이름이 같아도 쓰지 않는다."""
    def find(key, ok):
        L = [r for r in rows if won(r[field]) is not None and "Comprehensive" not in tail(r) and "포괄" not in clean(r["account_nm"])]
        return next((won(r[field]) for r in L if tail(r) == key), None) if any(tail(r) == key for r in L) else \
            next((won(r[field]) for r in L if ok(clean(r["account_nm"]))), None)
    return find(mine, lambda n: "지배" in n and "비지배" not in n), find(other, lambda n: "비지배" in n)


def owned(rows, field):
    """지배주주 몫을 계속영업과 중단영업 두 줄로 나눠 적은 보고서면 둘을 더한다. 아니면 None."""
    v = {}
    for r in rows:
        n, t, x = clean(r["account_nm"]), tail(r), won(r[field])
        if x is None or "비지배" in n or "Noncontrolling" in t or "포괄" in n or "Comprehensive" in t:
            continue
        if "지배" in n or "OwnersOfParent" in t:
            k = "c" if "계속" in n or "Continuing" in t else "d" if "중단" in n or "Discontinued" in t else ""
            if k:
                v.setdefault(k, x)
    return v["c"] + v["d"] if len(v) == 2 else None


def owner(rows, field, solo):
    """지배주주 순이익. solo 는 비지배 지분이 없는 회사라 순이익 전체가 곧 지배주주 몫인지."""
    if not rows:
        return None
    net = col(rows, field)["net"]
    if solo:
        return net
    a, b = part(rows, field, "ProfitLossAttributableToOwnersOfParent", "ProfitLossAttributableToNoncontrollingInterests")
    if not any(tail(r) == "ProfitLossAttributableToOwnersOfParent" and won(r[field]) is not None for r in rows):
        two = owned(rows, field)
        if two is not None:
            return two
    if None not in (net, b):
        return net - b if a is None or abs(a + b - net) <= max(2_000_000, abs(net) // 1000) else None
    return a


def equity(bs):
    """(지배주주 자본, 비지배 지분이 없는지)"""
    total = next((won(r["thstrm_amount"]) for r in bs if tail(r) == "Equity"), None)
    if total is None:
        total = next((won(r["thstrm_amount"]) for r in bs if clean(r["account_nm"]) == "자본총계"), None)
    a, b = part(bs, "thstrm_amount", "EquityAttributableToOwnersOfParent", "NoncontrollingInterests")
    if total is not None and abs(b or 0) <= abs(total) / 10000:       # 비지배 지분이 없거나 사실상 0
        return total, True
    if total is not None and (a is None or abs(a + b - total) <= max(2_000_000, abs(total) // 1000)):
        return total - b, False
    return None, False


def worth(a, cap, day, gone="", tell=""):
    """PER·PBR 재료. 시가총액은 우선주까지, 이익은 최근 네 분기 지배주주 순이익, 자본은 가장 최근 보고서의 지배주주 몫."""
    raw, p = a["raw"], a["last"]
    eq, solo = equity((raw.get(p) or {}).get("bs") or [])
    solo = solo or a.get("fs") == "OFS"
    y, q, ni, why = int(p[:4]), int(p[5]), None, ""
    if q == 4:
        ni = owner(rep(raw, p), "thstrm_amount", solo)
    else:
        # 최근 네 분기 = 지난해 전체 + 올해 누적 - 지난해 같은 기간 누적
        full, now = owner(rep(raw, qstr(y - 1, 4)), "thstrm_amount", solo), rep(raw, p)
        first = lambda rows, *fs: next((v for f in fs for v in [owner(rows, f, solo)] if v is not None), None)
        cum = first(now, "thstrm_add_amount", *(["thstrm_amount"] if q == 1 else []))
        old = [v for v in (first(rep(raw, qstr(y - 1, q)), "thstrm_add_amount", *(["thstrm_amount"] if q == 1 else [])),
                           first(now, "frmtrm_add_amount", *(["frmtrm_q_amount", "frmtrm_amount"] if q == 1 else []))) if v is not None]
        if None not in (full, cum) and old:
            c = [full + cum - v for v in old]
            if max(c) - min(c) > max(1e8, abs(c[0]) * 0.03):
                why = f"회사가 지난해 누적 순이익을 고쳐 최근 네 분기 합을 확정할 수 없습니다({c[0] / 1e8:,.0f}억원 또는 {c[-1] / 1e8:,.0f}억원)"
            else:
                ni = c[0]
    if ni is None and not why:
        why = "최근 네 분기의 지배주주 순이익을 모두 찾지 못했습니다"
    return {"d": day, "cap": cap, "q": p, "ni": ni, "eq": eq,
            **{k: v for k, v in (("why", why), ("gone", gone), ("tell", tell)) if v}}


# ---------- 실행 ----------
def load(f, d):
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return d


def save(f, obj):
    f.parent.mkdir(exist_ok=True)
    t = f.with_suffix(".tmp")
    t.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    t.replace(f)


def update(api, code, arc, now):
    """한 기업의 보고서 목록을 보고 새로 나온 것만 받는다."""
    a = arc[code]
    since = f"{now.year - 4}0101"
    have = reports(api.filings(a["corp"], "A", since))
    if not have:
        raise DartError("정기보고서 목록이 비어 있습니다")
    last = max(have)
    a["last"] = last
    if not a.get("fs") or a["fs"] == "OFS" and (a["raw"].get(last) or {}).get("seen") != have[last]:
        # 연결을 내는 회사인지는 가장 최근 보고서로 정한다. 한 회사 안에서 연결과 별도를 섞지 않는다
        fs = next((x for x in ("CFS", "OFS") if statement(api, a["corp"], last, x)), None)
        if not fs:
            raise DartError("DART에 재무제표 자료가 없습니다")
        if a.get("fs") not in (None, fs):
            a["raw"] = {}
        a["fs"] = fs
    for p in [p for p in sorted(have) if p >= qadd(last, -NQ - 3)]:
        got = a["raw"].get(p) or {}
        if got.get("seen") == have[p] and (p != last or "bs" in got or not got.get("rows")):
            continue
        s = statement(api, a["corp"], p, a["fs"])
        # 공시 직후에는 숫자 자료가 아직 없거나 옛 접수번호일 수 있다 → seen 을 적지 않아 다음에 다시 받는다
        # 1년 넘은 보고서는 더 바뀌지 않으므로 없으면 없는 것으로 둔다
        old = p < qadd(last, -4)
        if s:
            a["raw"][p] = {**s, "seen": have[p] if old or s["no"] >= have[p] else ""}
        elif p not in a["raw"]:
            a["raw"][p] = {"no": "", "rows": [], "seen": have[p] if old else ""}
    a["ann"] = announced(api.filings(a["corp"], "I", since))


def table(name, qs, rows):
    print(f"\n{name} (억원, 석 달치)")
    print("분기      " + "".join(f"{NAMES[k]:>10}" for k in ITEMS))
    for p in qs:
        v, note = rows[p]
        print(p + "  " + "".join(f"{'-' if v[k] is None else f'{v[k] / 1e8:,.0f}':>13}" for k in ITEMS) + ("  * " + "; ".join(note) if note else ""))


def run(args=()):
    if not os.environ.get("DART_API_KEY", "").strip():
        print("[skip] bull_dart: .env 에 DART_API_KEY 가 없습니다")
        return False
    try:
        from tools.bull_flow import seal
        from tools import bull_dart_brief as brief
    except ImportError:
        from bull_flow import seal
        import bull_dart_brief as brief
    pin = json.loads(FIRMS.read_text(encoding="utf-8"))
    box = json.loads(CODES.read_text(encoding="utf-8"))
    firms = {**pin, **{c: n for c, n in box.items() if c not in pin}}
    now = datetime.now(KST)
    arc = {} if "--full" in args else load(RAW, {})
    api, bad = Dart(), []
    new = [c for c in firms if c not in arc]
    if new:
        for c, corp in api.corps(set(new)).items():
            arc[c] = {"corp": corp, "raw": {}, "ann": {}, "px": []}
    lock, stop, done = threading.Lock(), [], [0]

    def one(c):
        n = firms[c]
        if c not in arc:
            return bad.append(f"{n}: DART 회사 목록에 없는 종목코드")
        if not stop:
            try:
                update(api, c, arc, now)
            except DartStop as e:
                stop.append(str(e))
            except DartError as e:
                bad.append(f"{n}: {e}")
            except Exception as e:                       # 한 회사의 이상한 자료가 나머지를 막지 않게
                bad.append(f"{n}: {type(e).__name__}")
        try:
            px = prices(c, now)
            if len(px) < 4:
                raise ValueError
            arc[c]["px"] = px
        except (requests.RequestException, ValueError) as e:
            bad.append(f"{n} 주가: {type(e).__name__}")
        with lock:
            done[0] += 1
            if done[0] % 40 == 0:
                print(f"  bull_dart {done[0]}/{len(firms)}")

    with ThreadPoolExecutor(4) as ex:
        for i in range(0, len(firms), 40):               # 처음 받을 때 끊겨도 40개 단위로 남는다
            list(ex.map(one, list(firms)[i:i + 40]))
            save(RAW, arc)
    if stop:
        bad.append("중단: " + stop[0])
    try:
        cap = Caps(now)
    except (requests.RequestException, ValueError, KeyError) as e:
        cap = None
        bad.insert(0, f"시가총액: {type(e).__name__} (PER·PBR 을 비움)")
    out, book = [], []
    for c, n in firms.items():
        a = arc.get(c, {})
        if not a.get("last") or not a["raw"]:
            continue
        qs = [qadd(a["last"], i - NQ + 1) for i in range(NQ)]
        rows = {p: quarter(a["raw"], p) for p in qs}
        if not any(rows[p][0]["op"] is not None for p in qs):
            bad.append(f"{n}: 영업이익 줄을 찾지 못해 뺐습니다")
            continue
        if "--table" in args:
            table(n, qs, rows)
        book += [[c, n, p, *("" if rows[p][0][k] is None else rows[p][0][k] for k in ITEMS), a["ann"].get(p, [""])[0], "; ".join(rows[p][1])] for p in qs]
        out.append({"c": c, "n": n, **({"pin": 1} if c in pin else {}), **({"ofs": 1} if a.get("fs") == "OFS" else {}),
                    "q": qs, "v": {k: [rows[p][0][k] for p in qs] for k in ITEMS},
                    "note": {p: rows[p][1] for p in qs if rows[p][1]}, "ann": {p: a["ann"][p] for p in qs if p in a["ann"]},
                    "no": {p: a["raw"][p]["no"] for p in qs if a["raw"].get(p, {}).get("no")}, "px": a["px"],
                    **({"val": worth(a, *(lambda m: (m[0], cap.day, *m[1:]))(cap.at(c, a["last"])))} if cap and c in cap.now else {})})
    with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["종목코드", "기업", "분기", *(NAMES[k] + "(원)" for k in ITEMS), "잠정실적 발표일", "비고"])
        w.writerows(book)
    for b in bad[:25] if "--table" not in args else bad:
        print("  [warn] bull_dart " + b)
    if len(bad) > 25 and "--table" not in args:
        print(f"  [warn] bull_dart 그 밖에 {len(bad) - 25}건")
    if not out:
        raise DartError("받은 기업이 없습니다")

    def put():
        """내용이 같으면 다시 잠그지 않는다 (잠글 때마다 다른 파일이 되어 커밋이 생긴다)."""
        # 주가 날짜는 회사마다 거의 같아 한 줄로 모은다
        days = sorted({d for f in out for d, _ in f["px"]})
        at = {d: i for i, d in enumerate(days)}

        def line(px):
            v = [None] * len(days)
            for d, x in px:
                v[at[d]] = int(x) if x == int(x) else x
            return v
        o = {"days": days, "firms": [{**f, "px": line(f["px"])} for f in out], "brief": brief.published(out)}
        h = hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if OUT.exists() and load(MARK, "") == h:
            return False
        OUT.write_text(seal({**o, "made": f"{now:%Y-%m-%d %H:%M}"}), encoding="utf-8")
        save(MARK, h)
        return True

    wrote = put()                                        # 숫자를 먼저 저장하고 브리핑은 그다음
    if "--nobrief" not in args:
        try:
            if brief.fill(out, log=print):
                wrote = put() or wrote
        except Exception as e:
            print(f"  [warn] bull_dart 브리핑: {type(e).__name__} {e}")
    hole = [f["n"] for f in out if None in [f["v"][k][-1] for k in ("rev", "op", "pre", "net")]]
    V = [(f["n"], f.get("val") or {}) for f in out]
    no = [n for n, v in V if None in (v.get("ni"), v.get("eq"), v.get("cap"))]
    if "--table" in args:
        for n, v in V:
            x = lambda k: f"{v['cap'] / v[k]:.2f}" if v.get(k) and v["cap"] else "-"
            print(f"{n}: PER {x('ni')} PBR {x('eq')}", {k: round(z / 1e8) if k in ("cap", "ni", "eq") and z else z for k, z in v.items()})
    split = sum(f["v"]["cogs"][-1] is None and f["v"]["opex"][-1] is None for f in out)
    print(f"[ok]   bull_dart: {len(out)}/{len(firms)}개 기업, {min(f['q'][0] for f in out)}~{max(f['q'][-1] for f in out)}"
          + f", 별도 기준 {sum('ofs' in f for f in out)}개, 비용을 못 나눈 곳 {split}개, PER·PBR 을 못 구한 곳 {len(no)}개 {no[:8]}"
          + (f", 최근 분기에 빈칸 있는 곳 {len(hole)}개 {hole[:8]}" if hole else "") + ("" if wrote else ", 새 값 없음"))
    return True


if __name__ == "__main__":
    from fetch import load_dotenv
    load_dotenv()
    try:
        if not run(sys.argv[1:]):
            sys.exit(1)
    except DartError as e:
        sys.exit(f"[fail] bull_dart: {e}")

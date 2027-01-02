"""Bull Box 'DART 실적' 수집 (전자공시 Open API + 네이버 증권 주가).

bull_flow.py 가 맨 끝에 부른다. 따로 돌릴 때:
    python tools/bull_dart.py            # 새 보고서가 있으면 받고, 화면 자료를 만든다
    python tools/bull_dart.py --table    # 위와 같고, 분기별 숫자를 표로 보여 준다
    python tools/bull_dart.py --full     # 보관분을 버리고 보고서를 모두 다시 받는다
    python tools/bull_dart.py --nobrief  # 브리핑(claude)은 건너뛴다

.env 에 DART_API_KEY 가 필요하다. 없으면 조용히 건너뛴다. 키를 채팅이나 저장소에 적지 말 것.

기업: tools/bull_dart.json     {종목코드: 이름}. 한 줄 추가하면 다음 수집 때 받는다
결과: docs/data/bull_dart.enc  Bull Box 비밀번호로만 열린다
보관: data/bull_dart.csv       분기별 숫자(원). data/bull_* 는 커밋하지 않는다
      data/bull_dart_raw.json  보고서별 손익계산서 원자료, data/bull_dart_brief.json 브리핑

숫자 규칙
- 연결 재무제표만. 모든 값은 그 분기 석 달치다.
- 1~3분기는 보고서의 석 달 값. 이듬해 같은 분기 보고서에 실린 지난해 값이 있으면 그것을 쓴다(고친 숫자).
- 4분기 = 1년 전체 - 9월까지 누적. 둘 다 가장 나중 보고서에 적힌 값.
- 매출 - 비용 = 영업이익이 안 맞으면 비용 칸을 비우고 이유를 적는다.
"""
import csv
import hashlib
import io
import json
import os
import re
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.etree import ElementTree

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
KST = timezone(timedelta(hours=9))
DATA = ROOT / "data"
FIRMS = ROOT / "tools" / "bull_dart.json"
RAW = DATA / "bull_dart_raw.json"
CSV = DATA / "bull_dart.csv"
MARK = DATA / "bull_dart_out.json"
OUT = ROOT / "docs" / "data" / "bull_dart.enc"
NQ = 12
API = "https://opendart.fss.or.kr/api/"
REPRT = {1: "11013", 2: "11012", 3: "11014", 4: "11011"}
ITEMS = ("rev", "cogs", "sga", "opex", "op", "pre", "net")
NAMES = {"rev": "매출", "cogs": "매출원가", "sga": "판관비", "opex": "영업비용", "op": "영업이익", "pre": "세전이익", "net": "순이익"}


class DartError(RuntimeError):
    pass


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
        self.s = requests.Session()

    def get(self, path, **p):
        """오류 문구에 주소를 넣지 않는다. 주소에 인증키가 들어 있다."""
        for n in range(4):
            try:
                r = self.s.get(API + path, params={"crtfc_key": self.key, **p}, timeout=60)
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


def statement(api, corp, p):
    j = api.json("fnlttSinglAcntAll.json", corp_code=corp, bsns_year=p[:4], reprt_code=REPRT[int(p[5])], fs_div="CFS")
    if not j:
        return None
    cur = {r.get("currency") for r in j["list"]} - {None, "", "KRW"}
    if cur:
        raise DartError(f"{p}: 원화가 아닌 재무제표 {cur}")
    rows = [r for r in j["list"] if r["sj_div"] == "IS"] or [r for r in j["list"] if r["sj_div"] == "CIS"]
    rows.sort(key=lambda r: int(r.get("ord") or 0))
    # 접수번호가 목록보다 늦게 따라올 수 있어, 실제로 받은 자료의 번호를 함께 둔다
    return {"no": j["list"][0].get("rcept_no", ""), "rows": [{k: r.get(k) for k in FIELDS} for r in rows]}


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


def pick(rows, k):
    ids, name = WANT[k]
    for r in rows:
        if re.split(r"[_:]", r["account_id"] or "")[-1] in ids:
            return r
    for r in rows:
        if re.fullmatch(name, clean(r["account_nm"])):
            return r
    return None


def col(rows, field):
    """한 보고서의 한 칸(field)에서 항목별 금액과, 비용을 나눌 수 없을 때의 이유를 뽑는다."""
    at = {k: pick(rows, k) for k in WANT}
    v = {k: won(r[field]) if r else None for k, r in at.items()}
    o = {k: v[k] for k in ("rev", "op", "pre", "net")}
    o.update(cogs=None, sga=None, opex=None, why="")
    rev, op, cogs = v["rev"], v["op"], v["cogs"]
    if rev is None or op is None:
        return o
    tol = max(2_000_000, abs(rev) // 1_000_000)          # 반올림 차이만 허용
    if cogs is not None:
        cogs = abs(cogs)
        sga = None if v["sga"] is None else abs(v["sga"])
        if sga is None or abs(rev - cogs - sga - op) > tol:
            # 판매비·관리비·연구개발비처럼 나눠 적는 회사: 매출총이익과 영업이익 사이의 줄을 더한다
            a, b = at["gp"] or at["cogs"], at["op"]
            mid = rows[rows.index(a) + 1:rows.index(b)] if rows.index(a) < rows.index(b) else []
            parts = [won(r[field]) for r in mid]
            s = sum(x for x in parts if x is not None)
            if parts and abs(rev - cogs - s - op) <= tol:
                sga = s
        if sga is not None and abs(rev - cogs - sga - op) <= tol:
            o.update(cogs=cogs, sga=sga)
        else:
            o["why"] = "매출에서 매출원가와 판관비를 빼도 영업이익과 맞지 않아 두 칸을 비웠습니다"
    elif v["opex"] is not None and abs(rev - abs(v["opex"]) - op) <= tol:
        o["opex"] = abs(v["opex"])
    elif v["opex"] is not None:
        o["why"] = "매출에서 영업비용을 빼도 영업이익과 맞지 않아 비웠습니다"
    else:
        o["why"] = "공시에 매출원가와 영업비용 합계 줄이 없어 비웠습니다"
    return o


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
                b.update({k: a[k] for k in ("cogs", "sga", "opex", "why")})
        return b or a, a

    if q < 4:
        # 반기·3분기 보고서의 석 달 칸에 누적을 적은 회사가 있으면 앞 분기까지의 누적을 뺀다
        v, first = latest(own, nxt, ("thstrm_amount",), ("frmtrm_q_amount",) if q > 1 else ("frmtrm_q_amount", "frmtrm_add_amount", "frmtrm_amount"))
        if not v:
            return blank, ["DART에서 연결 손익계산서를 받지 못했습니다"] if p in raw else ["보고서가 아직 없습니다"]
        if q > 1 and own:
            a, c = col(own, "thstrm_amount"), col(own, "thstrm_add_amount")
            if c["rev"] is not None and a["rev"] == c["rev"]:
                return blank, ["보고서에 석 달 값이 없고 누적만 있어 비웠습니다"]
            if c["rev"] is not None:
                parts = [col(rep(raw, qstr(y, i)), "thstrm_amount")["rev"] for i in range(1, q + 1)]
                if None not in parts and abs(sum(parts) - c["rev"]) > abs(c["rev"]) * 0.001:
                    note.append(f"분기 매출을 더한 값이 보고서의 누적과 {abs(sum(parts) - c['rev']) / 1e8:,.0f}억원 다릅니다(앞 분기를 나중에 고친 경우)")
        out, why = {k: v[k] for k in ITEMS}, v["why"]
    else:
        # 누적 칸이 빈 보고서가 있으면 석 달 값을 누적으로 잘못 쓰지 않도록 비운다
        fy, first = latest(own, nxt, ("thstrm_amount",), ("frmtrm_amount",))
        nine, nine0 = latest(rep(raw, qstr(y, 3)), rep(raw, qstr(y + 1, 3)), ("thstrm_add_amount",), ("frmtrm_add_amount",))
        if not fy or not nine:
            return blank, ["사업보고서가 아직 없습니다" if not own else "1년 전체나 9월까지 누적이 없어 4분기를 구하지 못했습니다"]
        out = {k: fy[k] - nine[k] if fy[k] is not None and nine[k] is not None else None for k in ITEMS}
        why = fy["why"] or nine["why"]
        if why or (out["opex"] is None and (out["cogs"] is None or out["sga"] is None)):
            out.update(cogs=None, sga=None, opex=None)
            why = why or "1년 전체와 9월 누적의 비용 구분이 달라 비웠습니다"
        if not nxt and nine0 and None not in (nine["op"], nine0["op"]) and abs(nine["op"] - nine0["op"]) > abs(nine["op"]) * 0.001:
            note.append("9월까지 누적은 이듬해에 고친 값이고 1년 전체는 고치기 전 값이라, 4분기가 실제와 다를 수 있습니다")
    if first and q < 4 and first["op"] is not None and out["op"] is not None and abs(first["op"] - out["op"]) > abs(out["op"]) * 0.001:
        note.append(f"회사가 이듬해에 고친 숫자입니다(처음 영업이익 {first['op'] / 1e8:,.0f}억원)")
    if why:
        note.append(why)
    gone = [NAMES[k] for k in ("rev", "op", "pre", "net") if out[k] is None]
    if gone:
        note.append("공시에서 찾지 못한 칸: " + ", ".join(gone))
    return out, note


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
    need = [p for p in sorted(have) if p >= qadd(last, -NQ - 3)]
    for p in need:
        if (a["raw"].get(p) or {}).get("seen") == have[p]:
            continue
        s = statement(api, a["corp"], p)
        # 공시 직후에는 숫자 자료가 아직 없거나 옛 접수번호일 수 있다 → seen 을 적지 않아 다음에 다시 받는다
        if s:
            a["raw"][p] = {**s, "seen": have[p] if s["no"] >= have[p] else ""}
        elif p not in a["raw"]:
            a["raw"][p] = {"no": "", "rows": [], "seen": ""}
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
    firms = json.loads(FIRMS.read_text(encoding="utf-8"))
    now = datetime.now(KST)
    arc = {} if "--full" in args else load(RAW, {})
    api, bad = Dart(), []
    new = [c for c in firms if c not in arc]
    if new:
        for c, corp in api.corps(set(new)).items():
            arc[c] = {"corp": corp, "raw": {}, "ann": {}, "px": []}
    out, book = [], []
    for c, n in firms.items():
        if c not in arc:
            bad.append(f"{n}: DART 회사 목록에 없는 종목코드")
            continue
        try:
            update(api, c, arc, now)
        except DartError as e:
            bad.append(f"{n}: {e}")
        try:
            px = prices(c, now)
            if len(px) < 50:
                raise ValueError(f"{len(px)}주뿐")
            arc[c]["px"] = px
        except (requests.RequestException, ValueError) as e:
            bad.append(f"{n} 주가: {type(e).__name__}")
        a = arc[c]
        if not a.get("last"):
            continue
        qs = [qadd(a["last"], i - NQ + 1) for i in range(NQ)]
        rows = {p: quarter(a["raw"], p) for p in qs}
        if "--table" in args:
            table(n, qs, rows)
        book += [[c, n, p, *("" if rows[p][0][k] is None else rows[p][0][k] for k in ITEMS), a["ann"].get(p, [""])[0], "; ".join(rows[p][1])] for p in qs]
        out.append({"c": c, "n": n, "q": qs, "v": {k: [rows[p][0][k] for p in qs] for k in ITEMS},
                    "note": {p: rows[p][1] for p in qs if rows[p][1]}, "ann": {p: a["ann"][p] for p in qs if p in a["ann"]},
                    "no": {p: a["raw"][p]["no"] for p in qs if a["raw"].get(p, {}).get("no")}, "px": a["px"]})
    save(RAW, arc)
    with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["종목코드", "기업", "분기", *(NAMES[k] + "(원)" for k in ITEMS), "잠정실적 발표일", "비고"])
        w.writerows(book)
    for b in bad:
        print("  [warn] bull_dart " + b)
    if not out:
        raise DartError("받은 기업이 없습니다")

    def put():
        """내용이 같으면 다시 잠그지 않는다 (잠글 때마다 다른 파일이 되어 커밋이 생긴다)."""
        o = {"firms": out, "brief": brief.published(out)}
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
    hole = sum(x is None for f in out for k in ("rev", "op", "pre", "net") for x in f["v"][k])
    print(f"[ok]   bull_dart: {len(out)}/{len(firms)}개 기업, {min(f['q'][0] for f in out)}~{max(f['q'][-1] for f in out)}"
          + (f", 빈칸 {hole}개" if hole else "") + ("" if wrote else ", 새 값 없음"))
    return True


if __name__ == "__main__":
    from fetch import load_dotenv
    load_dotenv()
    try:
        if not run(sys.argv[1:]):
            sys.exit(1)
    except DartError as e:
        sys.exit(f"[fail] bull_dart: {e}")

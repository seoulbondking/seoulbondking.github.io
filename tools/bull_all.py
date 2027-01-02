"""Bull Box 컵앤핸들용 국내 전 종목 일봉. bull_flow.py 가 끝에 불러 쓴다. 따로도 실행된다: python tools/bull_all.py

한국투자증권 API 는 종목마다 한 번씩 물어야 해서 2,600개면 너무 오래 걸린다. 대신 GitHub 에 공개된
거래소 전 종목 시세(하루에 파일 하나, 약 0.4MB)를 받는다. 그래서 하루치가 몇 초면 끝난다.
    매일   github.com/FinanceData/fdr_krx_data_cache   data/listing/krx/날짜.csv
    처음   tools/bull_seed.json.xz  2025-01 부터 2026-12-30 까지. 같은 곳의 marcap 저장소로 한 번 만들어 둔 것
대상: 코스피·코스닥 보통주. 우선주(코드 끝이 0 이 아님)·스팩·코넥스는 뺀다. ETF 는 이 목록에 원래 없다.
수정주가: 거래소의 '대비'로 기준가(종가-대비)를 구해 전날 종가와 다르면 그 비율로 과거를 고친다.
      2026-12-31 한국투자증권 수정주가 280곳과 대조: 1년치 종가·고가가 모두 맞았다.
판정은 화면 코드(docs/bullbox/index.html 의 cupFind)를 node 로 그대로 돌린다. 여기에 따로 두지 않는다.
수급: 찾은 종목만(보통 20~40개) 컵 왼쪽 고점부터의 외국인·기관 순매수를 한국투자증권 API 로 받는다. bull_flow.py 가
      부를 때만 받고, 따로 실행하면 지난번에 받아 둔 것을 쓴다.
RS: 전 종목의 3·6·9·12개월 수익률로 상대강도 백분위를 매겨 docs/data/bull_rs.enc 로 따로 올린다(rs 참고).
주도주 단계: tools/bull_lead.py 가 docs/data/bull_lead.enc 로 만든다.
시가총액: 상장주식 수가 바뀐 날만 s[코드]["sh"] 에 모은다. 화면용 파일은 tools/bull_cap.py 가 만든다.
보관: data/bull_all.json.gz, data/bull_cup_net.json (커밋 금지) → docs/data/bull_cup.enc (찾은 종목만)
"""
import bisect
import csv
import gzip
import io
import json
import lzma
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

try:
    from tools.bull_sector import EXTRA, sector
except ImportError:
    from bull_sector import EXTRA, sector

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "tools" / "bull_seed.json.xz"
SHARES = ROOT / "tools" / "bull_shares.json.xz"         # SEED 와 같은 기간의 "sh"
ARCHIVE = ROOT / "data" / "bull_all.json.gz"
OUT = ROOT / "docs" / "data" / "bull_cup.enc"
RS_OUT = ROOT / "docs" / "data" / "bull_rs.enc"
URL = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/HEAD/data/listing/krx/{}.csv"
DESC = URL.replace("/krx/", "/desc/")
KEEP = 500                               # 컵 65주(325일) + 앞선 상승 120일 + 핸들 30일
INDEX = URL.split("listing/")[0] + "index/{}.csv"
RS_W = ((63, .4), (126, .2), (189, .2), (252, .2))    # (거래일, 가중치). 널리 쓰이는 근사식이고 오닐의 공식 산식은 아니다
MARKETS = {"KOSPI": "코스피", "KOSDAQ": "코스닥", "KOSDAQ GLOBAL": "코스닥"}
KST = timezone(timedelta(hours=9))


def load(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    tmp.replace(path)


def pack(arc):
    """처음 자료를 저장소에 올릴 크기로 줄인다: 종가는 전날과의 차이(1/100원), 시·고·저는 종가와의 차이, 거래량은 앞 3자리."""
    for e in arc["s"].values():
        q = [[round(x * 100) for x in b[:4]] + [round(float(f"{b[4]:.3g}"))] for b in e["p"]]
        c = [b[3] for b in q]
        e["p"] = [[y - x for x, y in zip([0] + c, c)], *([b[i] - b[3] for b in q] for i in range(3)), [b[4] for b in q]]
    return arc


def unpack(arc):
    for e in arc["s"].values():
        c, d, out = 0, e["p"], []
        for i, x in enumerate(d[0]):
            c += x
            out.append([*((c + d[k][i]) / 100 for k in (1, 2, 3)), c / 100, d[4][i]])
        e["p"] = out
    return arc


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def parse(text):
    """{코드: 행}. 휴장일 파일은 종가가 '-' 라 빈 값이 된다. pf 는 그 회사 우선주들의 시가총액."""
    out, pref = {}, {}
    for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        c, close = r["Code"], num(r["Close"])
        if close and not c.endswith("0") and r["Market"] in MARKETS:
            pref[c[:5]] = pref.get(c[:5], 0) + (num(r["Marcap"]) or 0)     # 보통주와 앞 다섯 자리가 같다
        if not close or not c.endswith("0") or r["Market"] not in MARKETS or "스팩" in r["Name"]:
            continue
        o, h, l = (num(r[k]) or close for k in ("Open", "High", "Low"))        # 거래정지일은 0
        out[c] = {"n": r["Name"], "m": MARKETS[r["Market"]], "t": r["Dept"] or "", "cap": num(r["Marcap"]) or 0,
                  "b": [o, h, l, close, num(r["Volume"]) or 0], "ref": close - (num(r["Changes"]) or 0),
                  "sh": num(r["Stocks"]) or 0}
    for c, r in out.items():
        r["pf"] = pref.get(c[:5], 0)
    return out


def shares(ev, day, n, f):
    """주식 수 기록 [[날짜, 주식 수, (1)]] 에 하루를 더한다. 수정주가에 곱하면 그날 시가총액이 나오도록, 주가를 f 배로 고치면
    지난 주식 수는 f 로 나눈다. 주가만 내려 고치고 주식 수는 그대로인 날(무상증자·유상증자의 권리락)은 끝에 1 을 단다."""
    if f != 1:
        ev = [[e[0], e[1] / f, *e[2:]] for e in ev]
    if n and (not ev or abs(ev[-1][1] / n - 1) > 1e-7):
        ev = ev + [[day, n, *([1] if ev and f < 1 and n < ev[-1][1] * 0.9999 and abs(ev[-1][1] * f / n - 1) < 1e-4 else [])]]
    return ev


def fetch(day):
    r = requests.get(URL.format(day), timeout=30)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return parse(r.content.decode("utf-8"))


def add(arc, day, rows):
    """하루치를 이어 붙인다. s[코드] = 최근 날짜에 맞춘 [시,고,저,종,거래량] 목록."""
    old = {c: arc["s"][c]["p"][-1][3] for c in rows if c in arc["s"]}
    moved = [c for c in old if abs(rows[c]["ref"] - old[c]) >= 0.5]
    # 중간에 하루가 빠지면 거의 모든 종목의 기준가가 어긋난다. 그날은 고치지 않는다
    skip = len(moved) > max(20, len(old) * 0.1)
    if skip:
        print(f"  [warn] {day}: 앞 거래일 자료가 빠진 것 같아 수정주가 계산을 건너뜁니다")
    for c, r in rows.items():
        e, f = arc["s"].setdefault(c, {"p": [], "sh": []}), 1
        if c in old and c in moved and not skip and r["ref"] > 0:
            f = r["ref"] / old[c]
            e["p"] = [[*(round(x * f, 2) for x in b[:4]), round(b[4] / f)] for b in e["p"]]
        e.update({k: r[k] for k in ("n", "m", "t", "cap", "pf") if k in r})
        e["sh"] = shares(e["sh"], day, r.get("sh"), f)
        e["p"] = (e["p"] + [r["b"]])[-KEEP:]
    for c in list(arc["s"]):             # 상장폐지·관리 이동
        if c not in rows:
            del arc["s"][c]
    arc["days"] = (arc["days"] + [day])[-KEEP:]


def refresh(now):
    """(오늘까지 넣은 자료, 마지막 날짜). 오늘 것은 장중 값일 수 있어 보관하지 않고 매번 다시 받는다."""
    arc = None
    if ARCHIVE.exists():
        try:
            arc = load(ARCHIVE)
        except (OSError, ValueError, EOFError):
            print("  [warn] bull_all: 보관분이 깨져 처음부터 다시 만듭니다")
    if not arc or any("sh" not in e for e in arc["s"].values()):        # 주식 수를 모으기 전의 보관분이면 처음부터
        arc, sh = unpack(json.loads(lzma.decompress(SEED.read_bytes()))), json.loads(lzma.decompress(SHARES.read_bytes()))
        for c, e in arc["s"].items():
            e["sh"] = sh.get(c, [])
    today, d, new = f"{now:%Y-%m-%d}", datetime.strptime(arc["seen"], "%Y-%m-%d"), 0
    while (d := d + timedelta(days=1)) and f"{d:%Y-%m-%d}" < today:
        day = f"{d:%Y-%m-%d}"
        if d.weekday() < 5:
            rows = fetch(day)
            if rows is None and (now.replace(tzinfo=None) - d).days <= 5:
                break                    # 아직 안 올라왔을 수 있다. 다음에 다시
            if rows:
                add(arc, day, rows)
                new += 1
        arc["seen"] = day
    ARCHIVE.parent.mkdir(exist_ok=True)
    if new or not ARCHIVE.exists():
        save(ARCHIVE, arc)
    if now.weekday() < 5 and now.hour * 100 + now.minute >= 1545 and arc["seen"] == f"{now - timedelta(days=1):%Y-%m-%d}":
        rows = fetch(today)
        if rows and final(rows, today):
            add(arc, today, rows)
    return arc


def describe(arc):
    """{코드: (업종, 주요제품)}. 상장법인 목록은 가끔만 바뀌므로 못 받으면 지난번 것을 쓴다."""
    keep = ARCHIVE.with_name("bull_desc.json")
    for day in arc["days"][:-6:-1]:
        try:
            r = requests.get(DESC.format(day), timeout=30)
            if r.status_code != 200:
                continue
            out = {x["Code"]: (x["Industry"] or "", x["Products"] or "")
                   for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig")))}
        except (requests.RequestException, ValueError, KeyError):
            break
        if len(out) > 2000:
            keep.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            return out
    try:
        return json.loads(keep.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("  [warn] bull_all: 업종 자료를 받지 못해 섹터가 '기타'로 나옵니다")
        return {}


def final(rows, today):
    """마감된 값인지: 같은 날 한국투자증권 거래량과 견준다. 견줄 것이 없으면 쓰지 않는다."""
    try:
        p = json.loads((ROOT / "data" / "bull_price.json").read_text(encoding="utf-8"))["p"]
        a, b = rows["005930"]["b"][4], p["삼성전자"][today][4]
    except (OSError, ValueError, KeyError):
        return False
    return a >= b * 0.98


def indices(days):
    """{"코스피": days 와 칸을 맞춘 지수 종가, "코스닥": ...}. 하루라도 없으면 그 지수는 뺀다."""
    out = {}
    for name, k in (("코스피", "ks11"), ("코스닥", "kq11")):
        m = {}

        def read(path):
            r = requests.get(INDEX.format(path), timeout=30)
            if r.status_code != 404:             # 새해 첫 거래일 전에는 그해 파일이 없다
                r.raise_for_status()
                # 휴장일 파일에는 앞 거래일 값이 들어 있어 파일 이름이 아니라 Date 를 쓴다
                m.update((x["Date"], num(x["Close"])) for x in csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
        try:
            for y in range(date.fromisoformat(days[0]).year, date.fromisoformat(days[-1]).year + 1):
                read(f"year_{k}/{y}")
            for d in [d for d in days if not m.get(d)][:5]:      # 연간 파일에 아직 안 들어간 날
                read(f"{k}/{d}")
        except (requests.RequestException, KeyError, ValueError) as e:
            print(f"  [warn] bull_all: {name} 지수를 받지 못했습니다 ({type(e).__name__})")
            continue
        miss = [d for d in days if not m.get(d)]
        if miss:
            print(f"  [warn] bull_all: {name} 지수에 {len(miss)}일이 없어 지수 RS 를 뺍니다 ({miss[-1]})")
            continue
        out[name] = [m[d] for d in days]
    return out


def rs(arc, idx=None):
    """상대강도(RS) 백분위. s[코드] = [지금, 20거래일 전(없으면 null), 3·6·9·12개월 수익률(%)].
    RS 는 점수가 더 낮은 종목의 비율(0~99, 내림)이라 90 이면 상위 10% 안이다.
    상장 1년이 안 됐거나 최근 5거래일 거래가 전혀 없는 종목은 줄에서 뺀다.
    i[지수] 는 같은 점수를 전 종목 사이에 끼워 넣었을 때의 위치다. 지수는 줄에 넣지 않아 종목의 RS 는 바뀌지 않는다."""
    point = lambda c: sum(w * c[-1] / c[-1 - n] for n, w in RS_W)

    def rank(back):
        score = {}
        for c, e in arc["s"].items():
            p = e["p"][:len(e["p"]) - back]
            if len(p) > RS_W[-1][0] and any(b[4] for b in p[-5:]):
                score[c] = point([b[3] for b in p])
        v = sorted(score.values())
        at = lambda x: bisect.bisect_left(v, x) * 100 // len(v)
        return {c: at(x) for c, x in score.items()}, {k: at(point(c[:len(c) - back])) for k, c in (idx or {}).items()}

    (now, inow), (old, iold) = rank(0), rank(20)
    ret = lambda c: [round((c[-1] / c[-1 - n] - 1) * 100, 1) for n, _ in RS_W]
    return {"last": arc["days"][-1], "n": len(now),
            "i": {k: [r, iold[k], *ret(idx[k])] for k, r in inow.items()},
            "s": {c: [r, old.get(c), *ret([b[3] for b in arc["s"][c]["p"]])] for c, r in now.items()}}


def put(obj, out, mark):
    """잠가서 쓴다. 내용이 같으면 그대로 둔다(잠글 때마다 다른 파일이 되어 커밋이 생긴다)."""
    from tools import bull_flow, bull_price
    mark, h = ARCHIVE.with_name(mark), bull_price.digest(obj)
    if not (out.exists() and mark.exists() and mark.read_text() == h):
        out.write_text(bull_flow.seal(obj), encoding="utf-8")
        mark.write_text(h)


def scan(arc):
    """판정을 node 로 돌려 [{code, p}] 를 받는다."""
    node = shutil.which("node")
    if not node:
        raise RuntimeError("node 를 찾지 못했습니다")
    r = subprocess.run([node, str(ROOT / "tools" / "bull_cup.js"), "--scan"], capture_output=True, timeout=300,
                       input=json.dumps({c: e["p"] for c, e in arc["s"].items()}).encode())
    if r.returncode:
        raise RuntimeError("판정 실패: " + r.stderr.decode("utf-8", "replace")[-300:])
    return json.loads(r.stdout)


def build(arc, found, names, desc=None):
    """화면용 꾸러미. 차트에 필요한 구간(왼쪽 고점 85일 전부터, 상세 화면용으로 적어도 1년)만 넣는다."""
    out, days = [], arc["days"]
    for x in found:
        e, p = arc["s"][x["code"]], x["p"]
        a = max(0, min(p["l"] - 85, len(e["p"]) - 260))
        bars, ds = e["p"][a:], days[len(days) - len(e["p"]) + a:]
        for k in ("l", "b", "r", "e", "t"):
            if k in p:
                p[k] -= a
        last = e["p"][-20:]
        out.append({"n": names.get(x["code"], e["n"]), "code": x["code"], "m": e["m"], "cap": round(e["cap"] / 1e8),
                    "amt": round(sum(b[3] * b[4] for b in last) / len(last) / 1e8, 1),
                    "flag": next((w for w in ("관리종목", "투자주의환기종목") if w in e["t"]), ""),
                    "sec": sector(*(desc or {}).get(x["code"], ("", ""))), "what": (desc or {}).get(x["code"], ("", ""))[1][:60],
                    "from": days.index(ds[0]), "p": p, "bars": bars})
    lo = min((x["from"] for x in out), default=len(days) - 1)
    for x in out:
        x["from"] -= lo
    return {"last": days[-1], "secs": EXTRA, "n": len(arc["s"]), "days": days[lo:], "rows": out}


def net(out, api):
    """찾은 종목마다 외국인·기관 하루 순매수(억원)를 x["f"] = [외국인, 기관] 으로 붙인다. bars 와 칸이 같고 없는 날은 null."""
    from tools import bull_flow
    keep, old, bad = ARCHIVE.with_name("bull_cup_net.json"), {}, []
    try:
        old = json.loads(keep.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass

    def one(x):
        c, ds = x["code"], out["days"][x["from"]:][:len(x["bars"])]
        first, have = ds[x["p"]["l"]], dict(old.get(c, {}))
        if api:
            kis, div, last = api
            day, got = last, {}
            try:
                for _ in range(16):                      # 한 번에 30일. 컵은 가장 길어야 325일이다
                    page = bull_flow.to_eok(bull_flow.parse(kis.rows(c, day), last), div)
                    if not any(d not in got for d in page):
                        break
                    got.update(page)
                    # 더 앞쪽은 보관분이 빈틈없이 덮고 있으면 그만
                    left = [d for d, b in zip(ds, x["bars"]) if first <= d < min(page) and b[4]]
                    if kis.mock or not left or all(d in have for d in left):
                        break
                    day = left[-1].replace("-", "")
            except bull_flow.KisError as e:
                bad.append(f"{x['n']}: {e}")
            have.update(got)
        have = {d: v for d, v in sorted(have.items()) if d >= first}
        if have:
            v = [have.get(d) for d in ds]
            f = {k: [q[i] if q else None for q in v] for i, k in enumerate(bull_flow.COLS)}
            bull_flow.drop_shifted({"days": ds, "firms": {x["n"]: f}}, {x["n"]: dict(zip(ds, x["bars"]))})
            if any(q is not None for q in f["frgn"]):
                x["f"] = [[None if q is None else round(q, 1) for q in f[k]] for k in ("frgn", "orgn")]
        return c, have

    with ThreadPoolExecutor(4) as ex:
        new = {c: h for c, h in ex.map(one, out["rows"]) if h}
    if api:
        keep.write_text(json.dumps(new, separators=(",", ":")), encoding="utf-8")
    if bad:
        print(f"  [warn] bull_all: 수급을 받지 못한 종목 {len(bad)}개 {bad[:3]}")


def run(*api):
    """api = (kis, 단위 나눗수, 마지막 거래일 YYYYMMDD). 없으면 수급은 보관분만 쓴다."""
    from tools import bull_flow
    now = datetime.now(KST)
    arc = refresh(now)
    idx = indices(arc["days"])
    try:                                 # 현황판이 실패해도 RS·컵앤핸들은 올라간다
        from tools import bull_board
        bull_board.run(arc, idx, api[0] if api else None, now)
    except Exception as e:
        print(f"[fail] bull_board: {type(e).__name__} {e}")
    try:
        from tools import bull_cap
        bull_cap.run(arc, api[0] if api else None, now)
    except Exception as e:
        print(f"[fail] bull_cap: {type(e).__name__} {e}")
    r = rs(arc, idx)
    put(r, RS_OUT, "bull_rs_out.json")
    print(f"[ok]   bull_all: RS {r['n']}개 종목, 지수 { {k: v[0] for k, v in r['i'].items()} } ({r['last']} 종가)")
    names = json.loads(bull_flow.CODES.read_text(encoding="utf-8"))
    desc = describe(arc)
    try:
        from tools import bull_lead
        bull_lead.run(arc, idx, desc)
    except Exception as e:
        print(f"[fail] bull_lead: {type(e).__name__} {e}")
    out = build(arc, scan(arc), names, desc)
    net(out, api)
    put(out, OUT, "bull_cup_out.json")
    print(f"[ok]   bull_all: {out['n']}개 종목 중 컵앤핸들 {len(out['rows'])}개, 수급 {sum('f' in x for x in out['rows'])}개 ({out['last']} 종가)")
    return out


def make_seed(files, until):
    """marcap 저장소의 parquet 로 처음 자료를 만든다(pandas·pyarrow 필요). python tools/bull_all.py --seed 2026-12-29 a.parquet b.parquet"""
    import pandas as pd
    a = pd.concat([pd.read_parquet(f) for f in files])
    a = a[a.Date <= until]
    arc = {"days": [], "s": {}, "seen": until}
    for d, g in a.groupby("Date"):
        rows = {}
        for r in g[["Code", "Name", "Market", "Dept", "Open", "High", "Low", "Close", "Changes", "Volume", "Marcap", "Stocks"]].fillna(0).itertuples(index=False):
            if r.Close and r.Code.endswith("0") and r.Market in MARKETS and "스팩" not in r.Name:
                b = [x or r.Close for x in (r.Open, r.High, r.Low)] + [r.Close, r.Volume]
                rows[r.Code] = {"n": r.Name, "m": MARKETS[r.Market], "t": r.Dept or "", "cap": r.Marcap, "b": b, "ref": r.Close - r.Changes, "sh": r.Stocks}
        add(arc, f"{d:%Y-%m-%d}", rows)
    sh = {c: [[d, round(n, 2), *x] for d, n, *x in e.pop("sh")] for c, e in arc["s"].items()}
    SHARES.write_bytes(lzma.compress(json.dumps(sh, separators=(",", ":")).encode(), preset=6))
    SEED.write_bytes(lzma.compress(json.dumps(pack(arc), ensure_ascii=False, separators=(",", ":")).encode(), preset=6))
    print(len(arc["s"]), arc["days"][0], arc["days"][-1], SEED.stat().st_size)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if "--seed" in sys.argv:
        i = sys.argv.index("--seed")
        make_seed(sys.argv[i + 2:], sys.argv[i + 1])
    else:
        run()

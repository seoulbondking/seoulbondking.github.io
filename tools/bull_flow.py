"""Bull Box 종목별 외국인·기관 수급 수집 (한국투자증권 Open API).

fetch.py 가 맨 끝에 부른다. 수급만 받아 올리려면 tools\\bull_update.bat. 따로 돌릴 때:
    python tools/bull_flow.py            # 증분
    python tools/bull_flow.py --full     # 보관분을 버리고 최근 KEEP 영업일을 다시 받는다
    python tools/bull_flow.py 005930     # 그 종목만 받아 화면에 표로 보여 준다 (저장 안 함, 숫자 대조용)

.env 에 두 줄이 필요하다. 없으면 조용히 건너뛴다. 키를 채팅이나 저장소에 적지 말 것.
    KIS_APP_KEY=...
    KIS_APP_SECRET=...
    KIS_ENV=mock          # 모의투자 키일 때만. 과거는 약 30영업일까지만 나온다

이 스크립트는 토큰 발급과 투자자별 시세 조회(GET)만 부른다. 주문·잔고 주소는 쓰지 않는다.

결과: docs/data/bull_flow.enc  Bull Box 비밀번호로만 열린다. 공개키로 잠그므로 비밀번호가 필요 없다.
      docs/data/bull_price.enc 주가 일봉 1년치 (bull_price.py 참고)
보관: data/bull_*.json         평문이라 커밋하지 않는다 (.gitignore). 지워지면 다시 받는다.
종목: tools/bull_codes.json    {종목코드: Bull Box 기업명}
"""
import base64
import gzip
import json
import os
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import bull_price  # noqa: E402

CODES = ROOT / "tools" / "bull_codes.json"
ARCHIVE = ROOT / "data" / "bull_flow.json"
OUT = ROOT / "docs" / "data" / "bull_flow.enc"
PRICE_ARCHIVE = ROOT / "data" / "bull_price.json"
PRICE_OUT = ROOT / "docs" / "data" / "bull_price.enc"
KST = timezone(timedelta(hours=9))
KEEP = 60           # 화면에 싣는 영업일 수
CLOSE_HM = 1540     # 이 시각 전에는 당일 값을 부르지 않는다
# Bull Box 잠금 설정의 공개키(잠그기만 되고 열 수는 없다). 비밀번호 설정을 새로 만들면 같이 바꿀 것
PUB = "BK8BMXocj1g+QHf+vyMKu8qMjByuf7oaeeDreCj0l712su5COazXuab54WmAPN2dVWdIg/HyrycT99FnB6btzEM="
COLS = ("close", "frgn", "orgn", "prsn")     # 종가(원), 순매수(억원)
# 기관 유형. 이 일곱의 합이 기관 합계다(2026-12-31 네 종목 20일 대조, 차이 2백만원 이내).
# etc 는 기타법인이라 기관에 들어가지 않는다. 화면의 KIND 와 순서가 같아야 한다
KINDS = ("scrt", "ivtr", "pe_fund", "fund", "insu", "bank", "mrbn")   # 금융투자 투신 사모 연기금 보험 은행 종금


class KisError(RuntimeError):
    pass


class Kis:
    def __init__(self):
        self.mock = os.environ.get("KIS_ENV", "").strip().lower() == "mock"
        self.base = ("https://openapivts.koreainvestment.com:29443" if self.mock
                     else "https://openapi.koreainvestment.com:9443")
        self.key = os.environ["KIS_APP_KEY"].strip()
        self.sec = os.environ["KIS_APP_SECRET"].strip()
        self.gap = 1.05 if self.mock else 0.07
        self.floor = self.gap
        self.slowed = 0.0
        self.next = 0.0
        self.lock = threading.Lock()
        self.local = threading.local()
        self.token = self._token()

    def _token(self):
        # 토큰은 하루 유효하고 발급할 때마다 알림톡이 간다 → 저장소 밖에 두고 재사용
        f = Path.home() / (".macrobox_kis_token_" + ("mock" if self.mock else "real") + ".json")
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
            if t["key"] == self.key[-4:] and t["exp"] > time.time() + 1800:
                return t["token"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            r = requests.post(self.base + "/oauth2/tokenP", timeout=20, json={
                "grant_type": "client_credentials", "appkey": self.key, "appsecret": self.sec})
        except requests.RequestException as e:
            raise KisError(f"한국투자증권 서버({self.base})에 연결하지 못했습니다: {type(e).__name__}") from None
        try:
            j = r.json()
        except ValueError:
            j = {}
        if not j.get("access_token"):
            raise KisError(f"토큰 발급 실패 (HTTP {r.status_code}, {j.get('error_code', '-')})"
                           " — .env 의 KIS_APP_KEY / KIS_APP_SECRET / KIS_ENV 를 확인하세요")
        f.write_text(json.dumps({"key": self.key[-4:], "token": j["access_token"],
                                 "exp": time.time() + int(j.get("expires_in", 86400))}), encoding="utf-8")
        try:
            f.chmod(0o600)
        except OSError:
            pass
        return j["access_token"]

    def get(self, path, tr, params):
        """여러 스레드가 함께 쓴다. 호출 간격은 하나로 맞추고, 초과 오류가 나면 간격을 늘린다."""
        if not hasattr(self.local, "s"):
            self.local.s = requests.Session()
        for n in range(7):
            with self.lock:
                t = max(time.time(), self.next)
                self.next = t + self.gap
            time.sleep(max(0, t - time.time()))
            try:
                r = self.local.s.get(self.base + "/uapi/" + path, params=params, timeout=20, headers={
                    "authorization": "Bearer " + self.token, "appkey": self.key,
                    "appsecret": self.sec, "tr_id": tr, "custtype": "P"})
                j = r.json()
            except (requests.RequestException, ValueError) as e:
                err = type(e).__name__
            else:
                if j.get("rt_cd") == "0":
                    with self.lock:                      # 잘 되면 조금씩 다시 빠르게
                        self.gap = max(self.floor, self.gap * 0.995)
                    return j
                err = f"{j.get('msg_cd')} {str(j.get('msg1', '')).strip()}"
                if j.get("msg_cd") == "EGW00201":        # 초당 건수 초과 (신규 키는 한도가 더 낮을 수 있다)
                    # 여러 스레드가 한꺼번에 걸려도 1초에 한 번만 늦춘다. 매번 곱했더니 간격이 1.1초로
                    # 굳어 첫 수집에 25분이 걸렸다 (2026-12-31)
                    with self.lock:
                        if time.time() - self.slowed > 1:
                            self.slowed = time.time()
                            self.gap = min(self.gap * 1.3, 1.1 if self.mock else 0.4)
                elif r.status_code < 500:
                    break
            time.sleep(0.4 * (n + 1))
        raise KisError(err)

    def rows(self, code, day):
        """day(YYYYMMDD) 이하 최근 영업일들의 원자료. 모의투자는 날짜를 지정할 수 없다."""
        if self.mock:
            return self.get("domestic-stock/v1/quotations/inquire-investor", "FHKST01010900",
                            {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}).get("output") or []
        return self.get("domestic-stock/v1/quotations/investor-trade-by-stock-daily", "FHPTJ04160001", {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": day,
            "FID_ORG_ADJ_PRC": "", "FID_ETC_CLS_CODE": ""}).get("output2") or []


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def parse(raw, last):
    """{날짜: [종가, 주체별 (수량, 금액) 6개, 기관 유형별 금액 목록]}, 금액은 원자료 단위.

    아직 집계 전이라 모두 0 인 날은 뺀다. 유형이 없는 응답(모의투자)이면 목록이 비어 있다."""
    out = {}
    for r in raw:
        d = str(r.get("stck_bsop_date", ""))
        v = [num(r.get(k)) for p in ("frgn", "orgn", "prsn") for k in (p + "_ntby_qty", p + "_ntby_tr_pbmn")]
        c = num(r.get("stck_clpr"))
        if len(d) != 8 or d > last or not c or None in v or not any(v):
            continue
        t = [num(r.get(k + "_ntby_tr_pbmn")) for k in KINDS]
        out[f"{d[:4]}-{d[4:6]}-{d[6:]}"] = [c] + v + [[] if None in t else t]
    return out


def unit(samples):
    """순매수 대금의 단위를 금액 ÷ (수량×종가) 로 직접 확인한다 → 억원으로 바꾸는 나눗수.

    문서에 단위가 적혀 있지 않고, 이 프로젝트는 단위로 세 번 틀렸다. 맞는 단위가 없으면 멈춘다."""
    q = [abs(a) / (abs(n) * c) for c, *v, _ in samples for n, a in zip(v[::2], v[1::2]) if abs(n) * c > 1e9 and a]
    if len(q) < 5:
        raise KisError("단위를 확인할 표본이 부족합니다")
    m = statistics.median(q)
    for won, name in ((1, "원"), (1e3, "천원"), (1e6, "백만원"), (1e8, "억원")):
        if 0.7 < m * won < 1.4:
            return 1e8 / won, name
    raise KisError(f"순매수 대금 단위를 알 수 없습니다 (금액÷수량×종가 중앙값 {m:.3g})")


def to_eok(p, div):
    return {d: [int(c), *(round(a / div, 2) for a in v[1::2] + t)] for d, (c, *v, t) in p.items()}


def seal(obj):
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), base64.b64decode(PUB))
    e = ec.generate_private_key(ec.SECP256R1())
    eph = e.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    key = HKDF(SHA256(), 32, eph, b"bullflow").derive(e.exchange(ec.ECDH(), pub))
    iv = os.urandom(12)
    raw = gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())
    b = lambda x: base64.b64encode(x).decode()
    return json.dumps({"v": 1, "eph": b(eph), "div": b(iv), "ct": b(AESGCM(key).encrypt(iv, raw, None))})


def build(arc, names):
    """보관분 → 화면용. 날짜 축을 하나로 맞추고 없는 날은 null."""
    days = sorted({d for c in names for d in arc.get(c, {})})[-KEEP:]
    firms = {}
    for c, n in names.items():
        a = arc.get(c, {})
        if any(d in a for d in days):
            firms[n] = {"code": c, **{k: [a[d][i] if d in a else None for d in days] for i, k in enumerate(COLS)}}
            if any(len(a[d]) > 4 for d in days if d in a):
                firms[n]["t"] = [[round(a[d][i], 1) if d in a and len(a[d]) > 4 else None for d in days]
                                 for i in range(4, 4 + len(KINDS))]
    return {"days": days, "firms": firms}


def drop_shifted(out, prices):
    """날짜가 하루 밀려 온 수급을 화면에서 비운다: 종가가 그날 주가와 다르고 바로 옆 거래일 종가와 같은 날.

    2026-12-31 엔켐 11/17~12/8 이 그랬다. 거래소 자료와 대조하니 주가 쪽 날짜가 맞았다."""
    for n, f in out["firms"].items():
        px = prices.get(n, {})
        ds = sorted(px)
        at = {d: i for i, d in enumerate(ds)}
        hit = []
        for i, d in enumerate(out["days"]):
            c, k = f["close"][i], at.get(d)
            if c is None or k is None or k == len(ds) - 1 or c == px[d][3]:
                continue
            if c in [px[ds[j]][3] for j in (k - 1, k + 1) if j >= 0]:
                hit.append(d)
                for q in [f[k] for k in COLS] + f.get("t", []):
                    q[i] = None
        if hit:
            print(f"  [warn] 수급 {n}: 날짜가 어긋난 {len(hit)}일을 뺐습니다 ({hit[0]}~{hit[-1]})")


def run(args=()):
    """수급·주가·컵앤핸들, 그다음 DART 실적. 앞이 실패해도 DART 실적은 돈다."""
    err = ok = None
    try:
        ok = flow(args)
    except Exception as e:
        err = e
    if all(a.startswith("--") for a in args):
        dart()
    if err:
        raise err
    return ok


def dart():
    try:
        try:
            from tools import bull_dart
        except ImportError:
            import bull_dart
        bull_dart.run()
    except Exception as e:
        print(f"[fail] bull_dart: {type(e).__name__} {e}")


def flow(args=()):
    if not (os.environ.get("KIS_APP_KEY", "").strip() and os.environ.get("KIS_APP_SECRET", "").strip()):
        print("[skip] bull_flow: .env 에 KIS_APP_KEY / KIS_APP_SECRET 이 없습니다")
        return False
    names = json.loads(CODES.read_text(encoding="utf-8"))
    kis = Kis()
    now = datetime.now(KST)
    last = now if now.hour * 100 + now.minute >= CLOSE_HM else now - timedelta(days=1)
    # 휴장일을 넣으면 빈 응답이 올 수 있어 삼성전자로 최근 거래일을 먼저 찾는다
    for _ in range(12):
        probe = parse(kis.rows("005930", f"{last:%Y%m%d}"), f"{last:%Y%m%d}")
        if probe:
            break
        last -= timedelta(days=1)
    else:
        raise KisError("최근 거래일을 찾지 못했습니다")
    lastday = max(probe).replace("-", "")
    div, uname = unit(probe.values())
    only = [a for a in args if not a.startswith("--")]
    if only:
        for c in only:
            print(f"{c} {names.get(c, '')} (원자료 단위 {uname}, 표는 억원)\n날짜          종가    외국인      기관      개인")
            for d, v in sorted(to_eok(parse(kis.rows(c, lastday), lastday), div).items(), reverse=True)[:10]:
                print(f"{d} {v[0]:>10,} {v[1]:>9,.1f} {v[2]:>9,.1f} {v[3]:>9,.1f}")
        return True
    full = "--full" in args
    try:
        arc = {} if full else json.loads(ARCHIVE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        arc = {}
    bad, raws, done, lock = [], {}, [0], threading.Lock()

    def one(c):
        if len(bad) >= 5 and len(bad) == done[0]:
            return                                       # 처음부터 모두 실패하면 나머지는 부르지 않는다
        kept = arc.get(c, {})
        # 유형별 값이 생기기 전 보관분이면 최근 KEEP 일을 한 번 다시 받는다
        stale = not kis.mock and any(len(v) < 5 for v in list(kept.values())[-KEEP:])
        old, day, first = {} if stale else dict(kept), lastday, stale or c not in arc
        try:
            for _ in range(8):
                raw = kis.rows(c, day)
                raws.setdefault(c, raw)
                got = to_eok(parse(raw, lastday), div)
                fresh = [d for d in got if d not in old]
                old.update(got)
                # 보관분과 이어졌거나, 더 오래된 자료가 없으면 그만
                if kis.mock or not fresh or len(old) >= KEEP and (first or len(fresh) < len(got)):
                    break
                day = f"{datetime.strptime(min(got), '%Y-%m-%d') - timedelta(days=1):%Y%m%d}"
        except KisError as e:
            with lock:
                bad.append(names[c])
                if len(bad) <= 3:
                    print(f"  [warn] {names[c]}: {e}")
        old = {**kept, **old}
        with lock:
            if old:
                arc[c] = dict(sorted(old.items())[-KEEP * 4:])
            done[0] += 1
            if done[0] % 50 == 0:
                print(f"  bull_flow {done[0]}/{len(names)}")

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, names))
    if len(bad) >= 5 and len(bad) == done[0]:
        raise KisError("처음부터 연달아 실패해 멈춥니다")
    ARCHIVE.parent.mkdir(exist_ok=True)
    tmp = ARCHIVE.with_suffix(".tmp")
    tmp.write_text(json.dumps(arc, separators=(",", ":")), encoding="utf-8")
    tmp.replace(ARCHIVE)
    out = build(arc, names)
    out["price"], nop, prices = bull_price.update(kis, names, raws, lastday, PRICE_ARCHIVE, PRICE_OUT, seal, now, full)
    drop_shifted(out, prices)
    # 내용이 같으면 다시 잠그지 않는다 (잠글 때마다 다른 파일이 되어 커밋이 생긴다)
    mark, h = ARCHIVE.with_name("bull_out.json"), bull_price.digest(out)
    if OUT.exists() and mark.exists() and mark.read_text() == h:
        print(f"[ok]   bull_flow: 새 값 없음 ({out['days'][-1]})")
        cup(kis, div, lastday)
        return True
    OUT.write_text(seal(out), encoding="utf-8")
    mark.write_text(h)
    print(f"[ok]   bull_flow: {len(out['firms'])}/{len(names)}개 기업, {out['days'][0]}~{out['days'][-1]}"
          f" (원자료 단위 {uname})" + (f", 이번에 실패 {len(bad)}개 {bad[:5]}" if bad else "")
          + f" / 주가 {len(out['price']['firms'])}개" + (f", 실패 {len(nop)}개 {nop[:8]}" if nop else ""))
    cup(kis, div, lastday)
    return True


def cup(*api):
    """국내 전 종목 컵앤핸들. api = (kis, 단위 나눗수, 마지막 거래일), 찾은 종목의 수급을 받을 때 쓴다. 실패해도 수급·주가 갱신은 그대로 올라간다."""
    try:
        try:
            from tools import bull_all
        except ImportError:
            import bull_all
        bull_all.run(*api)
    except Exception as e:
        print(f"[fail] bull_all: {type(e).__name__} {e}")


if __name__ == "__main__":
    from fetch import load_dotenv
    load_dotenv()
    try:
        if not run(sys.argv[1:]):
            sys.exit(1)
    except KisError as e:
        sys.exit(f"[fail] bull_flow: {e}")

"""코스피 시장 전체의 투자자별 순매수(일별)를 받아 '외국인이 돌아오면 오른다'를 확인한다.

    python tools/bull_market.py            # 2019년부터 받아(이어받기) 표를 출력
    python tools/bull_market.py --raw      # 응답 첫 줄의 항목 이름만 출력 (항목·단위 확인용)
    python tools/bull_market.py --offline  # 보관분으로 계산만

.env 의 KIS_APP_KEY / KIS_APP_SECRET 을 쓴다(bull_flow.py 의 Kis). 시세 조회만 부른다.
보관: data/bull_market.csv (커밋 금지). 금액은 억원. 화면에는 아직 싣지 않는다.

신호는 그날 장이 끝난 뒤에야 알 수 있으므로 이후 수익률은 다음 거래일 종가부터 잰다.
"""
import csv
import statistics as st
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "bull_market.csv"
START = "20190101"
COLS = ("frgn", "orgn", "prsn", "etc_corp", "scrt", "ivtr", "pe_fund", "bank", "insu", "mrbn", "fund")
HOLD = (5, 10, 20, 60)


def call(k, day):
    return k.get("domestic-stock/v1/quotations/inquire-investor-daily-by-market", "FHPTJ04040000", {
        "FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": "0001", "FID_INPUT_DATE_1": day,
        "FID_INPUT_ISCD_1": "KSP", "FID_INPUT_DATE_2": day, "FID_INPUT_ISCD_2": "0001"}).get("output") or []


def load():
    if not OUT.exists():
        return {}
    with open(OUT, encoding="utf-8") as f:
        return {r["d"]: {c: float(v) for c, v in r.items() if c != "d"} for r in csv.DictReader(f)}


def save(h):
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(("d", "close") + COLS)
        for d in sorted(h):
            w.writerow([d, h[d]["close"]] + [h[d][c] for c in COLS])


def collect(k, h):
    now = datetime.now()
    day = (now if now.hour >= 16 else now - timedelta(days=1)).strftime("%Y%m%d")
    known = set(h)
    while day >= START:
        got = {}
        for r in call(k, day):
            d = r.get("stck_bsop_date") or ""
            if START <= d <= day and r.get("bstp_nmix_prpr"):
                got[d] = {"close": float(r["bstp_nmix_prpr"]),
                          **{c: float(r[c + "_ntby_tr_pbmn"]) / 100 for c in COLS}}   # 백만원 → 억원
        if not got:
            break
        h.update(got)
        if known and min(got) <= max(known) and min(known) <= START[:4] + "0131":
            break
        day = (datetime.strptime(min(got), "%Y%m%d") - timedelta(days=1)).strftime("%Y%m%d")
    return h


def ret(px, i, n):
    """i 일 저녁에 신호를 보고 다음 날 종가에 사서 n 거래일 든 수익률(%)."""
    return (px[i + 1 + n] / px[i + 1] - 1) * 100 if i + 1 + n < len(px) else None


def study(h, start=START):
    ds = [d for d in sorted(h) if d >= start]
    px, f = [h[d]["close"] for d in ds], [h[d]["frgn"] for d in ds]
    s = lambda i, n: sum(f[i - n + 1:i + 1]) if i >= n - 1 else 0
    rules = {
        "5일 연속 순매수(첫날)": lambda i: i >= 5 and min(f[i - 4:i + 1]) > 0 and f[i - 5] <= 0,
        "5일 합계 순매수 전환": lambda i: i >= 5 and s(i, 5) > 0 >= s(i - 1, 5),
        "20일 합계 순매수 전환": lambda i: i >= 20 and s(i, 20) > 0 >= s(i - 1, 20),
        "60일 순매도 중 5일 연속 순매수": lambda i: i >= 60 and min(f[i - 4:i + 1]) > 0 and f[i - 5] <= 0 and s(i - 5, 55) < 0,
        "5일 연속 순매도(첫날)": lambda i: i >= 5 and max(f[i - 4:i + 1]) < 0 and f[i - 5] >= 0,
    }
    print(f"\n[{ds[0]}~{ds[-1]}] {len(ds)}거래일   칸: 평균% / 중앙값% / 오른 비율% (건수)")
    print("  " + "이후 보유".ljust(20) + "".join(f"{n}일".rjust(26) for n in HOLD))
    rows = {"아무 날이나": range(60, len(ds)), **{k: [i for i in range(len(ds)) if g(i)] for k, g in rules.items()}}
    for name, idx in rows.items():
        out = []
        for n in HOLD:
            v = [x for x in (ret(px, i, n) for i in idx) if x is not None]
            out.append(f"{st.mean(v):+.1f}/{st.median(v):+.1f}/{sum(x > 0 for x in v) / len(v) * 100:.0f} ({len(v)})" if v else "-")
        print("  " + name.ljust(20) + "".join(o.rjust(26) for o in out))
    return ds, rows


def main(a):
    h = load()
    if "--offline" not in a:
        from fetch import load_dotenv
        load_dotenv()
        from tools.bull_flow import Kis
        k = Kis()
        if "--raw" in a:
            r = call(k, "20261230")
            print(len(r), r[0] if r else "빈 응답")
            return
        h = collect(k, h)
        save(h)
    print(len(h), "일", min(h), max(h))
    print("연도별 순매수(조원)  외국인 기관 개인 기타법인")
    for y in sorted({d[:4] for d in h}):
        print(" ", y, *(f"{sum(v[c] for d, v in h.items() if d[:4] == y) / 1e4:+9.2f}" for c in COLS[:4]))
    print("2026년 월별(조원)  외국인 기관 개인 기타법인 | 연기금 금융투자 | 월말 지수")
    for m in sorted({d[:6] for d in h if d >= "2026"}):
        x = [h[d] for d in sorted(h) if d[:6] == m]
        print(" ", m, *(f"{sum(v[c] for v in x) / 1e4:+8.2f}" for c in COLS[:4]), "|",
              *(f"{sum(v[c] for v in x) / 1e4:+8.2f}" for c in ("fund", "scrt")), "|", x[-1]["close"])
    ds, rows = study(h)
    study(h, "20240101")
    px = [h[d]["close"] for d in ds]
    print("\n60일 순매도 중 5일 연속 순매수가 나온 날과 이후 20·60일(%)")
    for i in rows["60일 순매도 중 5일 연속 순매수"]:
        print(" ", ds[i], *(("%+.1f" % r) if (r := ret(px, i, n)) is not None else "-" for n in (20, 60)))


if __name__ == "__main__":
    main(sys.argv[1:])

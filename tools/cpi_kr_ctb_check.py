"""한국 CPI — 품목 기여도의 합이 실제 상승률과 맞는지 확인 (화면의 기여도 탭과 같은 식).

    python tools/cpi_kr_ctb_check.py            # 연도별 최대 차이(%p)
    python tools/cpi_kr_ctb_check.py 2025-01    # 그 달부터 월별 차이

가중치 선택: 비교 시작월이 2025-01 이후 → 2025년, 아니면 해당 월이 2022년 이후 → 2022년, 그 전 → 2020년.
기준년 개편 뒤에는 이 표의 '2026' 열이 0.01 안팎이어야 가중치가 제대로 들어간 것이다.
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
D = Path(__file__).resolve().parent.parent / "docs" / "data"


def load(fid):
    return {s["name"]: {p["d"]: p["v"] for p in s["data"]}
            for s in json.loads((D / f"{fid}.json").read_text(encoding="utf-8"))["series"]}


ITEMS, LIV = load("kr_cpi_items"), load("kr_cpi_living")
S = [x for x in json.loads((D / "cpi_struct.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip().rstrip(";"))
     if not x["agg"]]
IDX = {
    "총지수": (load("kr_cpi")["총지수"], lambda x: 1, lambda x: 1),
    "근원": (load("kr_cpi_core")["식료품 및 에너지제외 지수"], lambda x: x["core"], lambda x: x["core25"]),
    "생활물가": (LIV["생활물가지수"], lambda x: x["liv"], lambda x: x["liv25"]),
    "전월세포함": (LIV["전·월세포함 생활물가지수"], lambda x: x["liv"] or x["jw"], lambda x: x["liv25"] or x["jw"]),
}


def avg(m, y):
    v = [m[d] for d in m if d.startswith(f"{y}-")]
    return sum(v) / 12 if len(v) == 12 else None


def gaps(T, old, new, lag):
    ds, out = sorted(T), {}
    for i, d in enumerate(ds):
        if i < lag:
            continue
        p = ds[i - lag]
        key, y, mem = ("w25", 2025, new) if p >= "2025" else ("w22", 2022, old) if d >= "2022" else ("w20", 2020, old)
        xs = [x for x in S if mem(x)]
        W, TA, s = sum(x[key] or 0 for x in xs), avg(T, y), 0
        for x in xs:
            m = ITEMS[x["n"]]
            if not x[key] or d not in m or p not in m:
                continue
            a = avg(m, y)
            f = TA / a if a else T[min(m)] / m[min(m)]
            s += (m[d] - m[p]) * f / T[p] * x[key] / W * 100
        out[d[:7]] = (T[d] / T[p] - 1) * 100 - s
    return out


since = sys.argv[1] if len(sys.argv) > 1 else None
for nm, (T, old, new) in IDX.items():
    for lag, tag in ((1, "MoM"), (12, "YoY")):
        g = gaps(T, old, new, lag)
        if since:
            print(f"{nm} {tag}  " + "  ".join(f"{d[2:]}:{v:+.3f}" for d, v in g.items() if d >= since))
        else:
            ys = sorted({d[:4] for d in g if d >= "2018"})
            print(f"{nm:<6} {tag}  " + "  ".join(f"{y}:{max(abs(v) for d, v in g.items() if d[:4] == y):.3f}" for y in ys))

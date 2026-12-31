"""소비자물가 품목 구성·가중치 파일 생성 (2025년 기준 개편, 455개 품목).

    python tools/build_cpi_weights.py          # 검산만
    python tools/build_cpi_weights.py --write  # docs/data/cpi_struct.js · cpi_weights.js 저장

2025년 가중치: tools/cpi_weights_2025.txt
  = 국가데이터처 보도자료 '2025년 기준 소비자물가지수 개편결과'(2026-12-18) 붙임2.
    https://mods.go.kr/board.es?act=view&bid=213&list_no=448388&mid=a10301040200
2020·2022년 가중치: 개편 전 파일(OLD_REV 커밋)에서 가져와 새 품목명으로 옮긴다.
  이름만 바뀐 품목은 2015~2024년 옛·새 지수의 비율이 일정한 것을 확인한 짝이다.
품목 순서·중분류: kr_cpi_items 의 계열 순서. 생활물가 대상: kr_cpi_living 의 품목.
core·liv 는 2024년까지, core25·liv25 는 2025년부터의 대상 품목이다.
검산(전부 맞아야 저장): 부문별 품목 수·합계, 중분류 합계, 근원 303개 778.6, 생활물가 149개 522.6.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "docs" / "data"
OLD_REV = "c05afd3"

DIV = {  # 부문: (이름, 품목 수, 가중치)
    "A": ("01 식료품 및 비주류음료", 143, 149.3), "B": ("02 주류 및 담배", 7, 13.6),
    "C": ("03 의류 및 신발", 25, 46.8), "D": ("04 주택·수도·전기 및 연료", 14, 181.6),
    "E": ("05 가정용품 및 가사서비스", 50, 41.1), "F": ("06 보건", 29, 74.5),
    "G": ("07 교통 및 운송", 35, 105.0), "H": ("08 정보통신", 16, 54.4),
    "I": ("09 오락 및 문화", 38, 51.0), "J": ("10 교육", 19, 67.8),
    "K": ("11 음식 및 숙박", 44, 155.1), "L": ("12 기타 상품 및 서비스", 35, 59.8),
}
MID = {  # 중분류 2025년 가중치 (보도자료 품목성질별 표)
    "(농산물)곡물": 5.6, "(농산물)채소": 14.0, "(농산물)과실": 15.1, "(농산물)기타농산물": 2.7,
    "축산물": 24.7, "수산물": 9.6, "가공식품": 82.7, "내구재": 64.8, "섬유제품": 41.3,
    "출판물": 3.7, "석유류": 37.5, "의약품": 16.1, "화장품": 12.2, "기타": 56.4,
    "전기 · 가스 · 수도": 38.9, "집세": 105.2, "공공서비스": 117.6, "외식": 148.6, "외식제외": 203.3,
}
# 신규 품목은 KOSIS 표에서 맨 뒤에 몰려 나온다 → 제 중분류로 옮긴다
NEW_MID = {"밀키트": "가공식품", "조립식수납가구": "내구재", "전기승용차": "내구재", "스마트워치": "내구재",
           "전기차충전료": "전기 · 가스 · 수도", "마라탕": "외식", "샐러드": "외식",
           "클라우드저장공간이용료": "외식제외", "소프트웨어구독료": "외식제외",
           "영유아강습료": "외식제외", "온라인쇼핑구독료": "외식제외"}
RENAME = {  # 새 이름: 옛 이름
    "전통식물성기름": "참기름", "RV승용차": "다목적승용차", "태블릿PC": "휴대용멀티미디어기기",
    "음향기기": "영상음향기기", "미용기기": "헤어드라이어", "신문및정기간행물": "신문",
    "헤어제품": "샴푸", "바디제품": "바디워시", "수저및칼": "수저", "가사관리서비스료": "가사도우미료",
    "간병서비스료": "간병도우미료", "이동수단이용료": "승용차임차료", "배송및배달이용료": "택배이용료",
    "정보처리기기수리비": "컴퓨터수리비", "모텔숙박료": "여관숙박료"}
MERGE = {"찌개백반": ["김치찌개백반", "된장찌개백반"], "기타음료": ["기타음료", "기능성음료"],
         "목욕료": ["목욕료", "찜질방이용료"], "미용료": ["미용료", "이발료"]}
# 나뉜 품목은 옛 가중치를 2025년 가중치 비율로 나눈다 (근사). 전기승용차는 지수가 2022년부터라 2020년 몫은 0
SPLIT = {"국산돼지고기": "돼지고기", "수입돼지고기": "돼지고기", "온라인게임이용료": "온라인콘텐츠이용료",
         "스트리밍서비스이용료": "온라인콘텐츠이용료", "하이브리드승용차": "전기동력차", "전기승용차": "전기동력차"}
ENERGY = {"전기차충전료", "휘발유", "경유", "등유", "취사용LPG", "자동차용LPG", "전기료", "도시가스", "지역난방비"}


def js(text):
    return json.loads(text.split("=", 1)[1].strip().rstrip(";"))


def names(fid):
    return [s["name"] for s in json.loads((D / f"{fid}.json").read_text(encoding="utf-8"))["series"]]


def main():
    W, div_of = {}, {}
    for line in (ROOT / "tools" / "cpi_weights_2025.txt").read_text(encoding="utf-8").splitlines():
        k, rest = line.split(" ", 1)
        for x in rest.split(", "):
            n, v = x.rsplit("=", 1)
            W[n] = float(v); div_of[n] = k
    old = js(subprocess.run(["git", "show", f"{OLD_REV}:docs/data/cpi_struct.js"], cwd=ROOT,
                            capture_output=True, check=True).stdout.decode("utf-8"))
    leaf = {n["n"]: n for n in old if not n["agg"]}
    aggs = [n for n in old if n["agg"]]
    living = set(names("kr_cpi_living"))

    def past(n, key):
        if n in MERGE:
            return round(sum(leaf[o][key] or 0 for o in MERGE[n]), 1)
        if n in SPLIT:
            sib = [m for m, o in SPLIT.items() if o == SPLIT[n]]
            if SPLIT[n] == "전기동력차" and key == "w20":
                return leaf["전기동력차"][key] if n == "하이브리드승용차" else None
            return round((leaf[SPLIT[n]][key] or 0) * W[n] / sum(W[m] for m in sib), 2)
        o = leaf.get(RENAME.get(n, n))
        return o[key] if o else None

    def was(n, key):                       # 개편 전 대상 여부 (신규 품목은 0)
        src = (MERGE.get(n) or [SPLIT.get(n) or RENAME.get(n, n)])[0]
        return leaf[src][key] if src in leaf else 0

    def core25(n):                         # 근원 = 식료품·비주류음료(A)와 에너지를 뺀 것
        #   건강기능식품·홍삼·인삼·비타민제·유산균은 분류 개편으로 보건 → 식료품으로 옮겨 근원에서 빠졌다
        return 0 if div_of[n] == "A" or n in ENERGY else 1

    mids, cur = {}, None
    agg_names = {a["n"] for a in aggs}
    for n in names("kr_cpi_items"):
        if n in agg_names:
            cur = n
        else:
            mids.setdefault(NEW_MID.get(n, cur), []).append(n)
    out = []
    for a in aggs:
        out.append(a)
        for n in mids.get(a["n"], []):
            out.append({"n": n, "lv": a["lv"] + 1, "agg": 0, "w20": past(n, "w20"), "w22": past(n, "w22"),
                        "w25": W[n], "core": was(n, "core"), "liv": was(n, "liv"),
                        "core25": core25(n), "liv25": int(n in living), "jw": int(n in ("전세", "월세"))})
    lf = [x for x in out if not x["agg"]]

    bad = []
    def ck(label, got, want):
        ok = abs(got - want) < 0.05
        print(f"  {'OK ' if ok else '✗  '}{label}: {got:.1f} / {want}")
        if not ok:
            bad.append(label)
    s25 = lambda xs: sum(x["w25"] for x in xs)
    ck("품목 수", len(lf), 455); ck("합계", s25(lf), 1000)
    for k, (nm, cnt, w) in DIV.items():
        xs = [x for x in lf if div_of[x["n"]] == k]
        ck(f"{nm} 개수", len(xs), cnt); ck(nm, s25(xs), w)
    for m, w in MID.items():
        ck(m, sum(W[n] for n in mids[m]), w)
    c, l = [x for x in lf if x["core25"]], [x for x in lf if x["liv25"]]
    ck("근원 개수", len(c), 303); ck("근원", s25(c), 778.6)
    ck("생활물가 개수", len(l), 149); ck("생활물가", s25(l), 522.6)
    print(f"  참고: 새 품목으로 옮긴 옛 가중치 합 2020 {sum(x['w20'] or 0 for x in lf):.1f}"
          f" · 2022 {sum(x['w22'] or 0 for x in lf):.1f} (나머지는 제외된 품목)")
    if bad:
        sys.exit(f"검산 실패: {bad}")

    by = {x["n"]: x for x in lf}
    cats = []
    for k, (nm, _, w) in DIV.items():
        xs = [by[n] for n in W if div_of[n] == k]
        cats.append({"name": nm, "items": [{q: x[q] for q in ("n", "w20", "w22", "w25", "liv25")} for x in xs],
                     "w20": round(sum(x["w20"] or 0 for x in xs), 1),
                     "w22": round(sum(x["w22"] or 0 for x in xs), 1), "w25": w})
    if "--write" in sys.argv:
        for f, var, obj in (("cpi_struct.js", "__CPI_STRUCT__", out), ("cpi_weights.js", "__CPI_ITEMS__", cats)):
            (D / f).write_text(f"window.{var}={json.dumps(obj, ensure_ascii=False)};", encoding="utf-8", newline="\n")
        print("저장했습니다.")


if __name__ == "__main__":
    main()

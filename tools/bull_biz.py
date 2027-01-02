"""Bull Box 기업 소개 자료 받기 (전자공시 정기보고서의 '사업의 내용').

    python tools/bull_biz.py             # 새 보고서가 나온 기업만 받는다
    python tools/bull_biz.py 005930      # 한 기업만 받아 글로 보여 준다

회사 번호와 접수번호는 bull_dart.py 가 만든 data/bull_dart_raw.json 에서 가져온다(먼저 그쪽을 돌릴 것).
결과: data/bull_biz_raw.json  {종목코드: {분기: {no, t: {절 제목: 글}}}}. 표는 칸을 | 로 나눈 글로 둔다. 커밋하지 않는다.
화면에 나가는 소개 글은 이 원문을 읽고 따로 쓴다. 자동으로 돌지 않는다.
"""
import io
import json
import re
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
RAW = ROOT / "data" / "bull_dart_raw.json"
OUT = ROOT / "data" / "bull_biz_raw.json"
WANT = re.compile(r"사업의\s*개요|제품|매출|영업의\s*(개황|현황|종류)")


def plain(x):
    """DART 문서 조각을 글로. 표 한 줄은 '칸 | 칸'."""
    x = re.sub(r"(?s)<(STYLE|SCRIPT)\b.*?</\1>", "", x)
    x = re.sub(r"\s*[\r\n]+\s*", " ", x)
    x = re.sub(r"(?i)</T[DEUH]>\s*(?=<T[DEUH]\b)", " | ", x)
    x = re.sub(r"(?i)</(TR|P|TITLE|TABLE)>|<BR\s*/?>|&cr;", "\n", x)
    # 칸 안의 줄바꿈 때문에 표 한 줄이 갈라지지 않게, 태그를 지운 뒤 | 로 끝나거나 시작하는 줄을 붙인다
    x = unescape(re.sub(r"<[^>]+>", "", x)).replace("\xa0", " ")
    x = re.sub(r"[ \t]+", " ", x)
    x = re.sub(r"\s*\n\s*(?=\|)|(?<=\|)\s*\n\s*", " ", x)
    return re.sub(r"\s*\n\s*", "\n", x).strip()


def sections(doc):
    """'사업의 내용' 아래 절들 가운데 개요·제품·매출 {제목: 글}."""
    heads = [(m.start(), m.end(), plain(m[1])) for m in re.finditer(r"(?is)<TITLE\b[^>]*>(.*?)</TITLE>", doc)]
    top = [i for i, h in enumerate(heads) if re.search(r"사업의\s*내용", h[2])]
    if not top:
        return {}
    out = {}
    for i in range(top[0], len(heads)):
        if i > top[0] and re.match(r"\s*(III|Ⅲ)", heads[i][2]):
            break
        end = heads[i + 1][0] if i + 1 < len(heads) else len(doc)
        t = plain(doc[heads[i][1]:end])
        if t and (i == top[0] or WANT.search(heads[i][2])):
            out[heads[i][2]] = t[:60000]
    return out


def fetch(api, no):
    b = api.get("document.xml", rcept_no=no).content
    if b[:2] != b"PK":
        m = re.search(r"<message>(.*?)</message>", b.decode("utf-8", "replace"))
        raise RuntimeError(m[1] if m else "알 수 없는 응답")
    z = zipfile.ZipFile(io.BytesIO(b))
    name = next((n for n in z.namelist() if n == no + ".xml"), z.namelist()[0])
    raw = z.read(name)
    try:
        doc = raw.decode("utf-8")
    except UnicodeDecodeError:
        doc = raw.decode("cp949", "replace")
    return sections(doc)


def main(only):
    from fetch import load_dotenv
    load_dotenv()
    from bull_dart import Dart
    src = json.loads(RAW.read_text(encoding="utf-8"))
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    jobs = []
    for c, v in src.items():
        if only and c not in only:
            continue
        have = sorted(p for p, r in v["raw"].items() if r and r.get("no"))
        # 가장 최근 보고서와 가장 최근 사업보고서(분기 보고서는 내용을 줄여 적는 회사가 있다)
        for p in {*have[-1:], *[p for p in have if p.endswith("Q4")][-1:]}:
            if only or (old.get(c, {}).get(p) or {}).get("no") != v["raw"][p]["no"]:
                jobs.append((c, p, v["raw"][p]["no"]))
    api, bad = Dart(), []

    def one(j):
        try:
            return j, fetch(api, j[2])
        except Exception as e:
            return j, f"{type(e).__name__} {e}"
    with ThreadPoolExecutor(6) as ex:
        for (c, p, no), t in ex.map(one, jobs):
            if isinstance(t, str) or not t:
                bad.append(f"{c} {p} {t or '사업의 내용을 찾지 못함'}")
                continue
            old.setdefault(c, {})[p] = {"no": no, "t": t}
            if only:
                print(c, p, no, *[f"\n## {k}\n{x[:6000]}" for k, x in t.items()])
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)
    print(f"[ok]   bull_biz: 보고서 {len(jobs) - len(bad)}/{len(jobs)}건, 보관 {len(old)}개 기업")
    for b in bad:
        print("  [warn] " + b)


if __name__ == "__main__":
    main(sys.argv[1:])

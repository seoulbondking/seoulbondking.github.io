"""indicators.yaml 에 정의된 모든 지표를 수집해 docs/data/*.json 으로 저장.

사용법:
    python fetch.py              # 전체 수집 (증분)
    python fetch.py kr_gdp_real  # 특정 지표만
    python fetch.py --full       # 아카이브 무시하고 처음부터 전체 재수집

증분 수집:
    yaml 에 start_year 를 지정한 지표는 첫 실행에서 그 해부터 전체를 받아
    docs/data/<id>.json 에 아카이브하고, 이후 실행은 최근 refetch_years
    (기본 2년)만 다시 받아 기존 데이터에 병합한다 (통계 개정 반영).

API 키: 환경변수 또는 이 폴더의 .env 파일 (KOSIS_API_KEY=...)
"""
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import yaml

from fetchers import (bea, frbsf, cftc, mof, pce_diffusion, kosis, ecos,
                      reb, bls, freesis, bok, seibro, fred, infomax, acm, krx,
                      ecos_xlsx, nowcast, clevelandfed, treasurydirect, fiscaldata, gdpnow, ism, bokfsr, eia, nyfed_hhdc)

ROOT = Path(__file__).parent
DATA_DIR = ROOT / "docs" / "data"

# 소스 이름 → fetch 함수. 새 소스(fred, bls...)는 여기에 등록.
SOURCES = {
    "kosis": kosis.fetch,
    "ecos": ecos.fetch,
    "reb": reb.fetch,
    "bls": bls.fetch,
    "freesis": freesis.fetch,
    "bok": bok.fetch,
    "seibro": seibro.fetch,
    "fred": fred.fetch,
    "infomax": infomax.fetch,
    "acm": acm.fetch,
    "krx": krx.fetch,
    "ecos_xlsx": ecos_xlsx.fetch,
    "nowcast": nowcast.fetch,
    "bea": bea.fetch,
    "pce_diffusion": pce_diffusion.fetch,
    "frbsf": frbsf.fetch,
    "mof": mof.fetch,
    "cftc": cftc.fetch,
    "clevelandfed": clevelandfed.fetch,
    "treasurydirect": treasurydirect.fetch,
    "fiscaldata": fiscaldata.fetch,
    "gdpnow": gdpnow.fetch,
    "ism": ism.fetch,
    "bokfsr": bokfsr.fetch,
    "eia": eia.fetch,
    "nyfed_hhdc": nyfed_hhdc.fetch,
}

KST = timezone(timedelta(hours=9))


def load_dotenv():
    """같은 폴더의 .env 파일을 환경변수로 로드.

    .env 값이 항상 우선한다(기존 OS 환경변수에 옛 키가 남아 있어도 .env로 덮어씀).
    단, 따옴표는 벗겨낸다. GitHub Actions엔 .env가 없어 Secrets 환경변수가 그대로 쓰인다.
    """
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ[k.strip()] = v.strip().strip('"').strip("'")


def _name_key(name: str) -> str:
    """이름 비교용 키 — 공백과 가운뎃점을 무시한다 ('전기 · 수도 · 가스' = '전기·수도·가스')."""
    return "".join(c for c in name if not c.isspace() and c not in "·ㆍ・")


def apply_names(ind: dict, series: list) -> list:
    """yaml 의 rename / require 를 적용한다 (통계표 개편으로 계열 이름이 바뀔 때)."""
    table = {_name_key(k): v for k, v in (ind.get("rename") or {}).items()}
    for s in series:
        s["name"] = table.get(_name_key(s["name"]), s["name"])
        # 대분류·중분류가 같은 이름을 쓰면(집세 D / D01) 같은 날짜가 두 번 온다 → 한 번만 남긴다
        if ind.get("base") and s.get("data"):
            s["data"] = list({p["d"]: p for p in s["data"]}.values())
    names = {s["name"] for s in series if s.get("data")}
    missing = [n for n in ind.get("require") or [] if n not in names]
    if missing:
        raise ValueError(f"필수 시리즈 없음 {missing} — 기존 아카이브 유지."
                         f" 받은 이름: {sorted(names)[:12]}")
    return series


def merge_series(old_series: list, new_series: list) -> list:
    """아카이브 시리즈에 신규 수집분을 병합 (같은 날짜는 신규 값으로 갱신).

    시리즈 구성은 신규 수집 기준 — 이름이 바뀐 옛 시리즈는 버린다.
    """
    old_map = {
        s["name"]: {p["d"]: p["v"] for p in s["data"]} for s in old_series
    }
    merged = []
    for s in new_series:
        pts = old_map.get(s["name"], {})
        pts.update({p["d"]: p["v"] for p in s["data"]})
        merged.append({
            "name": s["name"],
            "data": [{"d": d, "v": v} for d, v in sorted(pts.items())],
        })
    return merged


def derive_annual(base_payload: dict) -> list:
    """분기 시리즈를 연도별 합산해 연간 시리즈 생성 (4개 분기가 모두 있는 해만)."""
    series = []
    for s in base_payload["series"]:
        by_year: dict[str, list] = {}
        for p in s["data"]:
            by_year.setdefault(p["d"][:4], []).append(p["v"])
        data = [
            {"d": f"{y}-12-31", "v": round(sum(vs), 1)}
            for y, vs in sorted(by_year.items()) if len(vs) == 4
        ]
        if data:
            series.append({"name": s["name"], "data": data})
    return series


def archive_start_year(payload: dict) -> int | None:
    """아카이브 JSON에서 가장 이른 관측 연도."""
    try:
        return min(
            int(s["data"][0]["d"][:4]) for s in payload["series"] if s["data"]
        )
    except (KeyError, ValueError):
        return None


ALERT_TAIL_DAYS = 20      # 알림 계산에 필요한 최근 영업일 수 (5영업일 변동 + 여유)
# 알림 배지가 보는 지표. 일별 지표를 전부 담으면 금리 커브까지 딸려와 120KB 가 된다.
# 대시보드 index.html 의 FUND_ALERTS 가 쓰는 지표만 여기 적는다.
ALERT_INDICATORS = ["kr_fund_flow", "kr_repo_flow", "kr_bank_flow"]


# 새 지표가 나오면 메뉴 버튼에 배지를 띄울 대상.
#   버튼 하나가 지표 여러 개를 묶는 경우가 있어(미국 고용상황 등) 대표 지표만 본다.
#   단, 국내총생산은 실질이 먼저 나오고 명목이 늦게 따라오므로 둘을 따로 단다.
#
#   kind — 배지 문구와 '새로 나왔다'의 판정 단위를 함께 정한다
#     month   'YYYY-MM' 이 바뀌면  →  "8월 지표 업데이트"
#     quarter 'YYYY-Qn' 이 바뀌면  →  "실질 2분기 업데이트"   (label 을 앞에 붙인다)
#     plain   마지막 날짜가 바뀌면  →  "Update"
#             주간 지표(카드·아파트)는 '몇 월 지표'라는 말이 어색해서 이 쪽을 쓴다.
RELEASE_BADGE = {
    # 한국
    "kr_gdp_real":       {"btn": "gdpBtn",       "kind": "quarter", "label": "실질 "},
    "kr_gdp_nominal":    {"btn": "gdpBtn",       "kind": "quarter", "label": "명목 "},
    "kr_cpi":            {"btn": "cpiComboBtn",  "kind": "month"},
    "kr_emp_total":      {"btn": "krEmpBtn",     "kind": "month"},
    "kr_retail":         {"btn": "retailBtn",    "kind": "month"},
    "kr_household_loan": {"btn": "hdBtn",        "kind": "month"},
    "kr_m2_holder":      {"btn": "m2hBtn",       "kind": "month"},
    "kr_fvi":            {"btn": "fviBtn",       "kind": "quarter"},
    "kr_terms_trade":    {"btn": "totBtn",       "kind": "month"},
    "kr_card_weekly":    {"btn": "cardBtn",      "kind": "plain"},
    "kr_apt_sale_idx":   {"btn": "aptComboBtn",  "kind": "plain"},
    # 미국
    "us_pce":            {"btn": "usPceBtn",     "kind": "month"},
    "us_cpi":            {"btn": "usCpiBtn",     "kind": "month"},
    "us_ppi":            {"btn": "usPpiBtn",     "kind": "month"},
    "us_nowcast":        {"btn": "nowcBtn",      "kind": "month"},
    "us_nfp":            {"btn": "usEmpBtn",     "kind": "month"},
    "us_ism":            {"btn": "ismBtn",       "kind": "month"},
}
RELEASE_DAYS = 7          # 배지를 며칠 띄울지


def release_period(last_d: str, kind: str) -> str:
    """마지막 관측일 → 그 지표의 '발표 단위' 키."""
    if kind == "quarter":
        return f"{last_d[:4]}-Q{(int(last_d[5:7]) - 1) // 3 + 1}"
    if kind == "plain":
        return last_d
    return last_d[:7]


def write_releases(done: dict[str, str]) -> None:
    """지표별 '최신 월'과 '그 월이 처음 보인 날'을 docs/data/releases.js 에 적는다.

    done: {지표id: 'YYYY-MM-DD'}  이번 실행에서 수집한 지표의 마지막 관측일.

    since 를 데이터의 날짜가 아니라 '우리가 처음 본 날'로 잡는 이유는, 8월 지표가
    9월 중순에 나오기 때문이다. 발표일을 따로 알 수 없으니 fetch 가 처음 본 날을
    발표일로 친다. 처음 만들어질 때는 since 를 비워 둔다 — 안 그러면 기존 데이터가
    전부 '방금 나온 것'으로 잡혀 배지가 한꺼번에 뜬다.
    """
    path = DATA_DIR / "releases.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}

    today = datetime.now(KST).strftime("%Y-%m-%d")
    for ind_id, last_d in done.items():
        cfg = RELEASE_BADGE.get(ind_id)
        if not cfg or not last_d:
            continue
        period = release_period(last_d, cfg["kind"])
        prev = state.get(ind_id)
        if prev is None:
            state[ind_id] = {"period": period, "since": None}      # 첫 기록 — 배지 없음
        elif prev.get("period") != period:
            state[ind_id] = {"period": period, "since": today}     # 새 회차가 나왔다
            print(f"[new]  {ind_id}: {period} 확인 ({today} 부터 {RELEASE_DAYS}일간 배지)")

    path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    body = json.dumps({"days": RELEASE_DAYS, "cfg": RELEASE_BADGE, "state": state},
                      ensure_ascii=False)
    (DATA_DIR / "releases.js").write_text(
        f"window.__MACRO_RELEASES__={body};", encoding="utf-8")


def write_alert_tail(all_indicators: list[dict]) -> None:
    """알림용 '최근 며칠' 요약 파일 하나 (docs/data/alerts.js).

    대시보드 좌측 메뉴의 알림 배지는 첫 화면부터 떠야 하는데, 그러자고
    kr_fund_flow.js(2015년 백필 뒤 1.2MB)를 통째로 받는 건 낭비다.
    꼬리만 잘라 담으면 10KB 남짓이라 부담이 없다.
    """
    tail = {}
    for ind in all_indicators:
        if ind["id"] not in ALERT_INDICATORS:
            continue
        path = DATA_DIR / f"{ind['id']}.json"
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for s in payload.get("series", []):
            if s.get("data"):
                tail[s["name"]] = s["data"][-ALERT_TAIL_DAYS:]
    body = json.dumps({
        "updated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "days": ALERT_TAIL_DAYS,
        "series": tail,
    }, ensure_ascii=False)
    (DATA_DIR / "alerts.js").write_text(
        f"window.__MACRO_ALERTS__={body};", encoding="utf-8")
    print(f"[ok]   alerts.js: 시리즈 {len(tail)}개 × 최근 {ALERT_TAIL_DAYS}영업일"
          f" ({len(body.encode('utf-8')) / 1024:.1f}KB)")


def main():
    # 콘솔이 cp949 면 '—'·'→' 같은 문자 하나로 print 가 죽고, 그게 [CRASH] 로 루프 전체를 멈춘다
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    load_dotenv()
    config = yaml.safe_load((ROOT / "indicators.yaml").read_text(encoding="utf-8"))
    all_indicators = config["indicators"]     # 메뉴 목록은 항상 전체 기준
    indicators = all_indicators

    args = sys.argv[1:]
    force_full = "--full" in args
    only = {a for a in args if not a.startswith("--")}
    if only:
        indicators = [i for i in all_indicators if i["id"] in only]
        if not indicators:
            sys.exit(f"indicators.yaml 에 해당 id가 없습니다: {only}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    catalog, failures = [], []
    last_dates: dict[str, str] = {}      # 발표 배지용 {지표id: 마지막 관측일}

    this_year = datetime.now(KST).year
    # 지표 하나의 예상 못 한 오류가 뒤 지표 전부를 막지 않게 한다.
    #   fetch_fn 은 안쪽에서 이미 잡지만, 병합·저장·배지 계산에서 터지면
    #   프로세스가 그대로 죽어 남은 지표가 아예 실행되지 않았다
    #   (2026-09-21~30: us_gdpnow 의 data 없는 시리즈 → 뒤 25개가 9일간 정지).
    crashed_at = None
    try:
        for ind in indicators:
            out_path = DATA_DIR / f"{ind['id']}.json"
            incremental = False

            if ind["source"] == "derived":
                # 파생 지표: 다른 지표의 아카이브에서 계산 (예: 분기 → 연간 합산)
                base_path = DATA_DIR / f"{ind['params']['from']}.json"
                try:
                    base = json.loads(base_path.read_text(encoding="utf-8"))
                    series = derive_annual(base)
                except Exception as e:
                    print(f"[fail] {ind['id']}: 기반 지표({ind['params']['from']}) 오류 - {e}")
                    failures.append(ind["id"])
                    continue
                ind["_start_year"] = archive_start_year({"series": series}) or "-"
            else:
                fetch_fn = SOURCES.get(ind["source"])
                if fetch_fn is None:
                    print(f"[skip] {ind['id']}: 알 수 없는 source '{ind['source']}'")
                    continue

                # 수집 시작 연도 결정: 아카이브가 있으면 최근만(증분), 없으면 전체
                target_start = ind.get("start_year") or this_year - ind.get("lookback_years", 10)
                old = None
                if not force_full and out_path.exists():
                    try:
                        old = json.loads(out_path.read_text(encoding="utf-8"))
                    except (json.JSONDecodeError, OSError):
                        old = None
                # 아카이브가 설정된 시작연도보다 늦게 시작하면 (예: 2011 > 2000) 전체 재수집
                #
                # always_full: 매번 전 이력을 통째로 받아 아카이브를 갈아엎는다.
                #   소스 파일 자체가 작아서 증분이 의미 없고, 계열 이름이 시간에 따라
                #   바뀌는 경우(클리블랜드 나우캐스트의 '빈티지 · 2026-09 · …')에 필요하다.
                #   병합하면 지나간 계열이 영원히 쌓인다.
                #
                # base: 지수 기준연도. 아카이브와 다르면 옛 지수에 새 지수를 이어 붙이지 않고
                #   전체 기간을 새로 받아 통째로 바꾼다 (2026-12 소비자물가 2025=100 개편).
                if old is not None and ind.get("base") and old.get("base") != ind["base"]:
                    print(f"  [base] {ind['id']}: 기준연도 {old.get('base') or '기록 없음'}"
                          f" → {ind['base']} — 전체 기간을 다시 받습니다")
                    old = None
                incremental = (not ind.get("always_full")) and old is not None \
                    and (archive_start_year(old) or 9999) <= target_start
                ind["_start_year"] = (
                    this_year - ind.get("refetch_years", 2) if incremental else target_start
                )
                ind["_full"] = force_full      # 수집기가 '이미 받은 날짜 건너뛰기'를 무시할 수 있게
                ind["_has_archive"] = old is not None

                try:
                    series = apply_names(ind, fetch_fn(ind))
                except Exception as e:  # 한 지표 실패가 전체를 막지 않도록
                    print(f"[fail] {ind['id']}: {e}")
                    failures.append(ind["id"])
                    continue

                # 전체 재수집인데 0건이면 실패로 보고 아카이브를 지킨다.
                #   여러 표를 잇는 KOSIS 지표는 표마다 오류를 '건너뜀'으로 삼키고 빈 목록을
                #   돌려준다. 2026-10-07 KOSIS 인증키 만료 때 kr_vacancy 가 이 경로로
                #   빈 파일로 덮여 그대로 푸시됐다 (증분 지표는 아래 [keep] 이 막아 줬다).
                if not series and not incremental and not ind.get("merge_always") \
                        and out_path.exists():
                    try:
                        had = json.loads(out_path.read_text(encoding="utf-8")).get("series")
                    except (OSError, json.JSONDecodeError):
                        had = None
                    if had:
                        print(f"[fail] {ind['id']}: 수집 결과 0건 — 기존 아카이브 유지")
                        failures.append(ind["id"])
                        continue

                # merge_always: 일별 소스(FREESIS 등)는 최근치만 받아도 항상 아카이브에 병합
                if incremental or (ind.get("merge_always") and old is not None):
                    # 새로 받은 게 없으면(예: KRX '남을 날짜 0일') 아카이브를 그대로 둔다.
                    # merge_series 는 신규 목록 기준이라 빈 결과가 오면 아카이브가 통째로 지워진다.
                    if not series and old.get("series"):
                        print(f"  [keep] {ind['id']}: 신규 수집 0건 — 기존 아카이브 유지")
                        series = old["series"]
                        if old.get("_checked"):
                            ind["_krx_checked"] = old["_checked"]
                    else:
                        # 기존 지표에 시리즈를 새로 추가하면, 증분 수집이라 그 시리즈만
                        # 최근 refetch_years 치로 짧게 들어온다. 조용히 지나가면 나중에
                        # "왜 이 계열만 2년치지?" 로 되돌아온다 (2026-09: us_lmci 임금추적기).
                        if incremental:
                            known = {s["name"] for s in old.get("series", [])}
                            fresh = [s["name"] for s in series if s["name"] not in known]
                            if fresh:
                                # 새 계열이 증분(최근 2년치)으로만 들어오면 앞이 잘린 채 굳는다.
                                #   2026-11-26: BEA 503 으로 PCE 물가 31개 계열이 한 번 빠졌다가
                                #   다음 회차에 '새 계열'로 2024년부터만 다시 채워졌다.
                                #   → 그 자리에서 전체 기간을 다시 받는다. 실패하면 경고만 남긴다.
                                print(f"  [warn] {ind['id']}: 아카이브에 없던 시리즈 {len(fresh)}개"
                                      f" {fresh[:3]}{' …' if len(fresh) > 3 else ''} — 전체 기간으로 다시 받습니다")
                                ind["_start_year"] = target_start
                                try:
                                    full = apply_names(ind, fetch_fn(ind))
                                except Exception as e:
                                    full = None
                                    print(f"  [warn] {ind['id']}: 전체 재수집 실패({e}) —"
                                          f" 'python fetch.py {ind['id']} --full' 로 다시 받을 것")
                                if full:
                                    series = full
                        series = merge_series(old["series"], series)
                        # 이번 회차에 안 들어온 계열은 지우지 않고 아카이브 값을 유지한다.
                        #   수집기가 표 하나를 '건너뜀'으로 삼키면 그 계열이 아카이브에서 사라지고,
                        #   다음 회차에 '새 계열'로 최근 2년치만 다시 들어와 앞이 잘린다
                        #   (2026-11: kr_yield_daily 통안1년·국고30년, us_pce 물가 31개).
                        #   계열 이름을 바꿨다면 옛 이름이 남으니 --full 로 정리할 것.
                        got = {x["name"] for x in series}
                        kept = [x for x in old["series"] if x["name"] not in got and x.get("data")]
                        if kept:
                            print(f"  [keep] {ind['id']}: 이번에 안 들어온 시리즈 {len(kept)}개 유지"
                                  f" {[x['name'] for x in kept][:3]}{' …' if len(kept) > 3 else ''}"
                                  f" (이름을 바꾼 거면 --full 로 정리)")
                            series = series + kept

            # drop_before: 이 날짜 이전 관측치는 버린다.
            #   과거 수집분이 지금과 다른 통계였을 때 쓴다. 아카이브에 이미 들어간
            #   값도 매번 걸러내므로, 파일을 손으로 고쳐도 다시 살아나지 않는다.
            #   (2026-09: kr_repo_flow 의 2026-01 두 점이 895조 — 이후 260~280조대와
            #    3배 차이가 나고 사이에 195일 공백이 있어 다른 계열로 판단해 버렸다.)
            cut_d = ind.get("drop_before")
            if cut_d:
                n_before = sum(len(s["data"]) for s in series)
                for s in series:
                    s["data"] = [p for p in s["data"] if p["d"] >= cut_d]
                series = [s for s in series if s["data"]]
                n_after = sum(len(s["data"]) for s in series)
                if n_before != n_after:
                    print(f"  [drop] {ind['id']}: {cut_d} 이전 관측치 {n_before - n_after}개 제외")

            # series_first 에 지정된 항목(총계 등)을 맨 앞으로 정렬
            pinned = ind.get("series_first", [])
            if pinned:
                def sort_key(s, pinned=pinned):
                    return pinned.index(s["name"]) if s["name"] in pinned else len(pinned)
                series = sorted(series, key=sort_key)

            payload = {
                "id": ind["id"],
                "name": ind["name"],
                "unit": ind.get("unit", ""),
                "freq": ind["freq"],
                "updated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
                "series": series,
            }
            if ind.get("base"):
                payload["base"] = ind["base"]
            # ECOS 가중치·대분류 (with_weights 지표) — 대시보드 기여도 계산용
            meta = ind.get("_weights_meta")
            if meta:
                payload["weights"] = meta.get("weights")
                payload["top_level"] = meta.get("top_level")
                if meta.get("parents"):
                    payload["parents"] = meta["parents"]      # 항목명 → 상위 항목명 (트리)
                if meta.get("level_of"):
                    payload["level_of"] = meta["level_of"]     # 항목명 → 계층 레벨
            if ind.get("_acm_meta"):
                payload["acm"] = ind["_acm_meta"]                      # ACM 추정 진단 (주성분·지속성·적합도)
            if ind.get("_krx_checked"):
                payload["_checked"] = ind["_krx_checked"]              # KRX 조회 완료일 (휴장일 재조회 방지)
            body = json.dumps(payload, ensure_ascii=False)
            out_path.write_text(body, encoding="utf-8")
            # 더블클릭(file://)으로도 대시보드가 열리도록 JS 버전도 함께 저장
            (DATA_DIR / f"{ind['id']}.js").write_text(
                f"window.__MACRO__=window.__MACRO__||{{}};window.__MACRO__[{json.dumps(ind['id'])}]={body};",
                encoding="utf-8",
            )
            n_points = sum(len(s.get("data") or []) for s in series)
            tag = f"증분 {ind['_start_year']}~" if incremental else f"전체 {ind['_start_year']}~"
            print(f"[ok]   {ind['id']}: 시리즈 {len(series)}개, 관측치 {n_points}개 ({tag})")
            # 발표 배지용: 이 지표의 마지막 관측일
            #   data 없이 name+notes 만 있는 시리즈가 섞일 수 있다 (us_gdpnow 의
            #   '사유 · 2026 Q3' 말풍선). s["data"] 로 쓰면 KeyError 로 루프가 끊긴다
            #   — 2026-09-21~30 에 이걸로 #65 이후 25개 지표가 9일간 멈췄다.
            #   badge_skip: 이름에 이 문자열이 든 계열은 빼고 본다. 예상치(컨센서스)는
            #   발표 전에 다음 달 값이 먼저 들어와, 그대로 두면 안 나온 달에 배지가 뜬다.
            skip = ind.get("badge_skip") or []
            last_dates[ind["id"]] = max(
                (p["d"] for s in series if not any(k in s["name"] for k in skip)
                 for p in (s.get("data") or [])), default=None)

    except Exception:
        import traceback
        crashed_at = ind["id"]
        print(f"\n[CRASH] {crashed_at} 처리 중 루프가 중단되었습니다:\n"              + traceback.format_exc())
        failures.append(f"(중단){crashed_at}")

    # 대시보드 메뉴 목록: 항상 전체 지표 기준으로, 데이터 파일이 있는 것만 수록.
    # (일부만 수집해도 메뉴가 갱신되고, 이번에 실패해도 기존 지표는 유지된다)
    catalog = [
        {"id": i["id"], "name": i["name"], "freq": i["freq"], "unit": i.get("unit", "")}
        for i in all_indicators if (DATA_DIR / f"{i['id']}.json").exists()
    ]
    cat_body = json.dumps(catalog, ensure_ascii=False)
    (DATA_DIR / "index.json").write_text(cat_body, encoding="utf-8")
    (DATA_DIR / "index.js").write_text(
        f"window.__MACRO_INDEX__={cat_body};", encoding="utf-8"
    )
    print(f"[ok]   index.json: 지표 {len(catalog)}개")
    write_alert_tail(all_indicators)
    write_releases(last_dates)

    # Bull Box 종목별 수급 (.env 에 KIS 키가 있을 때만). 실패해도 매크로박스 수집 결과에는 영향이 없다
    if not only:
        try:
            from tools import bull_flow
            bull_flow.run(["--full"] if force_full else [])
        except Exception as e:
            print(f"[fail] bull_flow: {type(e).__name__} {e}")

    if failures:
        print(f"\n⚠ 실패한 지표: {failures}")
        print("  (기존 데이터는 그대로 유지됩니다. 국내 API가 해외 IP를 차단하면"
              " GitHub Actions에서 KOSIS·부동산원이 실패할 수 있습니다.)")
        # 전부 실패했을 때만 오류로 종료 → 일부만 실패하면 성공분은 커밋되도록
        if len(failures) >= len(indicators):
            sys.exit(1)
    if crashed_at:
        # 루프가 끊겼으면 남은 지표는 손도 못 댔다 — 조용히 성공으로 끝내면 안 된다
        skipped = [i["id"] for i in indicators].index(crashed_at)
        print(f"\n⚠ {crashed_at} 에서 중단 — 뒤따르는 지표"
              f" {len(indicators) - skipped - 1}개는 이번 실행에서 수집되지 않았습니다.")
        sys.exit(1)


class _Tee:
    """화면과 파일에 동시에 쓴다 — daily_update.bat 이 FETCH_LOG 로 켠다.

    2026-09-30 부터 bat 이 출력을 파일로 돌리고 끝난 뒤에 type 으로 보여줬는데,
    그러면 5~7분 동안 '---- fetch ----' 에서 멈춘 것처럼 보였다 (10-06).
    """
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for f in self.streams:
            f.write(s)
            f.flush()
        return len(s)

    def flush(self):
        for f in self.streams:
            f.flush()


if __name__ == "__main__":
    _log = os.environ.get("FETCH_LOG")
    if _log:
        _fh = open(_log, "w", encoding="utf-8")
        sys.stdout = _Tee(sys.__stdout__, _fh)
        sys.stderr = _Tee(sys.__stderr__, _fh)
    main()

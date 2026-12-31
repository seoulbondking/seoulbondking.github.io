"""전 종목을 섹터로 나눈다. bull_all.py 가 불러 쓴다.  점검: python tools/bull_sector.py [섹터id]

자료는 거래소 상장법인 목록의 업종과 주요제품(GitHub 공개 자료 fdr_krx_data_cache 의 data/listing/desc).
순서: 업종이 뚜렷하면 업종으로, 기계·전자부품·도매처럼 두루뭉술하면 주요제품에서 가장 먼저 나오는 낱말로,
      그것도 없으면 업종의 기본 섹터로 정한다. 섹터 id 는 Bull Box(docs/bullbox)와 같고 EXTRA 만 새로 더했다.
Bull Box 에 이미 있는 기업은 화면에서 firms.py 의 섹터로 덮어쓴다. 규칙으로 나눈 것이라 어긋나는 종목이 있을 수 있다.
"""
import re

EXTRA = {"elec": "IT·전자부품", "auto": "자동차·부품", "mach": "기계·산업재", "mat": "철강·화학·소재",
         "fin": "금융·지주", "etc": "통신·운송·기타"}

# 업종만으로 정하는 것 (위에서부터)
SURE = [
    ("bio", "의약|의료용"), ("defense", "선박|항공기|무기"), ("resources", "해상 운송|석유 정제|연료용 가스|연료 소매|광업"),
    ("fin", "금융|은행|보험|신탁업|회사 본부"), ("semis", "반도체 제조"), ("battery", "일차전지"),
    ("power", "^전기업|절연선|증기, 냉"),
    ("consumer", "식품|음료|식료품|담배|수산물|곡물|도축|낙농|과실|떡|어로|농업|작물|축산|의복|신발|가죽|섬유|직물|방적|편조|귀금속|소매|"
                 "영화|방송|오디오|오락|유원지|스포츠|여행|숙박|음식점|항공 여객|가구|악기|인형|화장품"),
    ("etc", "전기 통신업|육상|도로 화물|운송관련|창고|교육|학원|출판|인쇄|광고|경비|폐기물|환경"),
    ("auto", "자동차"), ("build", "건설|건물설비|시멘트|축조|건축자재|목재"),
]
# 두루뭉술한 업종: 주요제품에서 가장 먼저 나오는 낱말
WORDS = [
    ("semis", "반도체|웨이퍼|메모리|PCB|인쇄회로|광트랜시버|파운드리|프로브|식각|증착|포토레지스트|CCL|동박적층|Etch|ALD|CVD|Descum|어닐링"),
    ("battery", "2차전지|이차전지|배터리|양극|음극|전해액|전해질|분리막|리튬"),
    ("solar", "태양광|태양전지|풍력|신재생"), ("robot", "로봇|감속기|서보모터"),
    ("bio", "의약|의료|진단|치료|신약|백신|바이오|임상|병원|임플란트|유전자|유전체|필러|보톡스|보툴리눔|건강기능|줄기세포|항체|세포|단백질|펩타이드"),
    ("consumer", "화장품|화장|미용|식품|커피|의류|패션|생활용품|게임|드라마|음반|콘텐츠|컨텐츠|웹툰|면세|주방|완구|가전|면사|골프|샴푸|세제"),
    ("security", "보안|백신프로그램|방화벽|인증기|인증 기|본인인증|전자인증|암호"), ("power", "변압기|전선|차단기|배전|발전기|전력|개폐기|원자력|발전소|보일러"),
    ("defense", "방산|방위|항공기|항공우주|위성|유도무기|군수|조선|선박|레이더"),
    ("auto", "자동차|타이어|차량|브레이크|와이어링"),
    ("elec", "디스플레이|LCD|OLED|LED|휴대폰|핸드폰|스마트폰|카메라|콘덴서|커넥터|안테나|센서|터치|모바일|셋톱|통신장비|중계기|네트워크"),
    ("build", "건설|건축|아파트|부동산|리츠|레미콘|콘크리트|인테리어|토목|임대"),
    ("mat", "철강|강판|강관|스틸|알루미늄|동판|비철|화학|수지|필름|플라스틱|접착|도료|페인트|고무|제지|골판지|종이|섬유|유리"),
    ("ai", "인공지능|AI|클라우드|소프트웨어|시스템통합|SI|포털|플랫폼|솔루션|데이터"),
]
# 낱말도 없을 때의 업종 기본값
BASE = [
    ("ai", "소프트웨어|프로그래밍|호스팅|정보 서비스|정보서비스"), ("bio", "자연과학"), ("power", "전동기|전기장비"),
    ("elec", "전자부품|통신 및 방송 장비|영상 및 음향|컴퓨터 및|마그네틱|사진장비|전구|정밀기기"),
    ("mach", "기계|금속 가공|구조용 금속|운송장비"), ("consumer", "가정용|생활용품|그외 기타 제품"),
    ("mat", "철강|비철|화학|플라스틱|고무|펄프|종이|골판지|유리|요업|비금속|금속 주조|비료"), ("build", "부동산|건축기술|전기 및 통신 공사"),
]
CLEAR = re.compile("의약품 제조업|기초 의약|의료용")


def sector(industry, products):
    """섹터 id"""
    if not CLEAR.search(industry) and "소프트웨어" in industry and re.search("게임", products):
        return "consumer"
    for s, w in SURE:
        if re.search(w, industry):
            return s
    hit = [(m.start(), i, s) for i, (s, w) in enumerate(WORDS) for m in [re.search(w, products)] if m]
    if hit:
        s = min(hit)[2]
        # 소프트웨어 회사의 '전력 데이터'·'건설 솔루션' 같은 말에 끌려가지 않게 한다
        if not (re.search("소프트웨어|프로그래밍|호스팅|정보 서비스", industry) and s not in ("security", "robot", "bio", "consumer")):
            return s
    return next((s for s, w in BASE if re.search(w, industry)), "etc")


if __name__ == "__main__":
    import sys
    from collections import Counter
    from pathlib import Path
    sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
    import bull_all
    arc = bull_all.load(bull_all.ARCHIVE)
    desc = bull_all.describe(arc)
    got = {c: sector(*desc.get(c, ("", ""))) for c in arc["s"]}
    print(Counter(got.values()), "자료 없음", sum(c not in desc for c in got))
    for c, s in got.items():
        if s in sys.argv[1:]:
            print(s, arc["s"][c]["n"], "|", *desc.get(c, ("", "")), sep="  ")

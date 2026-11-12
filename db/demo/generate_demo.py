"""발표 시연용 데모 데이터 SQL 생성기.

    python db/demo/generate_demo.py      # → db/demo/demo_data.sql

표준 라이브러리만 사용한다. 고정 시드를 쓰므로 몇 번을 실행해도 같은 SQL이 나온다.
가격 스냅샷은 backend/app/routes/pricing.py 의 quote() 계산식을 그대로 따른다.
"""
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import hashlib
import random
import uuid

SEED = 20261111
PASSWORD = 'demo1234!'
OUT = Path(__file__).with_name('demo_data.sql')
rng = random.Random(SEED)
D = Decimal

# ------------------------------------------------------------------ 기존 시드 (db/init/02_seed.sql)
# 데모 SQL은 아래 값이 그대로일 때만 적재된다 (가드 참고).
SEED_BEANS = [  # code, name, price, biz
    ('ETH-YRG-01', '에티오피아 예가체프', '55.00', '45.00'),
    ('COL-HUI-01', '콜롬비아 수프리모', '38.00', '30.00'),
    ('BRA-SAN-01', '브라질 산투스', '28.00', '22.00'),
    ('GUA-ANT-01', '과테말라 안티구아', '42.00', '34.00'),
]
WEIGHTS = {100: D('0'), 200: D('0'), 500: D('3'), 1000: D('5')}  # weight_g → discount_rate
GRINDS = ['홀빈', '프렌치프레스', '커피 메이커', '핸드드립', '더치커피', '모카포트', '에스프레소']

# ------------------------------------------------------------------ 데모 원두 20개
# code, name, country, region, variety, process, roast, flavor, description, price, biz, status, soldout
BEANS = [
    ('D-KEN-NYR', '케냐 니에리 AA', '케냐', '니에리', 'SL28·SL34', '워시드', '라이트', '블랙커런트, 자몽, 토마토', '선명한 산미와 과즙감이 풍부한 케냐 대표 원두', '68.00', '54.00', 'SELLING', False),
    ('D-ETH-GUJ', '에티오피아 구지 내추럴', '에티오피아', '구지', 'Heirloom', '내추럴', '라이트', '블루베리, 딸기잼, 레드와인', '내추럴 가공 특유의 잘 익은 베리 향', '62.00', '50.00', 'SELLING', False),
    ('D-ETH-SID', '에티오피아 시다모 G2', '에티오피아', '시다모', 'Heirloom', '워시드', '미디엄라이트', '베르가못, 레몬, 홍차', '깔끔한 홍차 같은 여운', '45.00', '36.00', 'SELLING', False),
    ('D-COL-PBB', '콜롬비아 우일라 핑크버번', '콜롬비아', '우일라', 'Pink Bourbon', '워시드', '미디엄라이트', '리치, 장미, 꿀', '화사한 꽃향과 단맛의 희소 품종', '96.00', '78.00', 'SELLING', False),
    ('D-BRA-CER', '브라질 세하도 NY2', '브라질', '세하도 미네이루', 'Mundo Novo', '내추럴', '미디엄다크', '밀크초콜릿, 땅콩, 흑설탕', '블렌드 베이스로 좋은 고소하고 묵직한 바디', '26.00', '21.00', 'SELLING', False),
    ('D-GUA-HUE', '과테말라 우에우에테낭고', '과테말라', '우에우에테낭고', 'Caturra·Bourbon', '워시드', '미디엄', '사과, 캐러멜, 코코아', '고산지의 밝은 산미와 캐러멜 단맛', '44.00', '35.00', 'SELLING', False),
    ('D-CRI-TAR', '코스타리카 타라주 허니', '코스타리카', '타라주', 'Catuai', '허니', '미디엄', '복숭아, 메이플, 오렌지', '허니 가공으로 단맛이 길게 이어짐', '58.00', '47.00', 'SELLING', False),
    ('D-PAN-GES', '파나마 보케테 게이샤', '파나마', '보케테', 'Geisha', '워시드', '라이트', '자스민, 베르가못, 망고', '화려한 꽃향의 스페셜티 최상위 품종', '178.00', '145.00', 'SELLING', False),
    ('D-SLV-PAC', '엘살바도르 파카마라', '엘살바도르', '산타아나', 'Pacamara', '허니', '미디엄라이트', '자두, 다크체리, 시럽', '큰 생두에서 나오는 진한 과일 단맛', '72.00', '58.00', 'SELLING', False),
    ('D-HND-MAR', '온두라스 마르칼라', '온두라스', '마르칼라', 'Lempira', '워시드', '미디엄', '카카오닙, 건포도, 헤이즐넛', '부드럽고 균형 잡힌 데일리 원두', '36.00', '29.00', 'SELLING', False),
    ('D-PER-CAJ', '페루 카하마르카 유기농', '페루', '카하마르카', 'Typica·Caturra', '워시드', '미디엄', '아몬드, 황설탕, 오렌지', '유기농 인증 농장의 순한 단맛', '40.00', '32.00', 'SELLING', False),
    ('D-RWA-KIV', '르완다 키부', '르완다', '키부 호수', 'Red Bourbon', '워시드', '미디엄라이트', '크랜베리, 홍차, 라임', '호숫가 고지대의 산뜻한 산미', '55.00', '44.00', 'SELLING', False),
    ('D-BDI-KAY', '부룬디 카얀자', '부룬디', '카얀자', 'Red Bourbon', '내추럴', '미디엄라이트', '라즈베리, 히비스커스, 꿀', '소량 수입 내추럴. 다음 수확기까지 판매 중지', '59.00', '47.00', 'PAUSED', False),
    ('D-TZA-PEA', '탄자니아 킬리만자로 피베리', '탄자니아', '킬리만자로', 'Kent', '워시드', '미디엄', '블랙티, 자몽, 흑후추', '둥근 피베리 생두의 응축된 맛', '52.00', '42.00', 'SELLING', False),
    ('D-IDN-MAN', '수마트라 만델링 G1', '인도네시아', '북수마트라', 'Ateng·Typica', '웻헐링', '다크', '허브, 다크초콜릿, 삼나무', '웻헐링 특유의 묵직하고 흙내음 있는 바디', '39.00', '31.00', 'SELLING', False),
    ('D-YEM-MOC', '예멘 모카 마타리', '예멘', '바니 마타르', 'Udaini', '내추럴', '미디엄', '건자두, 향신료, 와인', '모카 커피의 원형. 현재 재고 소진', '165.00', '135.00', 'SELLING', True),
    ('D-PNG-SIG', '파푸아뉴기니 시그리', '파푸아뉴기니', '와기 밸리', 'Typica·Arusha', '워시드', '미디엄다크', '열대과일, 캐러멜, 흑설탕', '열대과일 향과 부드러운 쓴맛', '33.00', '26.00', 'SELLING', False),
    ('D-MEX-CHI', '멕시코 치아파스 디카페인', '멕시코', '치아파스', 'Bourbon', '워시드', '미디엄다크', '밀크초콜릿, 캐러멜, 견과류', '물 추출 방식 디카페인. 저녁용 블렌드에 적합', '41.00', '33.00', 'SELLING', False),
    ('D-NIC-JIN', '니카라과 히노테가', '니카라과', '히노테가', 'Caturra', '허니', '미디엄', '흑설탕, 바닐라, 오렌지', '수입 종료된 이전 시즌 원두', '37.00', '30.00', 'ENDED', False),
    ('D-COL-ANA', '콜롬비아 카우카 무산소 발효', '콜롬비아', '카우카', 'Castillo', '무산소 발효', '미디엄라이트', '시나몬, 럼, 패션프루트', '무산소 발효로 만든 강렬한 발효 향', '88.00', '71.00', 'SELLING', False),
]

# ------------------------------------------------------------------ 회원
GENERAL_NAMES = ['김민준', '이서연', '박지호', '최수아', '정도윤', '강하은', '조예준', '윤지유', '장시우', '임서윤',
                 '한주원', '오채원', '서지환', '신다은', '권현우', '황유나', '안태윤', '송하린', '전민서', '홍준서',
                 '고아린', '문성민', '양소율', '손재희', '배은호']
GENERAL_STATUS = {23: 'WITHDRAWN', 24: 'SUSPENDED', 25: 'SUSPENDED'}
BUSINESSES = [  # 대표 이름, 상호, 사업자번호, 승인 상태, 반려 사유
    ('류태현', '카페 온도', '214-86-51203', 'APPROVED', None),
    ('백승호', '브루랩 성수', '305-21-77418', 'APPROVED', None),
    ('노가은', '모닝빈 로스터스', '120-35-90164', 'PENDING', None),
    ('하준영', '달빛다방', '617-12-30589', 'PENDING', None),
    ('차윤서', '숲속커피 공방', '411-58-62037', 'REJECTED', '사업자등록증의 상호와 입력한 상호가 일치하지 않습니다.'),
]
ROADS = [('04001', '서울특별시 마포구 월드컵북로 21'), ('06236', '서울특별시 강남구 테헤란로 152'), ('03187', '서울특별시 종로구 종로 33'),
         ('04779', '서울특별시 성동구 아차산로 17'), ('13529', '경기도 성남시 분당구 판교역로 166'), ('16514', '경기도 수원시 영통구 광교중앙로 140'),
         ('48058', '부산광역시 해운대구 센텀중앙로 79'), ('41940', '대구광역시 중구 동성로 12'), ('61475', '광주광역시 동구 금남로 245'),
         ('35229', '대전광역시 서구 둔산로 100'), ('21999', '인천광역시 연수구 컨벤시아대로 165'), ('63309', '제주특별자치도 제주시 첨단로 242')]
OFFICE_ROADS = [('04524', '서울특별시 중구 세종대로 110'), ('07327', '서울특별시 영등포구 여의대로 108'), ('13494', '경기도 성남시 분당구 대왕판교로 645')]


def salted_hash(password):
    """werkzeug.security.generate_password_hash() 기본값(scrypt:32768:8:1)과 같은 형식."""
    salt = ''.join(rng.choice('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') for _ in range(16))
    n, r, p = 32768, 8, 1
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=n, r=r, p=p, maxmem=132 * n * r * p).hex()
    return f'scrypt:{n}:{r}:{p}${salt}${digest}'


members = []  # dict: login, var, name, phone, email, type, status, days, approval, addresses
for i, name in enumerate(GENERAL_NAMES, 1):
    members.append(dict(login=f'demo_user{i:02d}', var=f'@m_u{i:02d}', name=name, type='GENERAL',
                        status=GENERAL_STATUS.get(i, 'ACTIVE'), approval=None))
for i, (name, biz_name, reg_no, approval, reason) in enumerate(BUSINESSES, 1):
    members.append(dict(login=f'demo_biz{i:02d}', var=f'@m_b{i:02d}', name=name, type='BUSINESS', status='ACTIVE',
                        approval=approval, biz_name=biz_name, reg_no=reg_no, reason=reason))
by_login = {m['login']: m for m in members}
for idx, m in enumerate(members):
    m['phone'] = f'010-{rng.randint(2000, 9999)}-{rng.randint(1000, 9999)}'
    m['email'] = f"{m['login']}@example.com"
    m['days'] = rng.randint(170, 240)
    m['hash'] = salted_hash(PASSWORD)
    home_post, home_road = ROADS[idx % len(ROADS)]
    m['addresses'] = [dict(var=f"{m['var']}_a1", name='집', receiver=m['name'], phone=m['phone'], postcode=home_post,
                           road=home_road, detail=f'{rng.randint(101, 120)}동 {rng.randint(2, 25)}{rng.randint(1, 4):02d}호', default=True)]
    if m['type'] == 'BUSINESS':
        m['addresses'][0].update(name='매장', detail=f"1층 {m['biz_name']}")
    elif rng.random() < 0.4:
        post, road = rng.choice(OFFICE_ROADS)
        m['addresses'].append(dict(var=f"{m['var']}_a2", name='회사', receiver=m['name'], phone=m['phone'], postcode=post,
                                   road=road, detail=f'{rng.randint(3, 30)}층', default=False))
    for a in m['addresses']:
        a['addr'] = f"{a['road']} {a['detail']}"

# ------------------------------------------------------------------ 원두 정보 (가격 계산용)
bean_info = {}  # code → dict(var, order, name, price, biz, orderable)
for order, (code, name, price, biz) in enumerate(SEED_BEANS):
    bean_info[code] = dict(var=f'@k{order + 1:02d}', order=order, name=name, price=D(price), biz=D(biz), orderable=True)
for i, b in enumerate(BEANS):
    code, name, *_rest = b
    price, biz, status, soldout = b[9], b[10], b[11], b[12]
    bean_info[code] = dict(var=f'@k{len(SEED_BEANS) + i + 1:02d}', order=len(SEED_BEANS) + i, name=name,
                           price=D(price), biz=D(biz), orderable=status == 'SELLING' and not soldout)
SELLABLE = [c for c, b in bean_info.items() if b['orderable']]

# ------------------------------------------------------------------ 레시피 35개
# title, brew, description, author, visibility, fixed composition(optional)
RECIPES = [
    ('아침을 깨우는 케냐 블렌드', '핸드드립', '케냐의 산미에 브라질 바디를 더해 아침에 마시기 좋은 블렌드', 'demo_user01', 'PUBLIC', None),
    ('달콤한 오후 라떼 베이스', '에스프레소', '우유와 잘 어울리는 초콜릿 톤 에스프레소 블렌드', 'demo_user01', 'PUBLIC', None),
    ('혼자 마시는 실험용 블렌드', '핸드드립', '비율을 조정 중인 개인 블렌드', 'demo_user01', 'PRIVATE', None),
    ('게이샤 한 스푼', '핸드드립', '게이샤를 소량 섞어 꽃향을 살린 블렌드', 'demo_user02', 'PUBLIC', None),
    ('예멘 모카 클래식', '프렌치프레스', '모카 마타리의 향신료 향을 살린 클래식 블렌드', 'demo_user02', 'PUBLIC', [('D-YEM-MOC', 40), ('D-BRA-CER', 35), ('D-IDN-MAN', 25)]),
    ('카페 하우스 에스프레소', '에스프레소', '매장에서 쓰는 균형형 에스프레소 블렌드', 'demo_biz01', 'PUBLIC', None),
    ('콜드브루 전용 다크 블렌드', '더치커피', '오래 추출해도 쓴맛이 튀지 않는 콜드브루용 배합', 'demo_biz01', 'PUBLIC', None),
    ('성수 시그니처 필터', '핸드드립', '브루랩 성수의 필터 커피 시그니처', 'demo_biz02', 'PUBLIC', None),
    ('부룬디 베리 블렌드', '핸드드립', '부룬디 내추럴의 베리 향을 중심으로 한 블렌드', 'demo_user03', 'PUBLIC', [('D-BDI-KAY', 50), ('D-ETH-GUJ', 30), ('D-CRI-TAR', 20)]),
    ('모카포트용 진한 블렌드', '모카포트', '모카포트에서 크레마가 잘 나오는 진한 배합', 'demo_user04', 'PUBLIC', None),
    ('디카페인 나이트캡', '프렌치프레스', '저녁에도 부담 없는 디카페인 중심 블렌드', 'demo_user04', 'PUBLIC', None),
    ('지난 시즌 히노테가 블렌드', '핸드드립', '단종된 히노테가 원두로 만들었던 개인 기록용 블렌드', 'demo_user05', 'PRIVATE', [('D-NIC-JIN', 60), ('D-COL-PBB', 40)]),
    ('과일 폭탄 내추럴', '핸드드립', '내추럴 가공 원두만 모은 과일향 블렌드', 'demo_user06', 'PUBLIC', None),
    ('주말 브런치 블렌드', '커피 메이커', '커피 메이커로 넉넉히 내려 마시는 부드러운 블렌드', 'demo_user07', 'PUBLIC', None),
    ('남미 3국 블렌드', '핸드드립', '콜롬비아·브라질·페루를 섞은 고소한 데일리 블렌드', 'demo_user08', 'PUBLIC', None),
    ('아프리카 산미 트리오', '핸드드립', '케냐·에티오피아·르완다의 산미를 겹친 블렌드', 'demo_user09', 'PUBLIC', None),
    ('홈카페 플랫화이트', '에스프레소', '우유 거품과 잘 어울리는 캐러멜 톤 블렌드', 'demo_user10', 'PUBLIC', None),
    ('스모키 만델링 블렌드', '프렌치프레스', '만델링의 묵직함을 살린 다크 블렌드', 'demo_user11', 'PUBLIC', None),
    ('외부 쇼핑몰 할인 링크 모음', '핸드드립', '레시피와 관계없는 광고성 게시물', 'demo_user12', 'BLOCKED', None),
    ('시험 기간 생존 블렌드', '모카포트', '카페인이 필요한 날을 위한 진한 블렌드', 'demo_user13', 'PUBLIC', None),
    ('무산소 발효 탐험', '핸드드립', '무산소 발효 원두의 독특한 향을 즐기는 블렌드', 'demo_user14', 'PUBLIC', None),
    ('엄마가 좋아하는 부드러운 커피', '커피 메이커', '산미를 줄이고 고소함을 살린 블렌드', 'demo_user15', 'PUBLIC', None),
    ('여름 아이스 드립', '핸드드립', '얼음 위에 내려도 향이 살아 있는 밝은 블렌드', 'demo_user16', 'PUBLIC', None),
    ('도배 테스트 레시피', '에스프레소', '같은 내용을 반복 등록한 게시물', 'demo_user17', 'BLOCKED', None),
    ('파카마라 허니 블렌드', '핸드드립', '허니 가공 원두 두 종의 단맛을 겹친 블렌드', 'demo_user18', 'PUBLIC', None),
    ('출근길 텀블러 블렌드', '프렌치프레스', '식어도 맛이 무너지지 않는 균형형 블렌드', 'demo_user19', 'PUBLIC', None),
    ('비속어 포함 게시물', '핸드드립', '운영 정책 위반으로 차단된 게시물', 'demo_user20', 'BLOCKED', None),
    ('캠핑 프렌치프레스', '프렌치프레스', '야외에서 굵게 갈아 우려내기 좋은 블렌드', 'demo_user21', 'PUBLIC', None),
    ('비 오는 날 다크 로스트', '모카포트', '쌉싸름한 초콜릿 향의 다크 블렌드', 'demo_user22', 'PUBLIC', None),
    ('탈퇴 전 마지막 블렌드', '핸드드립', '탈퇴 처리로 비공개 전환된 레시피', 'demo_user23', 'PRIVATE', None),
    ('달빛다방 밤샘 블렌드', '더치커피', '밤 영업용 더치커피 배합', 'demo_biz04', 'PUBLIC', None),
    ('숲속 공방 하우스 블렌드', '핸드드립', '공방에서 손님에게 내는 기본 블렌드', 'demo_biz05', 'PUBLIC', None),
    ('모닝빈 테스트 블렌드', '에스프레소', '입점 승인 대기 중에 만든 테스트 배합', 'demo_biz03', 'PRIVATE', None),
    ('중남미 허니 투어', '핸드드립', '코스타리카와 엘살바도르 허니 원두 블렌드', 'demo_user06', 'PUBLIC', None),
    ('에티오피아 더블', '핸드드립', '워시드와 내추럴 에티오피아를 섞은 블렌드', 'demo_user09', 'PUBLIC', None),
]


def random_ratios(k):
    parts = [10] * k
    for _ in range((100 - 10 * k) // 5):
        parts[rng.randrange(k)] += 5
    return parts


recipes = []
for i, (title, brew, desc, author, visibility, fixed) in enumerate(RECIPES, 1):
    if fixed:
        comp = fixed
    else:
        k = rng.choice([2, 2, 3, 3, 3, 4])
        comp = list(zip(rng.sample(SELLABLE, k), random_ratios(k)))
    comp = sorted(((code, D(ratio)) for code, ratio in comp), key=lambda c: bean_info[c[0]]['order'])
    recipes.append(dict(var=f'@r{i:02d}', title=title, brew=brew, desc=desc, author=author, visibility=visibility,
                        comp=comp, days=rng.randint(100, 160),
                        orderable=all(bean_info[c]['orderable'] for c, _ in comp)))

# ------------------------------------------------------------------ 좋아요 150개 + 조회수
public = [r for r in recipes if r['visibility'] == 'PUBLIC']
weights = {id(r): 1 / (rank ** 0.9) for rank, r in enumerate(rng.sample(public, len(public)), 1)}
likes = set()
while len(likes) < 150:
    r = rng.choices(public, weights=[weights[id(x)] for x in public])[0]
    m = rng.choice(members)
    if m['login'] != r['author']:
        likes.add((m['login'], recipes.index(r)))
like_rows = [(login, ri, rng.randint(0, recipes[ri]['days'] - 1)) for login, ri in sorted(likes)]  # set 순서는 실행마다 다르므로 정렬 후 사용
like_count = {i: 0 for i in range(len(recipes))}
for _, ri in likes:
    like_count[ri] += 1
top = max(weights.values())
for i, r in enumerate(recipes):
    if r['visibility'] == 'PUBLIC':
        r['views'] = min(2000, int(weights[id(r)] / top * 1500) + like_count[i] * rng.randint(6, 12) + rng.randint(5, 60))
    else:
        r['views'] = rng.randint(0, 40)


# ------------------------------------------------------------------ 주문 100건 (pricing.quote 재현)
def quote(recipe, weight_g, wholesale):
    per_g = D('0')
    composition = []
    for code, ratio in recipe['comp']:
        b = bean_info[code]
        price = b['biz'] if wholesale else b['price']
        per_g += ratio / 100 * price
        composition.append((code, b['name'], ratio, price))
    unit = (D(weight_g) * per_g * (1 - WEIGHTS[weight_g] / 100)).quantize(D('.01'), rounding=ROUND_HALF_UP)
    return unit, composition


STATUS_DAYS = [('DELIVERED', 55, 7, 90), ('SHIPPING', 12, 2, 7), ('PREPARING', 10, 1, 4), ('ORDERED', 13, 0, 2), ('CANCELED', 10, 0, 90)]
MEMOS = [None, None, None, '문 앞에 놓아 주세요', '경비실에 맡겨 주세요', '배송 전 연락 부탁드립니다', '부재 시 택배함에 넣어 주세요']
statuses = [(s, lo, hi) for s, n, lo, hi in STATUS_DAYS for _ in range(n)]
rng.shuffle(statuses)
buyers = ['demo_user01'] * 6 + ['demo_biz01'] * 5 + ['demo_biz02'] * 5
buyers += [rng.choice([m['login'] for m in members]) for _ in range(100 - len(buyers))]
rng.shuffle(buyers)
order_nos, orders = set(), []
for (status, lo, hi), login in zip(statuses, buyers):
    m = by_login[login]
    wholesale = m['approval'] == 'APPROVED'
    candidates = [r for r in recipes if r['orderable'] and (r['visibility'] == 'PUBLIC' or r['author'] == login)]
    weight_pool = [500, 1000, 1000] if wholesale else [100, 200, 200, 200, 500]
    lines, seen = [], set()
    for _ in range(rng.choice([1, 1, 2, 2, 3])):
        r, w = rng.choice(candidates), rng.choice(weight_pool)
        if (r['var'], w) in seen:
            continue
        seen.add((r['var'], w))
        unit, comp = quote(r, w, wholesale)
        lines.append(dict(recipe=r, weight=w, grind=rng.choice(GRINDS), qty=rng.choice([1, 1, 2, 2, 3]), unit=unit, comp=comp))
    while True:
        order_no = 'LKL' + f'{rng.getrandbits(104):026X}'
        if order_no not in order_nos:
            order_nos.add(order_no)
            break
    orders.append(dict(member=m, status=status, minutes=rng.randint(lo, hi) * 1440 + rng.randint(0, 1439) if hi else rng.randint(30, 1439),
                       address=rng.choice(m['addresses']), pay=rng.choice(['CARD', 'CARD', 'CARD', 'BANK_TRANSFER', 'CASH']),
                       memo=rng.choice(MEMOS), key=str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                       order_no=order_no, lines=lines, total=sum(l['unit'] * l['qty'] for l in lines)))
orders.sort(key=lambda o: -o['minutes'])

# ------------------------------------------------------------------ 장바구니 (시연용)
CART = [  # login, recipe index(1-based), weight, grind, qty
    ('demo_user01', 1, 200, '핸드드립', 1),
    ('demo_user01', 16, 500, '홀빈', 1),
    ('demo_biz01', 6, 1000, '에스프레소', 2),
    ('demo_user02', 5, 200, '프렌치프레스', 1),   # 품절 원두 포함 → '구매 불가' 시연
]


# ------------------------------------------------------------------ 생성 전 자체 검사
def check():
    assert len(BEANS) == 20 and len({b[0] for b in BEANS}) == 20
    assert len(recipes) == 35 and len(likes) == 150 and len(orders) == 100
    for b in BEANS:
        assert len(b[0]) <= 20 and len(b[1]) <= 50 and D(b[10]) <= D(b[9])
    for m in members:
        assert len(m['login']) <= 20 and len(m['name']) <= 20 and len(m['email']) <= 50
        assert sum(a['default'] for a in m['addresses']) == 1
        assert all(len(a['addr']) <= 255 and len(a['name']) <= 20 for a in m['addresses'])
    assert len({m['email'] for m in members}) == len(members)
    for r in recipes:
        assert len(r['title']) <= 100 and 2 <= len(r['comp']) <= 4
        assert sum(ratio for _, ratio in r['comp']) == 100 and len({c for c, _ in r['comp']}) == len(r['comp'])
        assert all(0 < ratio <= 100 for _, ratio in r['comp'])
    assert all(recipes[ri]['visibility'] == 'PUBLIC' for _, ri in likes)
    counts = {}
    for o in orders:
        counts[o['status']] = counts.get(o['status'], 0) + 1
        assert o['lines'] and o['minutes'] <= 90 * 1440 + 1439
        assert all(l['unit'] <= D('99999999.99') and l['qty'] > 0 for l in o['lines'])
        assert o['total'] <= D('9999999999.99')
        assert o['memo'] is None or not any(ch in o['memo'] for ch in '"\\')
    assert counts['DELIVERED'] >= 50
    assert len({(o['member']['login'], o['key']) for o in orders}) == 100
    assert len({(login, ri, w) for login, ri, w, _, _ in CART}) == len(CART)
    return counts


# ------------------------------------------------------------------ SQL 출력
def q(value):
    if value is None:
        return 'NULL'
    if isinstance(value, bool):
        return 'TRUE' if value else 'FALSE'
    if isinstance(value, (int, Decimal)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def ago(days=0, minutes=0):
    return f'NOW() - INTERVAL {days} DAY' if not minutes else f'NOW() - INTERVAL {minutes} MINUTE'


def build():
    out = []
    w = out.append
    w('-- 발표 시연용 데모 데이터. db/demo/generate_demo.py 가 생성한 파일이므로 직접 수정하지 마세요.')
    w('-- 적재: .\\scripts\\load-demo.ps1   (다시 실행하면 기존 데모 데이터를 지우고 새로 넣습니다)')
    w(f'-- 데모 계정 비밀번호: {PASSWORD}')
    w('SET NAMES utf8mb4;')
    w("SET time_zone = '+09:00';")
    w('START TRANSACTION;')
    w('')
    w('-- 0. 가드: 기존 시드 원두 가격과 무게/분쇄도 옵션이 바뀌었으면 주문 스냅샷이 맞지 않으므로 중단한다.')
    w('CREATE TEMPORARY TABLE demo_guard (ok TINYINT NOT NULL, CONSTRAINT demo_requires_seed_prices_and_options CHECK (ok = 1));')
    seed_tuples = ','.join(f"('{c}',{p},{b})" for c, _, p, b in SEED_BEANS)
    weight_tuples = ','.join(f'({g},{d})' for g, d in WEIGHTS.items())
    grind_names = ','.join(q(g) for g in GRINDS)
    w('INSERT INTO demo_guard (ok) SELECT (')
    w(f'  (SELECT COUNT(*) FROM Bean WHERE (bean_code,price_per_g,biz_price_per_g) IN ({seed_tuples})) = {len(SEED_BEANS)}')
    w(f'  AND (SELECT COUNT(*) FROM WeightOption WHERE is_active AND (weight_g,discount_rate) IN ({weight_tuples})) = {len(WEIGHTS)}')
    w(f'  AND (SELECT COUNT(*) FROM GrindOption WHERE is_active AND name IN ({grind_names})) = {len(GRINDS)});')
    w('DROP TEMPORARY TABLE demo_guard;')
    w('')
    w("-- 1. 기존 데모 데이터 정리 (login_id 'demo_' / bean_code 'D-' 로 구분). FK 순서대로 삭제한다.")
    w("DELETE o FROM Orders o JOIN Member m ON m.id = o.member_id WHERE m.login_id LIKE 'demo\\_%';")
    w("DELETE r FROM Recipe r JOIN Member m ON m.id = r.member_id WHERE m.login_id LIKE 'demo\\_%';")
    w("DELETE FROM Member WHERE login_id LIKE 'demo\\_%';")
    w("DELETE FROM Bean WHERE bean_code LIKE 'D-%';")
    w('')
    w('-- 2. 옵션 ID')
    for g in WEIGHTS:
        w(f'SET @w{g} = (SELECT id FROM WeightOption WHERE weight_g = {g});')
    for i, g in enumerate(GRINDS, 1):
        w(f'SET @g{i} = (SELECT id FROM GrindOption WHERE name = {q(g)});')
    grind_var = {g: f'@g{i}' for i, g in enumerate(GRINDS, 1)}
    w('')
    w('-- 3. 원두 20개')
    w('INSERT INTO Bean (bean_code,name,country,region,variety,process,roast_level,flavor_note,description,price_per_g,biz_price_per_g,status,is_soldout,created_at) VALUES')
    w(',\n'.join('  (' + ','.join(q(v) for v in b[:9]) + f',{b[9]},{b[10]},{q(b[11])},{q(b[12])},{ago(rng_days)})'
                 for b, rng_days in zip(BEANS, [200 - i * 3 for i in range(len(BEANS))])) + ';')
    for code, b in bean_info.items():
        w(f"SET {b['var']} = (SELECT id FROM Bean WHERE bean_code = {q(code)});")
    w('')
    w('-- 4. 회원 30명 (일반 25, 사업자 5)')
    w('INSERT INTO Member (login_id,password_hash,name,phone,email,member_type,status,created_at) VALUES')
    w(',\n'.join(f"  ({q(m['login'])},{q(m['hash'])},{q(m['name'])},{q(m['phone'])},{q(m['email'])},{q(m['type'])},{q(m['status'])},{ago(m['days'])})"
                 for m in members) + ';')
    for m in members:
        w(f"SET {m['var']} = (SELECT id FROM Member WHERE login_id = {q(m['login'])});")
    w('INSERT INTO BusinessMember (id,biz_reg_no,biz_name,ceo_name,approval_status,applied_at,processed_at,reject_reason) VALUES')
    w(',\n'.join(f"  ({m['var']},{q(m['reg_no'])},{q(m['biz_name'])},{q(m['name'])},{q(m['approval'])},{ago(m['days'])},"
                 f"{'NULL' if m['approval'] == 'PENDING' else ago(m['days'] - 2)},{q(m['reason'])})"
                 for m in members if m['type'] == 'BUSINESS') + ';')
    w('')
    w('-- 5. 배송지 (회원마다 기본 배송지 1개)')
    for m in members:
        for a in m['addresses']:
            w(f"INSERT INTO Address (member_id,name,receiver,phone,postcode,road_address,detail_address,addr,is_default) VALUES "
              f"({m['var']},{q(a['name'])},{q(a['receiver'])},{q(a['phone'])},{q(a['postcode'])},{q(a['road'])},{q(a['detail'])},{q(a['addr'])},{q(a['default'])});")
            w(f"SET {a['var']} = LAST_INSERT_ID();")
    w('')
    w('-- 6. 레시피 35개 (PUBLIC 28 / PRIVATE 4 / BLOCKED 3)')
    for r in recipes:
        author = by_login[r['author']]
        w(f"INSERT INTO Recipe (member_id,title,description,brew_method,visibility,view_count,created_at) VALUES "
          f"({author['var']},{q(r['title'])},{q(r['desc'])},{q(r['brew'])},{q(r['visibility'])},{r['views']},{ago(r['days'])});")
        w(f"SET {r['var']} = LAST_INSERT_ID();")
        w('INSERT INTO RecipeComposition (recipe_id,bean_id,ratio) VALUES '
          + ','.join(f"({r['var']},{bean_info[c]['var']},{ratio:.2f})" for c, ratio in r['comp']) + ';')
    w('')
    w('-- 7. 좋아요 150개 (공개 레시피만)')
    w('INSERT INTO RecipeLike (member_id,recipe_id,liked_at) VALUES')
    w(',\n'.join(f"  ({by_login[login]['var']},{recipes[ri]['var']},{ago(days)})" for login, ri, days in like_rows) + ';')
    w('')
    w('-- 8. 주문 100건. 스냅샷은 pricing.quote()와 같은 계산식, request_hash는 orders.py와 같은 요청 본문 SHA-256')
    for o in orders:
        m, a = o['member'], o['address']
        memo_json = 'null' if o['memo'] is None else f'"{o["memo"]}"'
        body = f"CONCAT('{{\"address_id\": ', {a['var']}, ', \"pay_method\": \"{o['pay']}\", \"ship_memo\": {memo_json}}}')"
        w(f"INSERT INTO Orders (member_id,order_no,receiver,receiver_phone,postcode,ship_addr,ship_memo,pay_method,order_status,total_amount,ordered_at,idempotency_key,request_hash) VALUES "
          f"({m['var']},{q(o['order_no'])},{q(a['receiver'])},{q(a['phone'])},{q(a['postcode'])},{q(a['addr'])},{q(o['memo'])},{q(o['pay'])},"
          f"{q(o['status'])},{o['total']},{ago(minutes=o['minutes'])},{q(o['key'])},SHA2({body},256));")
        w('SET @o = LAST_INSERT_ID();')
        rows = []
        for l in o['lines']:
            comp = 'JSON_ARRAY(' + ','.join(
                f"JSON_OBJECT('bean_id',{bean_info[c]['var']},'name',{q(name)},'ratio','{ratio:.2f}','price_per_g','{price:.2f}')"
                for c, name, ratio, price in l['comp']) + ')'
            rows.append(f"(@o,{l['recipe']['var']},{q(l['recipe']['title'])},{l['weight']},{q(l['grind'])},{l['qty']},{comp},{l['unit']})")
        w('INSERT INTO OrderDetail (order_id,recipe_id,recipe_title,weight_g,grind_name,quantity,recipe_composition,unit_price) VALUES ' + ','.join(rows) + ';')
    w('')
    w('-- 9. 장바구니 (시연용)')
    w('INSERT INTO Cart (member_id,recipe_id,weight_id,grind_id,quantity) VALUES')
    w(',\n'.join(f"  ({by_login[login]['var']},{recipes[ri - 1]['var']},@w{wg},{grind_var[g]},{qty})" for login, ri, wg, g, qty in CART) + ';')
    w('')
    w('COMMIT;')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    counts = check()
    sql = build()
    OUT.write_text(sql, encoding='utf-8', newline='\n')
    print(f'wrote {OUT.name}: beans 20, members {len(members)}, recipes {len(recipes)}, likes {len(likes)}, '
          f'orders {len(orders)} {counts}, order lines {sum(len(o["lines"]) for o in orders)}')

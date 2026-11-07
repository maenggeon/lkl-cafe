SET NAMES utf8mb4;

INSERT INTO WeightOption (weight_g, label, discount_rate) VALUES
  (200,  '200g',  0),
  (500,  '500g',  3),
  (1000, '1kg',  5),
  (100,  '100g',  0);

INSERT INTO GrindOption (name, display_order) VALUES
  ('홀빈', 1), ('프렌치프레스', 2), ('커피 메이커', 3), ('핸드드립', 4), ('더치커피', 5), ('모카포트', 6), ('에스프레소', 7);

INSERT INTO Bean (bean_code, name, country, region, variety, process, roast_level, flavor_note, description, price_per_g, biz_price_per_g) VALUES
  ('ETH-YRG-01', '에티오피아 예가체프', '에티오피아', '예가체프', 'Heirloom', '워시드', '라이트', '재스민, 레몬, 복숭아', '화사한 산미와 꽃향', 55.00, 45.00),
  ('COL-HUI-01', '콜롬비아 수프리모', '콜롬비아', '우일라', 'Caturra', '워시드', '미디엄', '카라멜, 견과류, 오렌지', '균형 잡힌 단맛', 38.00, 30.00),
  ('BRA-SAN-01', '브라질 산투스', '브라질', '미나스제라이스', 'Bourbon', '내추럴', '미디엄다크', '초콜릿, 아몬드', '묵직한 바디', 28.00, 22.00),
  ('GUA-ANT-01', '과테말라 안티구아', '과테말라', '안티구아', 'Bourbon', '워시드', '미디엄', '다크초콜릿, 스파이스', '진한 단맛과 은은한 산미', 42.00, 34.00);

-- 관리자 계정 (로그인: admin / admin1234!)  ※ 개발용. 배포 전 반드시 변경
INSERT INTO Member (login_id, password_hash, name, phone, email, member_type)
VALUES ('admin',
        'scrypt:32768:8:1$fBxiVX07zyzh2QdG$efddd859535c5a023661f089c2d3b5e9f59a26ee271dd98a450378726a5d2695a35cd67338a5bbb7aca2be3893dbe20770e5b721980ca472737753ec7fd77a8a',
        '관리자', '010-0000-0000', 'admin@roastery.local', 'ADMIN');

-- 샘플 레시피
INSERT INTO Recipe (member_id, title, description, brew_method)
VALUES (1, '아침용 하우스 블렌드', '산미와 단맛의 균형을 맞춘 기본 블렌드', '핸드드립');
INSERT INTO RecipeComposition (recipe_id, bean_id, ratio) VALUES
  (1, 1, 40.00), (1, 2, 60.00);

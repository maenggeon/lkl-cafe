-- 데모 데이터 검증. 모든 행의 결과가 OK여야 합니다.
-- 실행: .\scripts\load-demo.ps1 -VerifyOnly
SET NAMES utf8mb4;
SET time_zone = '+09:00';

WITH
demo_members AS (SELECT m.*, bm.approval_status FROM Member m LEFT JOIN BusinessMember bm ON bm.id = m.id WHERE m.login_id LIKE 'demo\_%'),
demo_recipes AS (SELECT r.* FROM Recipe r JOIN demo_members m ON m.id = r.member_id),
demo_orders  AS (SELECT o.*, m.approval_status FROM Orders o JOIN demo_members m ON m.id = o.member_id),
line_beans   AS (  -- JSON_TABLE은 CTE 컬럼을 인자로 받지 못하므로 원본 테이블에서 직접 펼친다
  SELECT od.id AS line_id, od.unit_price, od.weight_g, w.discount_rate, jt.ratio, jt.snap_price,
         IF(bm.approval_status = 'APPROVED', b.biz_price_per_g, b.price_per_g) AS cur_price
  FROM OrderDetail od
  JOIN Orders o ON o.id = od.order_id
  JOIN Member m ON m.id = o.member_id AND m.login_id LIKE 'demo\_%'
  LEFT JOIN BusinessMember bm ON bm.id = m.id
  JOIN WeightOption w ON w.weight_g = od.weight_g
  JOIN JSON_TABLE(od.recipe_composition, '$[*]' COLUMNS (
         bean_id INT PATH '$.bean_id', ratio DECIMAL(5,2) PATH '$.ratio', snap_price DECIMAL(10,2) PATH '$.price_per_g')) jt ON TRUE
  LEFT JOIN Bean b ON b.id = jt.bean_id
),
checks (seq, item, expected, actual) AS (
            SELECT  1, '데모 원두',                        '20',   (SELECT COUNT(*) FROM Bean WHERE bean_code LIKE 'D-%')
  UNION ALL SELECT  2, '일반 회원',                        '25',   (SELECT COUNT(*) FROM demo_members WHERE member_type = 'GENERAL')
  UNION ALL SELECT  3, '사업자 회원',                      '5',    (SELECT COUNT(*) FROM demo_members WHERE member_type = 'BUSINESS' AND approval_status IS NOT NULL)
  UNION ALL SELECT  4, '레시피',                           '35',   (SELECT COUNT(*) FROM demo_recipes)
  UNION ALL SELECT  5, '공개 레시피',                      '28',   (SELECT COUNT(*) FROM demo_recipes WHERE visibility = 'PUBLIC')
  UNION ALL SELECT  6, '좋아요 (데모 회원이 누른 것)',      '150',  (SELECT COUNT(*) FROM RecipeLike l JOIN demo_members m ON m.id = l.member_id)
  UNION ALL SELECT  7, '주문',                             '100',  (SELECT COUNT(*) FROM demo_orders)
  UNION ALL SELECT  8, '배송완료 주문 (50건 이상)',         '>=50', (SELECT COUNT(*) FROM demo_orders WHERE order_status = 'DELIVERED')
  UNION ALL SELECT  9, '90일보다 오래된 주문',              '0',    (SELECT COUNT(*) FROM demo_orders WHERE ordered_at < NOW() - INTERVAL 91 DAY)
  UNION ALL SELECT 10, '배합 합계 100% 아님 / 원두 2~4종 아님', '0', (SELECT COUNT(*) FROM (SELECT rc.recipe_id FROM RecipeComposition rc JOIN demo_recipes r ON r.id = rc.recipe_id
                                                                          GROUP BY rc.recipe_id HAVING SUM(rc.ratio) <> 100 OR COUNT(*) NOT BETWEEN 2 AND 4) x)
  UNION ALL SELECT 11, '비공개·차단 레시피의 좋아요',        '0',    (SELECT COUNT(*) FROM RecipeLike l JOIN demo_recipes r ON r.id = l.recipe_id WHERE r.visibility <> 'PUBLIC')
  UNION ALL SELECT 12, '기본 배송지가 정확히 1개가 아닌 회원', '0',   (SELECT COUNT(*) FROM demo_members m WHERE (SELECT COUNT(*) FROM Address a WHERE a.member_id = m.id AND a.is_default) <> 1)
  UNION ALL SELECT 13, '상품이 없는 주문',                  '0',    (SELECT COUNT(*) FROM demo_orders o WHERE NOT EXISTS (SELECT 1 FROM OrderDetail od WHERE od.order_id = o.id))
  UNION ALL SELECT 14, '총액 ≠ Σ(단가×수량)',               '0',    (SELECT COUNT(*) FROM demo_orders o WHERE o.total_amount <> (SELECT SUM(od.unit_price * od.quantity) FROM OrderDetail od WHERE od.order_id = o.id))
  UNION ALL SELECT 15, '스냅샷 g당 단가 ≠ 현재 적용 단가',    '0',    (SELECT COUNT(*) FROM line_beans WHERE cur_price IS NULL OR snap_price <> cur_price)
  UNION ALL SELECT 16, '단가 ≠ pricing.quote() 재계산',      '0',    (SELECT COUNT(*) FROM (SELECT line_id, unit_price,
                                                                          ROUND(weight_g * SUM(ratio / 100 * cur_price) * (1 - discount_rate / 100), 2) AS expected
                                                                          FROM line_beans GROUP BY line_id, unit_price, weight_g, discount_rate) x WHERE unit_price <> expected)
  UNION ALL SELECT 17, '멱등 키·요청 해시 누락 또는 형식 오류', '0',  (SELECT COUNT(*) FROM demo_orders WHERE idempotency_key IS NULL OR request_hash IS NULL
                                                                          OR request_hash NOT REGEXP '^[0-9a-f]{64}$' OR idempotency_key NOT REGEXP '^[!-~]{1,64}$')
)
SELECT seq AS `#`, item AS `항목`, expected AS `기대`, actual AS `실제`,
       IF(IF(expected = '>=50', actual >= 50, actual = CAST(expected AS UNSIGNED)), 'OK', 'FAIL') AS `결과`
FROM checks ORDER BY seq;

-- 민감 컬럼을 포함하지 않는 NL2SQL 전용 뷰. 원본 테이블 권한은 부여하지 않는다.
CREATE SQL SECURITY DEFINER VIEW public_beans AS
SELECT id,name,country,region,variety,process,roast_level,flavor_note,price_per_g,is_soldout,status
FROM Bean WHERE status <> 'ENDED';
CREATE SQL SECURITY DEFINER VIEW public_recipes AS
SELECT r.id,r.title,r.description,r.brew_method,r.view_count,r.created_at,
(SELECT COUNT(*) FROM RecipeLike l WHERE l.recipe_id=r.id) AS like_count,
10*(SELECT COUNT(*) FROM RecipeLike l WHERE l.recipe_id=r.id)+r.view_count AS popularity_score
FROM Recipe r WHERE r.visibility='PUBLIC';
CREATE SQL SECURITY DEFINER VIEW public_compositions AS
SELECT rc.recipe_id,rc.bean_id,rc.ratio FROM RecipeComposition rc
JOIN Recipe r ON r.id=rc.recipe_id WHERE r.visibility='PUBLIC';
CREATE SQL SECURITY DEFINER VIEW report_orders AS
SELECT id,order_status,total_amount,ordered_at FROM Orders;
CREATE SQL SECURITY DEFINER VIEW report_order_beans AS
SELECT o.id AS order_id,o.ordered_at,o.order_status,jt.bean_id,jt.name,
od.weight_g*od.quantity*jt.ratio/100 AS sold_weight_g
FROM Orders o JOIN OrderDetail od ON od.order_id=o.id
JOIN JSON_TABLE(od.recipe_composition,'$[*]' COLUMNS (
bean_id INT PATH '$.bean_id',name VARCHAR(50) PATH '$.name',ratio DECIMAL(5,2) PATH '$.ratio'
)) AS jt ON TRUE;

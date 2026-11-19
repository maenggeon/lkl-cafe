-- 데모 데이터만 삭제한다. 실행: .\scripts\load-demo.ps1 -Remove
-- demo_data.sql 의 "1. 기존 데모 데이터 정리"와 같은 순서(FK 순서)로 지운다.
SET NAMES utf8mb4;
START TRANSACTION;
DELETE o FROM Orders o JOIN Member m ON m.id = o.member_id WHERE m.login_id LIKE 'demo\_%';   -- OrderDetail CASCADE
DELETE r FROM Recipe r JOIN Member m ON m.id = r.member_id WHERE m.login_id LIKE 'demo\_%';   -- 배합·좋아요·장바구니 CASCADE
DELETE FROM Member WHERE login_id LIKE 'demo\_%';                                             -- 사업자·배송지·좋아요·장바구니 CASCADE
DELETE FROM Bean WHERE bean_code LIKE 'D-%';
COMMIT;
SELECT (SELECT COUNT(*) FROM Member WHERE login_id LIKE 'demo\_%') AS `남은 데모 회원`,
       (SELECT COUNT(*) FROM Bean WHERE bean_code LIKE 'D-%') AS `남은 데모 원두`;

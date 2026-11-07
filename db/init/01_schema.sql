-- 로스터리 원두 주문 / 블렌딩 레시피 공유 플랫폼 : 물리 스키마 (MySQL 8.0)
-- MySQL 컨테이너의 빈 데이터 볼륨에서 최초 기동 시 실행한다.
SET NAMES utf8mb4;

-- ---------------------------------------------------------------- 회원
CREATE TABLE Member (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  login_id      VARCHAR(20)  NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  name          VARCHAR(20)  NOT NULL,
  phone         VARCHAR(20)  NOT NULL,
  email         VARCHAR(50)  NOT NULL UNIQUE,
  member_type   VARCHAR(20)  NOT NULL DEFAULT 'GENERAL',   -- GENERAL / BUSINESS / ADMIN
  status        VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE',    -- ACTIVE / DORMANT / WITHDRAWN / SUSPENDED
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT ck_member_type   CHECK (member_type IN ('GENERAL','BUSINESS','ADMIN')),
  CONSTRAINT ck_member_status CHECK (status IN ('ACTIVE','DORMANT','WITHDRAWN','SUSPENDED'))
);

CREATE TABLE BusinessMember (
  id              INT PRIMARY KEY,                          -- Member.id 와 1:1 (PK 이자 FK)
  biz_reg_no      VARCHAR(20)  NOT NULL UNIQUE,
  biz_name        VARCHAR(100) NOT NULL,
  ceo_name        VARCHAR(50)  NOT NULL,
  approval_status VARCHAR(10)  NOT NULL DEFAULT 'PENDING', -- PENDING / APPROVED / REJECTED
  applied_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  processed_at    DATETIME     NULL,
  reject_reason   VARCHAR(255) NULL,
  CONSTRAINT ck_biz_approval CHECK (approval_status IN ('PENDING','APPROVED','REJECTED')),
  CONSTRAINT fk_biz_member FOREIGN KEY (id) REFERENCES Member(id) ON DELETE CASCADE
);

CREATE TABLE Address (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  member_id      INT          NOT NULL,
  name           VARCHAR(20)  NOT NULL,                     -- 배송지 별칭
  receiver       VARCHAR(20)  NOT NULL,
  phone          VARCHAR(20)  NOT NULL,
  postcode       VARCHAR(10)  NOT NULL,
  road_address   VARCHAR(255) NOT NULL,
  jibun_address  VARCHAR(255) NULL,
  detail_address VARCHAR(255) NULL,
  extra_address  VARCHAR(100) NULL,
  addr           VARCHAR(255) NOT NULL,                     -- 도로명+상세 합친 파생 컬럼(의도적 중복)
  is_default     BOOLEAN      NOT NULL DEFAULT FALSE,
  default_member_id INT GENERATED ALWAYS AS (CASE WHEN is_default THEN member_id ELSE NULL END) VIRTUAL,
  CONSTRAINT uq_address_default UNIQUE (default_member_id),
  CONSTRAINT fk_addr_member FOREIGN KEY (member_id) REFERENCES Member(id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------- 상품
CREATE TABLE Bean (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  bean_code      VARCHAR(20)  UNIQUE,
  name           VARCHAR(50)  NOT NULL,
  country        VARCHAR(30)  NULL,
  region         VARCHAR(50)  NULL,
  variety        VARCHAR(30)  NULL,
  process        VARCHAR(30)  NULL,
  roast_level    VARCHAR(30)  NULL,
  flavor_note    VARCHAR(255) NULL,
  description    TEXT         NULL,
  image_url      VARCHAR(500) NULL,
  price_per_g    DECIMAL(10,2) NOT NULL,                    -- 일반가 (g당)
  biz_price_per_g DECIMAL(10,2) NOT NULL,                   -- 사업자가 (g당)
  is_soldout     BOOLEAN      NOT NULL DEFAULT FALSE,
  status         VARCHAR(10)  NOT NULL DEFAULT 'SELLING',   -- SELLING / PAUSED / ENDED
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT ck_bean_status CHECK (status IN ('SELLING','PAUSED','ENDED')),
  CONSTRAINT ck_bean_price  CHECK (price_per_g >= 0 AND biz_price_per_g >= 0),
  INDEX idx_bean_filters (status, country, roast_level, price_per_g)
);

-- ---------------------------------------------------------------- 레시피
CREATE TABLE Recipe (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  member_id   INT          NOT NULL,
  title       VARCHAR(100) NOT NULL,
  description TEXT         NULL,
  brew_method VARCHAR(50)  NULL,
  visibility  VARCHAR(10)  NOT NULL DEFAULT 'PUBLIC',       -- PUBLIC / PRIVATE / BLOCKED
  view_count  INT          NOT NULL DEFAULT 0,
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT ck_recipe_views CHECK (view_count >= 0),
  CONSTRAINT ck_recipe_visibility CHECK (visibility IN ('PUBLIC','PRIVATE','BLOCKED')),
  CONSTRAINT fk_recipe_member FOREIGN KEY (member_id) REFERENCES Member(id) ON DELETE RESTRICT,
  INDEX idx_recipe_member (member_id),
  INDEX idx_recipe_rank (visibility, view_count),
  INDEX idx_recipe_latest (visibility, created_at, id)
);

CREATE TABLE RecipeComposition (
  id        INT AUTO_INCREMENT PRIMARY KEY,
  recipe_id INT           NOT NULL,
  bean_id   INT           NOT NULL,
  ratio     DECIMAL(5,2)  NOT NULL,
  CONSTRAINT uq_rc_recipe_bean UNIQUE (recipe_id, bean_id),
  CONSTRAINT ck_rc_ratio CHECK (ratio > 0 AND ratio <= 100),
  CONSTRAINT fk_rc_recipe FOREIGN KEY (recipe_id) REFERENCES Recipe(id) ON DELETE CASCADE,
  CONSTRAINT fk_rc_bean   FOREIGN KEY (bean_id)   REFERENCES Bean(id)   ON DELETE RESTRICT
);

CREATE TABLE RecipeLike (
  member_id INT      NOT NULL,
  recipe_id INT      NOT NULL,
  liked_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (member_id, recipe_id),                       -- 회원당 1회
  CONSTRAINT fk_like_member FOREIGN KEY (member_id) REFERENCES Member(id) ON DELETE CASCADE,
  CONSTRAINT fk_like_recipe FOREIGN KEY (recipe_id) REFERENCES Recipe(id) ON DELETE CASCADE,
  INDEX idx_like_recipe (recipe_id)
);

-- ---------------------------------------------------------------- 옵션 / 장바구니
CREATE TABLE WeightOption (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  weight_g      INT          NOT NULL UNIQUE,
  label         VARCHAR(20)  NOT NULL,
  discount_rate DECIMAL(5,2) NOT NULL DEFAULT 0,            -- 무게별 할인율(%)
  is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
  CONSTRAINT ck_weight_range CHECK (weight_g BETWEEN 100 AND 1000),
  CONSTRAINT ck_weight_discount CHECK (discount_rate >= 0 AND discount_rate < 100)
);

CREATE TABLE GrindOption (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(30) NOT NULL UNIQUE,
  display_order INT         NOT NULL DEFAULT 0,
  is_active     BOOLEAN     NOT NULL DEFAULT TRUE
);

CREATE TABLE Cart (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  member_id  INT      NOT NULL,
  recipe_id  INT      NOT NULL,
  weight_id  INT      NOT NULL,
  grind_id   INT      NOT NULL,
  quantity   INT      NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_cart_item UNIQUE (member_id, recipe_id, weight_id),
  CONSTRAINT ck_cart_qty  CHECK (quantity > 0),
  CONSTRAINT fk_cart_member FOREIGN KEY (member_id) REFERENCES Member(id)       ON DELETE CASCADE,
  CONSTRAINT fk_cart_recipe FOREIGN KEY (recipe_id) REFERENCES Recipe(id)       ON DELETE CASCADE,
  CONSTRAINT fk_cart_weight FOREIGN KEY (weight_id) REFERENCES WeightOption(id) ON DELETE RESTRICT,
  CONSTRAINT fk_cart_grind  FOREIGN KEY (grind_id)  REFERENCES GrindOption(id)  ON DELETE RESTRICT
);

-- ---------------------------------------------------------------- 주문
CREATE TABLE Orders (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  member_id      INT           NOT NULL,
  order_no       VARCHAR(30)   NOT NULL UNIQUE,
  receiver       VARCHAR(20)   NOT NULL,                    -- 주문 시점 스냅샷
  receiver_phone VARCHAR(20)   NOT NULL,
  postcode       VARCHAR(10)   NOT NULL,
  ship_addr      VARCHAR(255)  NOT NULL,
  ship_memo      VARCHAR(255)  NULL,
  pay_method     VARCHAR(30)   NULL,
  order_status   VARCHAR(10)   NOT NULL DEFAULT 'ORDERED',  -- ORDERED / PREPARING / SHIPPING / DELIVERED / CANCELED
  total_amount   DECIMAL(12,2) NOT NULL,
  ordered_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  idempotency_key VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
  request_hash   CHAR(64) NULL,
  CONSTRAINT uq_orders_idempotency UNIQUE (member_id, idempotency_key),
  CONSTRAINT ck_orders_amount CHECK (total_amount >= 0),
  CONSTRAINT ck_orders_pay CHECK (pay_method IS NULL OR pay_method IN ('CARD','BANK_TRANSFER','CASH')),
  CONSTRAINT ck_order_status CHECK (order_status IN ('ORDERED','PREPARING','SHIPPING','DELIVERED','CANCELED')),
  CONSTRAINT fk_orders_member FOREIGN KEY (member_id) REFERENCES Member(id) ON DELETE RESTRICT,
  INDEX idx_orders_member_date (member_id, ordered_at),
  INDEX idx_orders_status (order_status),
  INDEX idx_orders_sales (order_status, ordered_at)
);

CREATE TABLE OrderDetail (
  id                 INT AUTO_INCREMENT PRIMARY KEY,
  order_id           INT           NOT NULL,
  recipe_id          INT           NULL,                    -- 레시피 삭제돼도 이력 유지
  recipe_title       VARCHAR(100)  NOT NULL,                -- 스냅샷
  weight_g           INT           NOT NULL,
  grind_name         VARCHAR(30)   NOT NULL,
  quantity           INT           NOT NULL,
  recipe_composition JSON          NOT NULL,                -- 배합 비율 스냅샷
  unit_price         DECIMAL(10,2) NOT NULL,
  CONSTRAINT ck_od_price CHECK (unit_price >= 0),
  CONSTRAINT ck_od_weight CHECK (weight_g > 0),
  CONSTRAINT ck_od_composition CHECK (JSON_TYPE(recipe_composition) = 'ARRAY'),
  CONSTRAINT ck_od_qty CHECK (quantity > 0),
  CONSTRAINT fk_od_order  FOREIGN KEY (order_id)  REFERENCES Orders(id) ON DELETE CASCADE,
  CONSTRAINT fk_od_recipe FOREIGN KEY (recipe_id) REFERENCES Recipe(id) ON DELETE SET NULL
);

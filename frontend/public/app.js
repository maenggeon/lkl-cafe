import {
  $,
  api,
  bindForm,
  click,
  empty,
  esc,
  heading,
  label,
  money,
  notice,
  refreshUser,
  state,
  table,
} from "./core.js";
import { loginDialog, registerDialog } from "./auth.js";
import { renderBeans, renderRecipes } from "./catalog.js";
import { renderAccount, renderCart, renderOrders } from "./account.js";
import { renderAdmin } from "./admin.js";
const routes = {
  beans: renderBeans,
  recipes: renderRecipes,
  cart: renderCart,
  orders: renderOrders,
  account: renderAccount,
  admin: renderAdmin,
  ask: renderAsk,
};
const names = {
  beans: "원두",
  recipes: "레시피",
  cart: "장바구니",
  orders: "주문 내역",
  account: "마이페이지",
  admin: "관리자",
  ask: "질문하기",
};
function header() {
  const current = location.hash.slice(1) || "beans";
  $("#nav").innerHTML = Object.entries(names)
    .filter(
      ([k]) =>
        k !== "account" &&
        !(["cart", "orders", "admin"].includes(k) && !state.user) &&
        !(k === "admin" && state.user?.member_type !== "ADMIN"),
    )
    .map(
      ([k, v]) =>
        `<a href="#${k}" ${current === k ? 'class="on" aria-current="page"' : ""}>${v}</a>`,
    )
    .join("");
  $("#auth").innerHTML = state.user
    ? `<a class="account-link${current === "account" ? " on" : ""}" href="#account" ${current === "account" ? 'aria-current="page"' : ""}>${esc(state.user.name)}님</a><button class="ghost" data-logout>로그아웃</button>`
    : '<button class="ghost" data-login>로그인</button><button data-register>회원가입</button>';
}
let pageVersion = 0;
async function render() {
  const view = location.hash.slice(1) || "beans",
    version = ++pageVersion;
  header();
  document.title = `${names[view] || "원두"} · 로스터리 블렌드`;
  const root = document.createElement("section");
  root.innerHTML = '<p class="loading" role="status">불러오는 중…</p>';
  $("#content").replaceChildren(root);
  if (!routes[view]) {
    root.innerHTML = empty(
      "페이지를 찾을 수 없습니다.",
      '<a class="button" href="#beans">원두 보기</a>',
    );
    return;
  }
  if (["cart", "orders", "account", "admin"].includes(view) && !state.user) {
    root.innerHTML =
      heading("MEMBERS ONLY", names[view]) +
      empty(
        "로그인이 필요한 메뉴입니다.",
        "<button data-page-login>로그인</button>",
      );
    click(root, "[data-page-login]", loginDialog);
    return;
  }
  if (view === "admin" && state.user?.member_type !== "ADMIN") {
    root.innerHTML = empty("관리자만 이용할 수 있습니다.");
    return;
  }
  try {
    await routes[view](root);
  } catch (e) {
    if (version !== pageVersion) return;
    root.innerHTML = `<div class="empty"><h1>화면을 불러오지 못했습니다</h1><p role="alert">${esc(e.message)}</p><button data-retry>다시 시도</button></div>`;
    click(root, "[data-retry]", render);
  }
}
const columnNames = {
  id: "번호",
  bean_id: "원두 번호",
  recipe_id: "레시피 번호",
  order_id: "주문 번호",
  name: "원두 이름",
  bean_name: "원두 이름",
  country: "원산지",
  region: "지역",
  variety: "품종",
  process: "가공 방식",
  roast_level: "로스팅",
  flavor_note: "향미",
  price_per_g: "g당 가격",
  is_soldout: "품절 여부",
  status: "판매 상태",
  title: "레시피 이름",
  recipe_title: "레시피 이름",
  recipe_name: "레시피 이름",
  blend_name: "레시피 이름",
  description: "설명",
  brew_method: "추출 방식",
  view_count: "조회수",
  like_count: "좋아요",
  popularity_score: "인기 점수",
  created_at: "등록일",
  ratio: "비율(%)",
  percent: "비율(%)",
  percentage: "비율(%)",
  total_ratio: "비율 합계",
  order_status: "주문 상태",
  total_amount: "주문 금액",
  ordered_at: "주문일",
  sold_weight_g: "판매량(g)",
  bean_count: "원두 수",
  recipe_count: "레시피 수",
  total_recipes: "레시피 수",
  usage_count: "사용된 레시피 수",
  order_count: "주문 수",
  total_orders: "주문 수",
  delivered_count: "배송 완료 건수",
  pending_orders: "처리 전 주문 수",
  cnt: "개수",
  count: "개수",
  "count(*)": "개수",
  revenue: "매출",
  sales: "매출",
  total_sales: "매출",
  total_revenue: "매출",
  revenue_last_30_days: "최근 30일 매출",
  total_sales_last_30_days: "최근 30일 매출",
  avg_order_amount: "평균 주문 금액",
  total_canceled_amount: "취소 금액 합계",
  total_shipping_amount: "배송 중 금액 합계",
  total_sold: "총 판매량(g)",
  total_sold_g: "총 판매량(g)",
  total_sold_weight: "총 판매량(g)",
  total_sold_weight_g: "총 판매량(g)",
  avg_price: "g당 평균 가격",
  avg_price_per_g: "g당 평균 가격",
  min_price_per_g: "g당 최저 가격",
  max_price_per_g: "g당 최고 가격",
  bean_price_per_g: "g당 원두값",
  cost_per_g: "g당 원두값",
  price_difference: "가격 차이",
  total_view_count: "총 조회수",
  total_views: "총 조회수",
  total_likes: "총 좋아요",
  avg_view_count: "평균 조회수",
  avg_like_count: "평균 좋아요",
  year: "연도",
  month: "월",
};
const unitPriceColumns = [
  "price_per_g",
  "avg_price",
  "avg_price_per_g",
  "min_price_per_g",
  "max_price_per_g",
  "bean_price_per_g",
  "cost_per_g",
  "price_difference",
];
const amountColumns = [
  "total_amount",
  "revenue",
  "sales",
  "total_sales",
  "total_revenue",
  "revenue_last_30_days",
  "total_sales_last_30_days",
  "avg_order_amount",
  "total_canceled_amount",
  "total_shipping_amount",
];
const isIdColumn = (column) => /(^|_)id$/i.test(column);
const numericValue = (column, value) => {
  if (typeof value === "number") return Number.isFinite(value) ? value : null;
  const key = column.toLowerCase();
  if (
    typeof value === "string" &&
    (unitPriceColumns.includes(key) || amountColumns.includes(key)) &&
    /^-?\d+(?:\.\d+)?$/.test(value)
  )
    return Number(value);
  return null;
};
const columnName = (column) => {
  const key = column.toLowerCase();
  return Object.hasOwn(columnNames, key) ? columnNames[key] : column;
};
function columnValue(column, value) {
  const key = column.toLowerCase();
  if (value === null || value === undefined) return "-";
  if (typeof value === "object") return JSON.stringify(value);
  if (key === "status" || key === "order_status") return label(value);
  if (key === "is_soldout") return Number(value) ? "품절" : "품절 아님";
  if (key === "year" || isIdColumn(key)) return String(value);
  const number = numericValue(column, value);
  if (number === null) return value;
  if (unitPriceColumns.includes(key)) return money(number);
  if (amountColumns.includes(key)) return money(Math.round(number));
  return number.toLocaleString("ko-KR", { maximumFractionDigits: 2 });
}
function askResult({ columns, rows, truncated }) {
  if (!rows.length) return empty("조건에 맞는 결과가 없어요.");
  const visible = columns.filter((c) => !isIdColumn(c));
  const shown = visible.length ? visible : columns;
  if (rows.length === 1 && shown.length === 1) {
    const [column] = shown;
    const value = rows[0][column];
    if (value === null) return empty("해당하는 데이터가 없어요.");
    if (numericValue(column, value) !== null && !isIdColumn(column))
      return `<p class="muted">${esc(columnName(column))}</p><p style="font-size:2.4rem;font-weight:700;margin:0.4rem 0 1rem">${esc(columnValue(column, value))}</p>`;
  }
  return `<p class="muted">${truncated ? "결과가 많아 처음 200개만 보여드려요." : `결과 ${rows.length}개를 찾았어요.`}</p>${table(
    shown.map(columnName),
    rows.map((row) => shown.map((c) => esc(columnValue(c, row[c])))),
  )}`;
}
async function renderAsk(el) {
  const health = await api("/health");
  el.innerHTML =
    heading(
      "ASK THE ROASTERY",
      "원두와 레시피, 무엇이든 물어보세요",
    ) +
    `<section class="card"><p class="muted">예: 인기 레시피 5개 보여줘 / 에티오피아 원두 알려줘${state.user?.member_type === "ADMIN" ? " / 이번 달 가장 많이 팔린 원두는?" : ""}</p>${health.features?.nl2sql === false ? '<p class="info">자연어 조회 API는 연결되어 있지만 현재 서버에 LLM 키가 설정되지 않았습니다. 다른 메뉴는 정상적으로 이용할 수 있습니다.</p>' : ""}<form class="ask-form form-grid single"><label>질문<input name="question" required maxlength="1000"></label><button type="submit">질문하기</button><p class="form-error" role="alert"></p></form></section><div id="ask-result" aria-live="polite"></div>`;
  bindForm($("form", el), async (d) => {
    $("#ask-result", el).innerHTML = "";
    const result = await api("/nl2sql", { method: "POST", body: d });
    $("#ask-result", el).innerHTML =
      `<section class="panel"><h2>조회 결과</h2>${askResult(result)}<details><summary>AI가 만든 SQL 보기</summary><pre>${esc(result.sql)}</pre></details></section>`;
  });
}
window.addEventListener("hashchange", render);
window.addEventListener("refresh-view", render);
window.addEventListener("auth-change", header);
click($("#auth"), "[data-login]", loginDialog);
click($("#auth"), "[data-register]", registerDialog);
click($("#auth"), "[data-logout]", async () => {
  await api("/auth/logout", { method: "POST" });
  await refreshUser();
  location.hash = "beans";
  await render();
  notice("로그아웃했습니다.");
});
try {
  await refreshUser();
} catch (e) {
  notice(e.message, true);
}
await render();

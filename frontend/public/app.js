import {
  $,
  api,
  bindForm,
  click,
  empty,
  esc,
  heading,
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
        !(["cart", "orders", "account", "admin"].includes(k) && !state.user) &&
        !(k === "admin" && state.user?.member_type !== "ADMIN"),
    )
    .map(
      ([k, v]) =>
        `<a href="#${k}" ${current === k ? 'class="on" aria-current="page"' : ""}>${v}</a>`,
    )
    .join("");
  $("#auth").innerHTML = state.user
    ? `<span class="muted">${esc(state.user.name)}님</span><button class="ghost" data-logout>로그아웃</button>`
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
async function renderAsk(el) {
  const health = await api("/health");
  el.innerHTML =
    heading(
      "ASK THE ROASTERY",
      "자연어로 물어보세요",
      "원두와 공개 레시피를 질문해 보세요. 관리자는 매출·판매 통계도 조회할 수 있습니다.",
    ) +
    `<section class="card"><p class="muted">예: 인기 레시피 5개 보여줘 / 에티오피아 원두 알려줘${state.user?.member_type === "ADMIN" ? " / 이번 달 가장 많이 팔린 원두는?" : ""}</p>${health.features?.nl2sql === false ? '<p class="info">자연어 조회 API는 연결되어 있지만 현재 서버에 LLM 키가 설정되지 않았습니다. 다른 메뉴는 정상적으로 이용할 수 있습니다.</p>' : ""}<form class="ask-form form-grid single"><label>질문<input name="question" placeholder="어떤 블렌드가 궁금하신가요?" required maxlength="1000"></label><button type="submit">질문하기</button><p class="form-error" role="alert"></p></form></section><div id="ask-result" aria-live="polite"></div>`;
  bindForm($("form", el), async (d) => {
    const result = await api("/nl2sql", { method: "POST", body: d });
    $("#ask-result", el).innerHTML =
      `<section class="panel"><h2>조회 결과</h2>${table(
        result.columns,
        result.rows.map((row) =>
          result.columns.map((c) =>
            esc(typeof row[c] === "object" ? JSON.stringify(row[c]) : row[c]),
          ),
        ),
      )}${result.truncated ? '<p class="muted">결과가 많아 처음 200행만 표시합니다.</p>' : ""}<details><summary>실행된 SQL 보기</summary><pre>${esc(result.sql)}</pre></details></section>`;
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

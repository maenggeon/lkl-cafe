import {
  $,
  api,
  area,
  bindForm,
  check,
  click,
  closeModal,
  confirmAction,
  empty,
  esc,
  field,
  formEnd,
  heading,
  label,
  modal,
  money,
  notice,
  pager,
  query,
  select,
  state,
  table,
  tag,
  values,
} from "./core.js";
import { orderDetail } from "./account.js";
const tabs = {
  orders: "주문 관리",
  business: "사업자 승인",
  members: "회원 관리",
  beans: "원두 관리",
  options: "옵션 관리",
  recipes: "레시피 관리",
  stats: "매출 · 판매 통계",
};
const nextStates = {
  ORDERED: ["PREPARING", "CANCELED"],
  PREPARING: ["SHIPPING", "CANCELED"],
  SHIPPING: ["DELIVERED"],
  DELIVERED: [],
  CANCELED: [],
};
const dates = () =>
  field("시작일", "start_date", "", { type: "date" }) +
  field("종료일", "end_date", "", { type: "date" });

export async function renderAdmin(el) {
  el.innerHTML =
    heading(
      "ROASTERY OPERATIONS",
      "관리자",
      "승인, 상품, 주문과 매출을 한곳에서 관리합니다.",
    ) +
    `<nav class="tabs" aria-label="관리자 메뉴">${Object.entries(tabs)
      .map(
        ([k, v]) => `<button class="ghost" data-admin-tab="${k}">${v}</button>`,
      )
      .join("")}</nav><div data-admin-content></div>`;
  async function tab(name) {
    state.adminTab = name;
    el.querySelectorAll("[data-admin-tab]").forEach((b) => {
      b.classList.toggle("on", b.dataset.adminTab === name);
      b.setAttribute(
        "aria-current",
        b.dataset.adminTab === name ? "page" : "false",
      );
    });
    const root = $("[data-admin-content]", el);
    root.innerHTML = '<p class="loading">불러오는 중…</p>';
    await renderTab(root, name);
  }
  click(el, "[data-admin-tab]", (b) => tab(b.dataset.adminTab));
  await tab(state.adminTab || "orders");
}

async function renderTab(root, name) {
  const statusOptions = {
    orders: ["ORDERED", "PREPARING", "SHIPPING", "DELIVERED", "CANCELED"],
    business: ["PENDING", "APPROVED", "REJECTED"],
    members: ["ACTIVE", "SUSPENDED", "WITHDRAWN", "DORMANT"],
    recipes: ["PUBLIC", "PRIVATE", "BLOCKED"],
  };
  const statusName = name === "recipes" ? "visibility" : "status";
  root.innerHTML = `<div class="section-head"><h2>${tabs[name]}</h2>${name === "beans" ? "<button data-new-bean>원두 등록</button>" : ""}</div><form class="filters" data-admin-filter>${statusOptions[name] ? select("상태", statusName, [...(name === "business" ? [] : [["", "전체"]]), ...statusOptions[name]], name === "business" ? "PENDING" : "") : ""}${["orders", "stats"].includes(name) ? dates() : ""}${name === "options" ? '<button type="button" data-new-option="weights">무게 옵션 추가</button><button type="button" data-new-option="grinds">분쇄도 추가</button>' : ""}<button type="submit" class="ghost">새로 조회</button></form><div data-admin-list aria-live="polite"></div>`;
  const list = $("[data-admin-list]", root),
    form = $("form", root);
  let rows = [],
    allOptions = null;
  const refresh = async () => {
    await load();
  };
  async function load(offset = 0) {
    const filters = values(form),
      qs = query({ ...filters, limit: 12, offset });
    if (name === "stats") {
      const [sales, popular] = await Promise.all([
        api("/admin/stats/sales?" + query(filters)),
        api("/admin/stats/popular?" + query({ ...filters, limit: 20 })),
      ]);
      list.innerHTML = `<div class="stat-grid"><article class="card"><p class="muted">배송완료 매출</p><strong class="total">${money(sales.total_amount)}</strong></article><article class="card"><p class="muted">배송완료 주문</p><strong class="total">${sales.order_count}건</strong></article></div><p class="muted">조회 기간은 주문일 기준입니다. 배송완료 주문의 주문 당시 배합으로 판매량을 집계합니다.</p><h3>일별 매출</h3>${table(
        ["주문일", "주문 수", "매출"],
        sales.daily.map((r) => [
          esc(r.date),
          r.order_count,
          money(r.total_amount),
        ]),
      )}<h3>판매 원두 순위</h3>${table(
        ["원두", "판매 중량"],
        popular.map((r) => [
          esc(r.name),
          `${Number(r.sold_weight_g).toLocaleString()}g`,
        ]),
      )}`;
      return;
    }
    if (name === "options") {
      allOptions = await api("/admin/options");
      list.innerHTML = ["weights", "grinds"]
        .map(
          (kind) =>
            `<h3>${kind === "weights" ? "무게 옵션" : "분쇄도 옵션"}</h3>${table(
              kind === "weights"
                ? ["이름", "중량", "할인율", "상태", "관리"]
                : ["이름", "순서", "상태", "관리"],
              allOptions[kind].map((o) =>
                kind === "weights"
                  ? [
                      esc(o.label),
                      `${o.weight_g}g`,
                      `${o.discount_rate}%`,
                      o.is_active ? "활성" : "비활성",
                      `<button class="ghost" data-option-kind="${kind}" data-edit-option="${o.id}">수정</button>`,
                    ]
                  : [
                      esc(o.name),
                      o.display_order,
                      o.is_active ? "활성" : "비활성",
                      `<button class="ghost" data-option-kind="${kind}" data-edit-option="${o.id}">수정</button>`,
                    ],
              ),
            )}`,
        )
        .join("");
      return;
    }
    const path = {
      orders: "/admin/orders",
      business: "/admin/business-members",
      members: "/admin/members",
      beans: "/admin/beans",
      recipes: "/admin/recipes",
    }[name];
    const page = await api(path + "?" + qs, { withTotal: true });
    rows = page.items;
    if (name === "orders")
      list.innerHTML = table(
        ["주문번호 / 주문일", "회원 ID", "상태", "총액", "처리"],
        rows.map((o) => [
          `<strong>${esc(o.order_no)}</strong><br><small>${esc(o.ordered_at)}</small>`,
          o.member_id,
          tag(o.order_status),
          money(o.total_amount),
          `<div class="actions"><button class="ghost" data-order-detail="${o.id}">상세</button>${nextStates[o.order_status].map((target) => `<button class="${target === "CANCELED" ? "link danger" : ""}" data-order-status="${o.id}" data-target="${target}">${label(target)} 처리</button>`).join("")}</div>`,
        ]),
      );
    if (name === "business")
      list.innerHTML = table(
        ["사업자 / 회원", "사업자번호", "대표자", "승인 상태", "처리"],
        rows.map((b) => [
          `<strong>${esc(b.biz_name)}</strong><br>${esc(b.login_id)} · ${tag(b.status)}`,
          esc(b.biz_reg_no),
          esc(b.ceo_name),
          `${tag(b.approval_status)}${b.reject_reason ? `<br>${esc(b.reject_reason)}` : ""}`,
          b.status === "ACTIVE"
            ? `<div class="actions"><button data-business="${b.id}" data-target="APPROVED">승인</button><button class="ghost" data-business="${b.id}" data-target="REJECTED">반려</button></div>`
            : "-",
        ]),
      );
    if (name === "members")
      list.innerHTML = table(
        ["아이디", "이름", "유형", "상태", "가입일", "처리"],
        rows.map((m) => [
          esc(m.login_id),
          esc(m.name),
          tag(m.member_type),
          tag(m.status),
          esc(m.created_at),
          m.member_type !== "ADMIN" && m.status !== "WITHDRAWN"
            ? `<button class="ghost" data-member-status="${m.id}" data-target="${m.status === "SUSPENDED" ? "ACTIVE" : "SUSPENDED"}">${m.status === "SUSPENDED" ? "활성화" : "정지"}</button>`
            : "-",
        ]),
      );
    if (name === "beans")
      list.innerHTML = table(
        ["원두", "일반가 / 사업자가 (g당)", "상태", "품절", "관리"],
        rows.map((b) => [
          esc(b.name),
          `${money(b.price_per_g)} / ${money(b.biz_price_per_g)}`,
          tag(b.status),
          b.is_soldout ? "품절" : "판매 가능",
          `<button class="ghost" data-edit-bean="${b.id}">상품 수정</button>`,
        ]),
      );
    if (name === "recipes")
      list.innerHTML = table(
        ["레시피", "작성자 ID", "공개 상태", "조회수", "관리"],
        rows.map((r) => [
          esc(r.title),
          r.member_id,
          tag(r.visibility),
          r.view_count,
          `<div class="actions">${r.visibility !== "BLOCKED" ? `<button class="ghost" data-block-recipe="${r.id}">차단</button>` : ""}<button class="link danger" data-admin-delete-recipe="${r.id}">삭제</button></div>`,
        ]),
      );
    pager(list, load, page.total, offset);
  }
  bindForm(form, () => load());
  click(root, "[data-new-bean]", () => beanEditor(null, refresh));
  click(list, "[data-edit-bean]", (b) =>
    beanEditor(
      rows.find((r) => r.id === Number(b.dataset.editBean)),
      refresh,
    ),
  );
  click(root, "[data-new-option]", (b) =>
    optionEditor(b.dataset.newOption, null, refresh),
  );
  click(list, "[data-edit-option]", (b) =>
    optionEditor(
      b.dataset.optionKind,
      allOptions[b.dataset.optionKind].find(
        (o) => o.id === Number(b.dataset.editOption),
      ),
      refresh,
    ),
  );
  click(list, "[data-order-detail]", (b) =>
    orderDetail(b.dataset.orderDetail, true),
  );
  click(list, "[data-order-status]", (b) =>
    confirmAction(
      "주문 상태 변경",
      `이 주문을 '${label(b.dataset.target)}' 상태로 변경하시겠습니까?`,
      async () => {
        await api(`/admin/orders/${b.dataset.orderStatus}/status`, {
          method: "PATCH",
          body: { order_status: b.dataset.target },
        });
        await refresh();
        notice("주문 상태를 변경했습니다.");
      },
    ),
  );
  click(list, "[data-member-status]", (b) =>
    confirmAction(
      "회원 상태 변경",
      `회원 상태를 '${label(b.dataset.target)}'으로 변경하시겠습니까?`,
      async () => {
        await api(`/admin/members/${b.dataset.memberStatus}/status`, {
          method: "PATCH",
          body: { status: b.dataset.target },
        });
        await refresh();
        notice("회원 상태를 변경했습니다.");
      },
    ),
  );
  click(list, "[data-business]", async (b) => {
    if (b.dataset.target === "APPROVED") {
      await api("/admin/business-members/" + b.dataset.business, {
        method: "PATCH",
        body: { approval_status: "APPROVED" },
      });
      await refresh();
      notice("사업자 승인을 완료했습니다.");
    } else {
      const body = modal(
        "사업자 신청 반려",
        `<form class="form-grid single">${field("반려 사유", "reject_reason", "", { required: true, max: 255 })}${formEnd("반려 처리")}</form>`,
      );
      bindForm($("form", body), async (d) => {
        await api("/admin/business-members/" + b.dataset.business, {
          method: "PATCH",
          body: { approval_status: "REJECTED", reject_reason: d.reject_reason },
        });
        closeModal();
        await refresh();
        notice("신청을 반려했습니다.");
      });
    }
  });
  click(list, "[data-block-recipe]", (b) =>
    confirmAction(
      "레시피 차단",
      "차단된 레시피는 작성자가 수정하거나 다시 공개할 수 없습니다. 차단하시겠습니까?",
      async () => {
        await api("/admin/recipes/" + b.dataset.blockRecipe + "/block", {
          method: "PATCH",
        });
        await refresh();
        notice("레시피를 차단했습니다.");
      },
    ),
  );
  click(list, "[data-admin-delete-recipe]", (b) =>
    confirmAction(
      "레시피 삭제",
      "레시피와 관련 장바구니를 삭제합니다. 기존 주문 기록은 유지됩니다.",
      async () => {
        await api("/admin/recipes/" + b.dataset.adminDeleteRecipe, {
          method: "DELETE",
        });
        await refresh();
        notice("레시피를 삭제했습니다.");
      },
    ),
  );
  await load();
}
async function beanEditor(bean, onSaved) {
  const b = bean || {};
  const fields = [
    ["원두 코드", "bean_code", 20],
    ["이름", "name", 50],
    ["국가", "country", 30],
    ["지역", "region", 50],
    ["품종", "variety", 30],
    ["가공 방식", "process", 30],
    ["로스팅", "roast_level", 30],
    ["향미 노트", "flavor_note", 255],
    ["이미지 URL (선택)", "image_url", 500],
  ];
  const root = modal(
    bean ? "원두 상품 수정" : "원두 상품 등록",
    `<form class="form-grid">${fields.map(([title, key, max]) => field(title, key, b[key], { required: key === "name", max })).join("")}${field("일반가 (원/g)", "price_per_g", b.price_per_g ?? 0, { type: "number", required: true, min: 0, max: 99999999.99, step: "0.01" })}${field("사업자가 (원/g)", "biz_price_per_g", b.biz_price_per_g ?? 0, { type: "number", required: true, min: 0, max: 99999999.99, step: "0.01" })}${select("판매 상태", "status", ["SELLING", "PAUSED", "ENDED"], b.status || "SELLING")}${check("품절 표시", "is_soldout", Boolean(b.is_soldout))}${area("상세 설명", "description", b.description)}${formEnd("상품 저장")}</form>`,
  );
  bindForm($("form", root), async (d) => {
    await api(bean ? "/admin/beans/" + b.id : "/admin/beans", {
      method: bean ? "PATCH" : "POST",
      body: {
        ...d,
        bean_code: d.bean_code || null,
        image_url: d.image_url || null,
        price_per_g: Number(d.price_per_g),
        biz_price_per_g: Number(d.biz_price_per_g),
        is_soldout: d.is_soldout === "on",
      },
    });
    closeModal();
    await onSaved();
    notice("상품을 저장했습니다.");
  });
}
async function optionEditor(kind, option, onSaved) {
  const o = option || {};
  const fields =
    kind === "weights"
      ? `${field("중량 (g)", "weight_g", o.weight_g ?? 200, { type: "number", min: 100, max: 1000, step: 1, required: true })}${field("표시 이름", "label", o.label, { required: true, max: 20 })}${field("할인율 (%)", "discount_rate", o.discount_rate ?? 0, { type: "number", required: true, min: 0, max: 99.99, step: "0.01" })}`
      : `${field("분쇄도 이름", "name", o.name, { required: true, max: 30 })}${field("표시 순서", "display_order", o.display_order ?? 0, { type: "number", min: 0, max: 10000, required: true })}`;
  const root = modal(
    `${kind === "weights" ? "무게" : "분쇄도"} 옵션 ${option ? "수정" : "추가"}`,
    `<form class="form-grid">${fields}${check("사용 가능", "is_active", option ? Boolean(o.is_active) : true)}${formEnd("옵션 저장")}</form>`,
  );
  bindForm($("form", root), async (d) => {
    const body = { ...d, is_active: d.is_active === "on" };
    for (const key of ["weight_g", "discount_rate", "display_order"])
      if (key in body) body[key] = Number(body[key]);
    await api("/admin/options/" + kind + (option ? "/" + o.id : ""), {
      method: option ? "PATCH" : "POST",
      body,
    });
    state.options = null;
    closeModal();
    await onSaved();
    notice("옵션을 저장했습니다.");
  });
}

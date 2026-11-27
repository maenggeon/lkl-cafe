import {
  $,
  $$,
  allPages,
  api,
  area,
  bindForm,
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
  navigate,
  notice,
  options,
  pager,
  query,
  safeImage,
  select,
  state,
  table,
  tag,
  values,
} from "./core.js";
import { requireLogin } from "./auth.js";

export async function renderBeans(el) {
  el.innerHTML =
    heading(
      "ROASTERY COLLECTION",
      "오늘의 원두를 만나보세요",
      "산지의 개성과 로스팅의 깊이. 취향에 맞는 원두로 블렌드를 만들어 보세요.",
    ) +
    `<form class="filters bean-filters" id="bean-filter"><div class="bean-search-row"><div class="bean-search-fields">${field("검색", "q")}${select(
      "정렬",
      "sort",
      [
        ["latest", "최신순"],
        ["price_asc", "낮은 가격순"],
        ["price_desc", "높은 가격순"],
        ["name", "이름순"],
      ],
    )}</div><button type="submit">검색</button><button type="reset" class="ghost">초기화</button></div><details class="bean-advanced"><summary>상세 검색<span class="muted" data-advanced-status></span></summary><div class="bean-advanced-fields">${select("로스팅", "roast_level", [["", "전체"]])}${select("가공 방식", "process", [["", "전체"]])}${field("최소 가격 (원/g)", "min_price", "", { type: "number", min: 0, step: "0.01" })}${field("최대 가격 (원/g)", "max_price", "", { type: "number", min: 0, step: "0.01" })}</div></details></form><div id="beans-list" aria-live="polite"></div>`;
  const form = $("form", el),
    list = $("#beans-list", el),
    advanced = $(".bean-advanced", form),
    advancedStatus = $("[data-advanced-status]", advanced);
  function updateAdvancedStatus() {
    const active = $$("[name]", advanced).filter((control) => control.value).length;
    advancedStatus.textContent = active ? ` · ${active}개 조건 적용 중` : "";
  }
  form.addEventListener("input", updateAdvancedStatus);
  form.addEventListener("change", updateAdvancedStatus);
  async function loadFilterOptions() {
    const { roast_levels: roastLevels, processes } = await api("/beans/filters");
    for (const [name, items] of [
      ["roast_level", roastLevels],
      ["process", processes],
    ]) {
      const control = $(`[name="${name}"]`, advanced);
      control.innerHTML =
        '<option value="">전체</option>' +
        items.map((item) => `<option value="${esc(item)}">${esc(item)}</option>`).join("");
    }
  }
  async function load(offset = 0) {
    list.innerHTML = '<p class="loading">원두를 불러오는 중…</p>';
    const { items: beans, total } = await api(
      "/beans?" + query({ ...values(form), limit: 12, offset }),
      { withTotal: true },
    );
    list.innerHTML = beans.length
      ? `<p class="muted">레시피의 배합과 무게를 선택해 주문할 수 있습니다.</p><div class="grid">${beans.map((b, i) => `<article class="card bean-card"><div class="bean-art tone-${i % 4}">${b.image_url && safeImage(b.image_url) ? `<img src="${safeImage(b.image_url)}" alt="${esc(b.name)}" loading="lazy">` : `<span>${esc((b.country || "ROASTERY").slice(0, 12))}</span><b aria-hidden="true">◒</b><small>${esc(b.roast_level || "FRESH ROAST")}</small>`}</div><div class="card-body"><div class="actions">${tag(b.status)}${b.is_soldout ? '<span class="tag">품절</span>' : ""}</div><h2>${esc(b.name)}</h2><p class="muted">${esc([b.country, b.region, b.roast_level].filter(Boolean).join(" · "))}</p><p>${esc(b.flavor_note || "원두 상세에서 향미를 확인하세요.")}</p><p class="price">${money(b.biz_price_per_g ?? b.price_per_g)}<small> / g ${b.biz_price_per_g !== undefined ? "· 사업자 가격" : ""}</small></p><button class="ghost" data-bean="${b.id}">원두 상세</button></div></article>`).join("")}</div>`
      : empty("검색 조건에 맞는 원두가 없습니다.");
    pager(list, load, total, offset);
  }
  bindForm(form, () => load());
  form.addEventListener("reset", () => {
    advanced.open = false;
    setTimeout(() => {
      updateAdvancedStatus();
      load().catch((e) => notice(e.message, true));
    }, 0);
  });
  click(list, "[data-bean]", async (b) => {
    const bean = await api("/beans/" + b.dataset.bean);
    const root = modal(
      bean.name,
      `<p>${tag(bean.status)} ${bean.is_soldout ? "품절" : ""}</p>${table(["항목", "내용"], [["원산지", esc([bean.country, bean.region].filter(Boolean).join(" · "))], ["품종", esc(bean.variety || "-")], ["가공 방식", esc(bean.process || "-")], ["로스팅", esc(bean.roast_level || "-")], ["향미", esc(bean.flavor_note || "-")], ["일반가", money(bean.price_per_g) + "/g"], ...(bean.biz_price_per_g !== undefined ? [["사업자 가격", money(bean.biz_price_per_g) + "/g"]] : [])])}<p class="prose">${esc(bean.description || "")}</p><button data-go-recipes>블렌딩 레시피 보기</button>`,
    );
    $("[data-go-recipes]", root).onclick = () => {
      closeModal();
      navigate("recipes");
    };
  });
  await Promise.all([load(), loadFilterOptions()]);
}

export async function renderRecipes(el) {
  el.innerHTML =
    heading(
      "BLEND COMMUNITY",
      "취향을 나누는 블렌딩 레시피",
      "원두 2개 이상의 배합으로 나만의 맛을 만들어 보세요.",
      `<button data-new-recipe>레시피 만들기</button>`,
    ) +
    `<form class="filters" id="recipe-filter">${field("제목·설명 검색", "q")}${select(
      "정렬",
      "sort",
      [
        ["popular", "인기순"],
        ["likes", "좋아요순"],
        ["latest", "최신순"],
        ["views", "조회순"],
      ],
    )}${
      state.user
        ? select("공개 범위", "mine", [
            ["", "공개 레시피"],
            ["true", "내 레시피"],
          ])
        : ""
    }<button type="submit">조회</button></form><div id="recipes-list" aria-live="polite"></div><details class="panel"><summary>레시피에 자주 쓰인 원두</summary><div id="bean-ranking"></div></details>`;
  const list = $("#recipes-list", el),
    form = $("form", el);
  async function load(offset = 0) {
    const { items: rows, total } = await api(
      "/recipes?" + query({ ...values(form), limit: 12, offset }),
      { withTotal: true },
    );
    list.innerHTML = rows.length
      ? `<div class="grid">${rows.map((r) => `<article class="card"><div class="recipe-mark" aria-hidden="true">${String(r.id).padStart(2, "0")}</div><p class="muted">${esc(r.brew_method || "블렌딩")} · ${esc(r.author)}</p><h2>${esc(r.title)}</h2><p class="excerpt">${esc(r.description || "나만의 비율로 만든 블렌드")}</p><p class="muted">조회 ${r.view_count} · 좋아요 ${r.like_count} ${tag(r.visibility)}</p><div class="actions"><button data-recipe="${r.id}">상세 · 구매</button><button class="ghost" data-like="${r.id}" data-liked="${Boolean(r.liked_by_me)}" aria-pressed="${Boolean(r.liked_by_me)}" ${r.visibility !== "PUBLIC" ? "disabled" : ""}>${r.liked_by_me ? "♥ 좋아요 취소" : "♡ 좋아요"}</button></div></article>`).join("")}</div>`
      : empty("아직 레시피가 없습니다. 첫 블렌드를 만들어 보세요.");
    pager(list, load, total, offset);
  }
  bindForm(form, () => load());
  click(el, "[data-new-recipe]", () => {
    if (requireLogin()) return recipeEditor(null, () => load());
  });
  click(list, "[data-recipe]", (b) =>
    recipeDetail(b.dataset.recipe, () => load()),
  );
  click(list, "[data-like]", async (b) => {
    if (!requireLogin()) return;
    await api(`/recipes/${b.dataset.like}/like`, {
      method: b.dataset.liked === "true" ? "DELETE" : "POST",
    });
    await load();
  });
  const [ranking] = await Promise.all([
    api("/stats/recipe-beans?limit=5"),
    load(),
  ]);
  $("#bean-ranking", el).innerHTML = table(
    ["원두", "공개 레시피 수"],
    ranking.map((b) => [esc(b.name), b.recipe_count]),
  );
}

export async function recipeDetail(id, onChange = () => {}) {
  const [r, opt] = await Promise.all([api("/recipes/" + id), options()]);
  const owned = state.user?.id === r.member_id;
  const root = modal(
    r.title,
    `<p class="muted">${esc(r.author)} · ${esc(r.brew_method || "블렌딩")} · 조회 ${r.view_count} · 좋아요 ${r.like_count}</p><p>${tag(r.visibility)}</p><p class="prose">${esc(r.description || "")}</p><div class="blend-bar" aria-label="배합 비율">${r.beans.map((b, i) => `<span class="blend-${i % 4}" style="flex:${Number(b.ratio)}" title="${esc(b.name)} ${b.ratio}%">${b.ratio}%</span>`).join("")}</div>${table(
      ["원두", "배합 비율"],
      r.beans.map((b) => [esc(b.name), `${b.ratio}%`]),
    )}
    ${
      r.visibility !== "BLOCKED"
        ? `<form class="form-grid" id="add-cart-form"><h3 class="full">이 블렌드 주문하기</h3>${select(
            "무게",
            "weight_id",
            opt.weights.map((w) => [
              w.id,
              `${w.label}${Number(w.discount_rate) ? ` · ${w.discount_rate}% 할인` : ""}`,
            ]),
          )}${select(
            "분쇄도",
            "grind_id",
            opt.grinds.map((g) => [g.id, g.name]),
          )}${field("수량", "quantity", 1, { type: "number", min: 1, max: 999, required: true })}<p class="muted full">최종 금액과 판매 가능 여부는 장바구니에서 확인할 수 있습니다.</p><p class="form-error full" role="alert"></p><button type="submit" class="full" ${!opt.weights.length || !opt.grinds.length ? "disabled" : ""}>장바구니 담기</button></form>`
        : '<p class="err">차단된 레시피는 구매하거나 수정할 수 없습니다.</p>'
    }
    <div class="actions panel">${r.visibility === "PUBLIC" ? `<button class="ghost" data-like-detail aria-pressed="${Boolean(r.liked_by_me)}">${r.liked_by_me ? "♥ 좋아요 취소" : "♡ 좋아요"}</button>` : ""}${owned && r.visibility !== "BLOCKED" ? '<button class="ghost" data-edit-recipe>레시피 수정</button>' : ""}${owned ? '<button class="danger ghost" data-delete-recipe>레시피 삭제</button>' : ""}</div>`,
  );
  const form = $("#add-cart-form", root);
  if (form)
    bindForm(form, async (d) => {
      if (!state.user)
        throw new Error("먼저 상단의 로그인 버튼으로 로그인해 주세요.");
      await api("/cart", {
        method: "POST",
        body: {
          recipe_id: r.id,
          weight_id: Number(d.weight_id),
          grind_id: Number(d.grind_id),
          quantity: Number(d.quantity),
        },
      });
      closeModal();
      notice("장바구니에 담았습니다.");
      navigate("cart");
    });
  click(root, "[data-like-detail]", async () => {
    if (!state.user) throw new Error("로그인 후 사용할 수 있습니다.");
    await api(`/recipes/${id}/like`, {
      method: r.liked_by_me ? "DELETE" : "POST",
    });
    await onChange();
    await recipeDetail(id, onChange);
  });
  click(root, "[data-edit-recipe]", () => recipeEditor(r, onChange));
  click(root, "[data-delete-recipe]", () =>
    confirmAction(
      "레시피 삭제",
      "레시피를 삭제하시겠습니까? 기존 주문 기록은 유지됩니다.",
      async () => {
        await api("/recipes/" + id, { method: "DELETE" });
        await onChange();
        notice("레시피를 삭제했습니다.");
      },
    ),
  );
}

export async function recipeEditor(recipe, onSaved) {
  const beans = await allPages("/beans");
  // 편집 중에는 단종된 기존 배합 원두도 유지할 수 있다.
  for (const b of recipe?.beans || [])
    if (!beans.some((x) => x.id === b.bean_id))
      beans.push({ id: b.bean_id, name: b.name });
  const root = modal(
    recipe ? "레시피 수정" : "레시피 만들기",
    `<form class="form-grid">${field("레시피 제목", "title", recipe?.title, { required: true, max: 100 })}${field("추출 방식", "brew_method", recipe?.brew_method, { max: 50 })}${select("공개 여부", "visibility", ["PUBLIC", "PRIVATE"], recipe?.visibility || "PUBLIC")}${area("레시피 설명", "description", recipe?.description)}<fieldset class="full"><legend>원두와 배합 비율</legend><p class="muted">서로 다른 원두 2개 이상, 합계 100%로 구성해 주세요.</p><div data-composition></div><div class="actions"><button class="ghost" type="button" data-add-bean>원두 추가</button><output data-ratio-total>합계 0%</output></div></fieldset>${formEnd(recipe ? "변경 저장" : "레시피 등록")}</form>`,
  );
  const rows = $("[data-composition]", root);
  function total() {
    const sum = $$('[name="ratio"]', rows).reduce(
      (s, i) => s + Math.round(Number(i.value || 0) * 100),
      0,
    );
    $("[data-ratio-total]", root).textContent =
      `합계 ${(sum / 100).toFixed(2)}%`;
    $("[data-ratio-total]", root).className = sum === 10000 ? "success" : "err";
  }
  function add(b = {}) {
    const div = document.createElement("div");
    div.className = "composition-row";
    div.innerHTML = `${select(
      "원두",
      "bean_id",
      beans.map((x) => [x.id, x.name]),
      b.bean_id || beans[0]?.id,
    )}${field("비율 (%)", "ratio", b.ratio ?? 50, { type: "number", min: 0.01, max: 100, step: "0.01", required: true })}<button type="button" class="ghost" data-remove-bean aria-label="배합 원두 삭제">삭제</button>`;
    rows.append(div);
    total();
  }
  (recipe?.beans || [{}, {}]).forEach(add);
  rows.addEventListener("input", total);
  click(root, "[data-add-bean]", () => {
    if (rows.children.length >= 100)
      throw new Error("원두는 최대 100개까지 추가할 수 있습니다.");
    add();
  });
  click(root, "[data-remove-bean]", (button) => {
    button.closest(".composition-row").remove();
    total();
  });
  bindForm($("form", root), async (d) => {
    const composition = $$(".composition-row", rows).map((row) => ({
      bean_id: Number($('[name="bean_id"]', row).value),
      ratio: Number($('[name="ratio"]', row).value),
    }));
    if (
      composition.length < 2 ||
      new Set(composition.map((b) => b.bean_id)).size !== composition.length ||
      composition.reduce((s, b) => s + Math.round(b.ratio * 100), 0) !== 10000
    )
      throw new Error("서로 다른 원두 2개 이상, 배합 합계 100%가 필요합니다.");
    await api(recipe ? "/recipes/" + recipe.id : "/recipes", {
      method: recipe ? "PATCH" : "POST",
      body: {
        title: d.title,
        description: d.description,
        brew_method: d.brew_method,
        visibility: d.visibility,
        beans: composition,
      },
    });
    closeModal();
    await onSaved();
    notice("레시피를 저장했습니다.");
  });
}

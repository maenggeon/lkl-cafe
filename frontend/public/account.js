import {
  $,
  $$,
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
  navigate,
  notice,
  options,
  pager,
  refreshUser,
  select,
  state,
  table,
  tag,
} from "./core.js";

export async function renderCart(el) {
  const [cart, addresses, opt] = await Promise.all([
    api("/cart"),
    api("/addresses"),
    options(),
  ]);
  el.innerHTML =
    heading(
      "YOUR BLEND BAG",
      "장바구니",
      "주문 시점의 판매 상태와 회원 가격을 다시 확인합니다.",
    ) +
    (cart.items.length
      ? `<div class="cart-layout"><div class="stack">${cart.items
          .map(
            (row) =>
              `<article class="card cart-item" data-cart-id="${row.id}"><div><h2>${esc(row.recipe_title || `구매 불가 레시피 #${row.recipe_id}`)}</h2>${row.available ? `<p class="muted">${row.weight_g}g · ${label(row.price_type)} 가격 · 단가 ${money(row.unit_price)}</p>` : `<p class="err">${esc(row.error)}</p>`}</div><form class="cart-edit form-grid">${select(
                "분쇄도",
                "grind_id",
                opt.grinds.map((g) => [g.id, g.name]),
                row.grind_id,
              )}${field("수량", "quantity", row.quantity, { type: "number", required: true, min: 1, max: 999 })}<div class="actions full"><button type="submit" class="ghost">변경</button><button type="button" class="link danger" data-remove-cart="${row.id}">삭제</button><strong class="push-right">${row.available ? money(row.subtotal) : "구매 불가"}</strong></div><p class="form-error full" role="alert"></p></form></article>`,
          )
          .join(
            "",
          )}</div><aside class="card checkout"><h2>주문 정보</h2><p class="total">${money(cart.total_amount)}</p><p class="muted">총 ${cart.items.length}개 항목 · 배송비 없음</p>${
          addresses.length
            ? `<form id="checkout-form" class="form-grid single">${select(
                "배송지",
                "address_id",
                addresses.map((a) => [
                  a.id,
                  `${a.is_default ? "[기본] " : ""}${a.name} · ${a.receiver} · ${a.addr}`,
                ]),
                addresses[0].id,
              )}${select("결제수단", "pay_method", ["CARD", "BANK_TRANSFER", "CASH"])}${area("배송 메모", "ship_memo", "", 255)}<p class="muted">수업 프로젝트로 실제 결제는 진행되지 않습니다. 주문 정보만 저장됩니다.</p><p class="form-error full" role="alert"></p><button type="submit" ${cart.items.some((x) => !x.available) ? "disabled" : ""}>주문하기</button></form>`
            : `${empty("주문하려면 배송지를 먼저 등록해 주세요.", "<button data-address-new>배송지 등록</button>")}`
        }${cart.items.some((x) => !x.available) ? '<p class="err">구매 불가 항목을 삭제한 후 주문해 주세요.</p>' : ""}</aside></div>`
      : empty(
          "장바구니가 비어 있습니다.",
          '<a class="button" href="#recipes">레시피 둘러보기</a>',
        ));
  $$(".cart-item", el).forEach((row) =>
    bindForm($("form", row), async (d) => {
      await api("/cart/" + row.dataset.cartId, {
        method: "PATCH",
        body: { quantity: Number(d.quantity), grind_id: Number(d.grind_id) },
      });
      await renderCart(el);
      notice("장바구니를 변경했습니다.");
    }),
  );
  click(el, "[data-remove-cart]", async (b) => {
    await api("/cart/" + b.dataset.removeCart, { method: "DELETE" });
    await renderCart(el);
    notice("항목을 삭제했습니다.");
  });
  click(el, "[data-address-new]", () =>
    addressEditor(null, () => renderCart(el)),
  );
  const form = $("#checkout-form", el);
  if (form) {
    let key = crypto.randomUUID();
    form.addEventListener("input", () => (key = crypto.randomUUID()));
    bindForm(form, async (d) => {
      const order = await api("/orders", {
        method: "POST",
        headers: { "Idempotency-Key": key },
        body: {
          address_id: Number(d.address_id),
          pay_method: d.pay_method,
          ship_memo: d.ship_memo,
        },
      });
      notice("주문이 접수되었습니다.");
      navigate("orders");
      await orderDetail(order.id);
    });
  }
}

export async function renderOrders(el) {
  el.innerHTML =
    heading(
      "ORDER HISTORY",
      "주문 내역",
      "주문 당시의 배합과 가격, 배송지를 확인하세요.",
    ) + "<div data-orders></div>";
  const list = $("[data-orders]", el);
  async function load(offset = 0) {
    const { items: orders, total } = await api(`/orders?limit=12&offset=${offset}`, { withTotal: true });
    list.innerHTML = table(
      ["주문번호", "주문일", "상태", "총액", "상세"],
      orders.map((o) => [
        esc(o.order_no),
        esc(o.ordered_at),
        tag(o.order_status),
        money(o.total_amount),
        `<button class="ghost" data-order="${o.id}">주문 상세</button>`,
      ]),
    );
    pager(list, load, total, offset);
  }
  click(list, "[data-order]", (b) => orderDetail(b.dataset.order));
  await load();
}
export async function orderDetail(id, admin = false) {
  const order = await api((admin ? "/admin" : "") + "/orders/" + id);
  modal(
    "주문 상세",
    `<p class="eyebrow">${esc(order.order_no)}</p><p>${tag(order.order_status)} · ${esc(order.ordered_at)}</p><h3>주문 상품</h3>${order.items
      .map(
        (item) =>
          `<article class="panel"><h3>${esc(item.recipe_title)}</h3><p>${item.weight_g}g · ${esc(item.grind_name)} · ${item.quantity}개</p><p>단가 ${money(item.unit_price)} / 소계 <strong>${money(item.subtotal)}</strong></p><details><summary>주문 당시 배합</summary>${table(
            ["원두", "비율", "g당 단가"],
            item.recipe_composition.map((b) => [
              esc(b.name),
              `${esc(b.ratio)}%`,
              money(b.price_per_g),
            ]),
          )}</details></article>`,
      )
      .join(
        "",
      )}<h3>배송 정보</h3><p>${esc(order.receiver)} · ${esc(order.receiver_phone)}</p><p>[${esc(order.postcode)}] ${esc(order.ship_addr)}</p><p>${esc(order.ship_memo || "배송 메모 없음")}</p><hr><p>결제수단 ${esc(label(order.pay_method))}</p><p class="total">총 ${money(order.total_amount)}</p>`,
  );
}

let postcodeScriptPromise;

function loadPostcodeScript() {
  if (window.kakao?.Postcode) return Promise.resolve();
  if (!postcodeScriptPromise) {
    postcodeScriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://t1.kakaocdn.net/mapjsapi/bundle/postcode/prod/postcode.v2.js";
      script.async = true;
      const fail = () => {
        script.remove();
        reject(new Error("주소 검색 서비스를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요."));
      };
      script.onload = () => window.kakao?.Postcode ? resolve() : fail();
      script.onerror = fail;
      document.head.append(script);
    }).catch((error) => {
      postcodeScriptPromise = null;
      throw error;
    });
  }
  return postcodeScriptPromise;
}

function postcodeExtra(data) {
  const parts = [];
  if (data.bname && /[동로가]$/.test(data.bname)) parts.push(data.bname);
  if (data.buildingName && data.apartment === "Y") parts.push(data.buildingName);
  return parts.length ? `(${parts.join(", ")})` : "";
}

export async function addressEditor(address, onSaved) {
  const a = address || {};
  const root = modal(
    address ? "배송지 수정" : "배송지 등록",
    `<form class="form-grid">${field("배송지 별칭", "name", a.name, { required: true, max: 20 })}${field("수령인", "receiver", a.receiver || state.user?.name, { required: true, max: 20, autocomplete: "name" })}${field("연락처", "phone", a.phone || state.user?.phone, { required: true, max: 20, type: "tel", autocomplete: "tel" })}${field("우편번호", "postcode", a.postcode, { required: true, max: 10, autocomplete: "postal-code" })}<div class="address-search-action"><button type="button" class="ghost" data-search-postcode>주소 검색</button></div><div class="postcode-search full" data-postcode-search hidden><div class="section-head"><strong>주소 검색</strong><button type="button" class="ghost" data-close-postcode>닫기</button></div><div class="postcode-frame" data-postcode-frame></div></div>${field("기본 주소 (도로명 우선)", "road_address", a.road_address, { required: true, max: 255, autocomplete: "address-line1" })}${field("상세 주소", "detail_address", a.detail_address, { max: 255, autocomplete: "address-line2" })}${field("지번 주소 (선택)", "jibun_address", a.jibun_address, { max: 255 })}${field("참고 항목 (선택)", "extra_address", a.extra_address, { max: 100 })}${check("기본 배송지로 지정", "is_default", Boolean(a.is_default))}${formEnd("배송지 저장")}</form>`,
  );
  const form = $("form", root);
  const search = $("[data-postcode-search]", form);
  const frame = $("[data-postcode-frame]", search);
  click(form, "[data-search-postcode]", async () => {
    await loadPostcodeScript();
    search.hidden = false;
    frame.replaceChildren();
    new window.kakao.Postcode({
      oncomplete(data) {
        const road = data.roadAddress || data.autoRoadAddress || data.address;
        const roadInput = $('[name="road_address"]', form);
        if (roadInput.value !== road) $('[name="detail_address"]', form).value = "";
        $('[name="postcode"]', form).value = data.zonecode;
        roadInput.value = road;
        $('[name="jibun_address"]', form).value =
          data.jibunAddress || data.autoJibunAddress || (data.userSelectedType === "J" ? data.address : "");
        $('[name="extra_address"]', form).value = postcodeExtra(data);
        search.hidden = true;
        $('[name="detail_address"]', form).focus();
      },
      onresize(size) {
        frame.style.height = `${size.height}px`;
      },
      width: "100%",
      height: "100%",
    }).embed(frame);
    frame.scrollIntoView({ block: "nearest" });
  });
  click(form, "[data-close-postcode]", () => {
    search.hidden = true;
  });
  bindForm(form, async (d) => {
    await api(address ? "/addresses/" + a.id : "/addresses", {
      method: address ? "PATCH" : "POST",
      body: { ...d, is_default: d.is_default === "on" },
    });
    closeModal();
    await onSaved();
    notice("배송지를 저장했습니다.");
  });
}

export async function renderAccount(el) {
  await refreshUser();
  if (!state.user) {
    navigate("beans");
    return;
  }
  const user = state.user,
    addresses = await api("/addresses");
  el.innerHTML =
    heading(
      "MY ROASTERY",
      "마이페이지",
      `${user.name}님, 오늘도 취향에 맞는 커피를 만나보세요.`,
    ) +
    `<div class="account-grid"><section class="card"><h2>내 정보 ${tag(user.member_type)}</h2><p class="muted">아이디 ${esc(user.login_id)}</p><form id="profile-form" class="form-grid single">${field("이름", "name", user.name, { required: true, max: 20 })}${field("연락처", "phone", user.phone, { required: true, max: 20, type: "tel" })}${field("이메일", "email", user.email, { required: true, max: 50, type: "email" })}<p class="form-error full" role="alert"></p><button type="submit">내 정보 저장</button></form></section><section class="card"><h2>비밀번호 변경</h2><form id="password-form" class="form-grid single">${field("현재 비밀번호", "current_password", "", { type: "password", required: true, autocomplete: "current-password", max: 128 })}${field("새 비밀번호 (8자 이상)", "password", "", { type: "password", required: true, autocomplete: "new-password", min: 8, max: 128 })}<p class="form-error full" role="alert"></p><button type="submit">비밀번호 변경</button></form></section></div><section class="panel"><div class="section-head"><h2>배송지 관리</h2><button data-add-address>배송지 추가</button></div><div class="grid">${addresses.length ? addresses.map((a) => `<article class="card"><h3>${esc(a.name)} ${a.is_default ? '<span class="tag">기본 배송지</span>' : ""}</h3><p>${esc(a.receiver)} · ${esc(a.phone)}</p><p>[${esc(a.postcode)}] ${esc(a.addr)}</p><div class="actions"><button class="ghost" data-edit-address="${a.id}">배송지 수정</button>${!a.is_default ? `<button class="ghost" data-default-address="${a.id}">기본으로 지정</button>` : ""}<button class="link danger" data-delete-address="${a.id}">삭제</button></div></article>`).join("") : empty("등록된 배송지가 없습니다.")}</div></section>${user.business ? `<section class="card"><h2>사업자 정보 ${tag(user.business.approval_status)}</h2>${user.business.reject_reason ? `<p class="err">반려 사유: ${esc(user.business.reject_reason)}</p>` : ""}<p class="muted">사업자 정보를 수정하면 승인 대기로 변경되며 재승인 전까지 일반 가격이 적용됩니다.</p><form id="business-form" class="form-grid">${field("사업자등록번호", "biz_reg_no", user.business.biz_reg_no, { required: true, max: 20 })}${field("상호명", "biz_name", user.business.biz_name, { required: true, max: 100 })}${field("대표자명", "ceo_name", user.business.ceo_name, { required: true, max: 50 })}<p class="form-error full" role="alert"></p><button type="submit">사업자 정보 재신청</button></form></section>` : ""}<details class="panel"><summary>회원 탈퇴</summary><p>탈퇴하면 로그인할 수 없고 공개 레시피는 비공개로 바뀝니다. 주문과 좋아요 이력은 유지됩니다.</p><button class="danger ghost" data-withdraw>회원 탈퇴 진행</button></details>`;
  bindForm($("#profile-form", el), async (d) => {
    await api("/auth/me", { method: "PATCH", body: d });
    await renderAccount(el);
    notice("내 정보를 저장했습니다.");
  });
  bindForm($("#password-form", el), async (d, form) => {
    await api("/auth/me", { method: "PATCH", body: d });
    form.reset();
    notice("비밀번호를 변경했습니다.");
  });
  if (user.business)
    bindForm($("#business-form", el), async (d) => {
      await api("/auth/business", { method: "PATCH", body: d });
      await renderAccount(el);
      notice("사업자 정보를 재신청했습니다.");
    });
  click(el, "[data-add-address]", () =>
    addressEditor(null, () => renderAccount(el)),
  );
  click(el, "[data-edit-address]", (b) =>
    addressEditor(
      addresses.find((a) => a.id === Number(b.dataset.editAddress)),
      () => renderAccount(el),
    ),
  );
  click(el, "[data-default-address]", async (b) => {
    await api("/addresses/" + b.dataset.defaultAddress, {
      method: "PATCH",
      body: { is_default: true },
    });
    await renderAccount(el);
    notice("기본 배송지를 변경했습니다.");
  });
  click(el, "[data-delete-address]", (b) =>
    confirmAction(
      "배송지 삭제",
      "배송지를 삭제하시겠습니까? 기존 주문 배송지는 유지됩니다.",
      async () => {
        await api("/addresses/" + b.dataset.deleteAddress, {
          method: "DELETE",
        });
        await renderAccount(el);
        notice("배송지를 삭제했습니다.");
      },
    ),
  );
  click(el, "[data-withdraw]", () => {
    const root = modal(
      "회원 탈퇴",
      `<form class="form-grid single"><p>탈퇴하려면 현재 비밀번호를 입력해 주세요.</p>${field("비밀번호", "password", "", { type: "password", required: true, max: 128, autocomplete: "current-password" })}${formEnd("탈퇴하기")}</form>`,
    );
    bindForm($("form", root), async (d) => {
      await api("/auth/me", { method: "DELETE", body: d });
      await refreshUser();
      closeModal();
      navigate("beans");
      notice("탈퇴 처리가 완료되었습니다.");
    });
  });
}

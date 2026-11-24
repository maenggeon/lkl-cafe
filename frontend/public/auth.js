import {
  $,
  api,
  bindForm,
  closeModal,
  field,
  formEnd,
  modal,
  navigate,
  notice,
  refreshUser,
  select,
  state,
} from "./core.js";

export function loginDialog() {
  const root = modal(
    "로그인",
    `<form class="form-grid single">${field("아이디", "login_id", "", { required: true, max: 20, autocomplete: "username" })}${field("비밀번호", "password", "", { type: "password", required: true, max: 128, autocomplete: "current-password" })}${formEnd("로그인")}<p class="muted">아직 회원이 아니신가요? <button type="button" class="link" data-register>회원가입</button></p></form>`,
  );
  $("[data-register]", root).onclick = registerDialog;
  bindForm($("form", root), async (d) => {
    await api("/auth/login", { method: "POST", body: d });
    await refreshUser();
    closeModal();
    navigate(location.hash.slice(1) || "beans");
    notice("로그인했습니다.");
  });
}
export function registerDialog() {
  const root = modal(
    "회원가입",
    `<form class="form-grid">${select("회원 유형", "member_type", ["GENERAL", "BUSINESS"], "GENERAL")}${field("아이디", "login_id", "", { required: true, max: 20, autocomplete: "username" })}${field("비밀번호 (8자 이상)", "password", "", { type: "password", required: true, min: 8, max: 128, autocomplete: "new-password" })}${field("이름", "name", "", { required: true, max: 20, autocomplete: "name" })}${field("연락처", "phone", "", { required: true, max: 20, type: "tel", autocomplete: "tel" })}${field("이메일", "email", "", { required: true, max: 50, type: "email", autocomplete: "email" })}<fieldset class="full" data-business hidden><legend>사업자 정보</legend><div class="form-grid">${field("사업자등록번호", "biz_reg_no", "", { max: 20 })}${field("상호명", "biz_name", "", { max: 100 })}${field("대표자명", "ceo_name", "", { max: 50 })}</div><p class="muted">관리자 승인 전에는 일반 회원 가격이 적용됩니다.</p></fieldset>${formEnd("가입하기")}</form>`,
  );
  const kind = $('[name="member_type"]', root);
  kind.onchange = () => {
    const biz = $("[data-business]", root);
    biz.hidden = kind.value !== "BUSINESS";
    biz.querySelectorAll("input").forEach((i) => {
      i.required = !biz.hidden;
      i.disabled = biz.hidden;
    });
  };
  kind.onchange();
  bindForm($("form", root), async (d) => {
    const body = { ...d };
    if (d.member_type === "BUSINESS")
      body.business = {
        biz_reg_no: d.biz_reg_no,
        biz_name: d.biz_name,
        ceo_name: d.ceo_name,
      };
    ["biz_reg_no", "biz_name", "ceo_name"].forEach((k) => delete body[k]);
    await api("/auth/register", { method: "POST", body });
    await api("/auth/login", {
      method: "POST",
      body: { login_id: d.login_id, password: d.password },
    });
    await refreshUser();
    closeModal();
    navigate("account");
    notice("가입을 완료했습니다.");
  });
}
export function requireLogin() {
  if (state.user) return true;
  loginDialog();
  return false;
}

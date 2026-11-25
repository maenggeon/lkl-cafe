export const $ = (s, root = document) => root.querySelector(s);
export const $$ = (s, root = document) => [...root.querySelectorAll(s)];
export const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export const money = (v) =>
  `${Number(v ?? 0).toLocaleString("ko-KR", { maximumFractionDigits: 2 })}원`;
export const state = { user: null, options: null };
export const labels = {
  GENERAL: "일반 회원",
  BUSINESS: "사업자 회원",
  ADMIN: "관리자",
  PENDING: "승인 대기",
  APPROVED: "승인 완료",
  REJECTED: "반려",
  ACTIVE: "활성",
  SUSPENDED: "정지",
  WITHDRAWN: "탈퇴",
  DORMANT: "휴면",
  PUBLIC: "공개",
  PRIVATE: "비공개",
  BLOCKED: "차단",
  SELLING: "판매 중",
  PAUSED: "판매 중지",
  ENDED: "단종",
  ORDERED: "주문 접수",
  PREPARING: "상품 준비",
  SHIPPING: "배송 중",
  DELIVERED: "배송 완료",
  CANCELED: "취소",
  CARD: "카드",
  BANK_TRANSFER: "계좌이체",
  CASH: "현금",
};
export const label = (v) => labels[v] || v || "-";
export const tag = (v) =>
  `<span class="tag tag-${esc(v)}">${esc(label(v))}</span>`;
export const empty = (message, action = "") =>
  `<div class="empty"><span aria-hidden="true">◌</span><p>${esc(message)}</p>${action}</div>`;
export const values = (form) => Object.fromEntries(new FormData(form));
export const query = (data) => {
  const p = new URLSearchParams();
  Object.entries(data).forEach(([k, v]) => {
    if (v !== "" && v !== undefined && v !== null) p.set(k, v);
  });
  return p.toString();
};
export const heading = (eyebrow, title, description = "", action = "") =>
  `<div class="page-heading"><div><p class="eyebrow">${esc(eyebrow)}</p><h1>${esc(title)}</h1>${description ? `<p class="muted">${esc(description)}</p>` : ""}</div><div class="actions">${action}</div></div>`;
export const field = (title, name, value = "", options = {}) => {
  const {
    type = "text",
    required = false,
    max,
    min,
    step,
    autocomplete,
  } = options;
  return `<label>${esc(title)}<input name="${esc(name)}" type="${esc(type)}" value="${esc(value)}" ${required ? "required" : ""} ${max !== undefined ? `${type === "number" ? "max" : "maxlength"}="${esc(max)}"` : ""} ${min !== undefined ? `${type === "number" ? "min" : "minlength"}="${esc(min)}"` : ""} ${step ? `step="${esc(step)}"` : ""} ${autocomplete ? `autocomplete="${esc(autocomplete)}"` : ""}></label>`;
};
export const area = (title, name, value = "", max = 16000) =>
  `<label class="full">${esc(title)}<textarea name="${esc(name)}" rows="3" maxlength="${max}">${esc(value)}</textarea></label>`;
export const select = (title, name, items, value = "") =>
  `<label>${esc(title)}<select name="${esc(name)}" aria-label="${esc(title)}">${items
    .map((item) => {
      const [v, t] = Array.isArray(item) ? item : [item, label(item)];
      return `<option value="${esc(v)}" ${String(v) === String(value) ? "selected" : ""}>${esc(t)}</option>`;
    })
    .join("")}</select></label>`;
export const check = (title, name, on = false) =>
  `<label class="check"><input name="${esc(name)}" type="checkbox" ${on ? "checked" : ""}>${esc(title)}</label>`;
export const formEnd = (submit = "저장") =>
  `<p class="form-error full" role="alert"></p><div class="actions full"><button type="submit">${esc(submit)}</button><button type="button" class="ghost" data-close>닫기</button></div>`;
export function notice(message, error = false) {
  const el = $("#notice");
  el.textContent = message;
  el.className = error ? "error" : "";
  el.hidden = false;
  clearTimeout(notice.timer);
  notice.timer = setTimeout(() => (el.hidden = true), 5000);
}
export async function api(path, { method = "GET", body, headers = {} } = {}) {
  let response;
  try {
    response = await fetch("/api" + path, {
      method,
      credentials: "same-origin",
      headers: {
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...headers,
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch {
    throw new Error(
      "서버에 연결하지 못했습니다. 연결을 확인한 후 다시 시도해 주세요.",
    );
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const e = new Error(
      data?.error || `요청에 실패했습니다. (${response.status})`,
    );
    e.status = response.status;
    if (response.status === 401 && state.user) {
      state.user = null;
      window.dispatchEvent(new Event("auth-change"));
    }
    throw e;
  }
  if (data === null)
    throw new Error(
      "서버 응답을 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.",
    );
  return data;
}
export function modal(title, html) {
  const el = $("#modal");
  if (el.open) el.close();
  $("#modal-title").textContent = title;
  $("#modal-body").innerHTML =
    '<p class="form-error" data-modal-error role="alert"></p>' + html;
  el.showModal();
  return $("#modal-body");
}
export const closeModal = () => $("#modal").close();
export function bindForm(form, fn) {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (form.dataset.busy) return;
    form.dataset.busy = "true";
    const buttons = $$('button[type="submit"],button:not([type])', form);
    buttons.forEach((b) => (b.disabled = true));
    const error = $(".form-error", form);
    if (error) error.textContent = "";
    try {
      await fn(values(form), form);
    } catch (e) {
      if (error) error.textContent = e.message;
      else notice(e.message, true);
    } finally {
      delete form.dataset.busy;
      buttons.forEach((b) => (b.disabled = false));
    }
  });
}
const clickHandlers = new WeakMap();
export function click(root, selector, fn) {
  if (!clickHandlers.has(root)) clickHandlers.set(root, new Map());
  const handlers = clickHandlers.get(root);
  if (handlers.has(selector))
    root.removeEventListener("click", handlers.get(selector));
  const handler = async (event) => {
    const target = event.target.closest(selector);
    if (!target || !root.contains(target) || target.disabled) return;
    target.disabled = true;
    try {
      await fn(target, event);
    } catch (e) {
      const error = $("#modal[open] [data-modal-error]");
      if (error) error.textContent = e.message;
      else notice(e.message, true);
    } finally {
      target.disabled = false;
    }
  };
  handlers.set(selector, handler);
  root.addEventListener("click", handler);
}
export function navigate(view) {
  if (location.hash.slice(1) === view)
    window.dispatchEvent(new Event("refresh-view"));
  else location.hash = view;
}
export async function refreshUser() {
  try {
    state.user = await api("/auth/me");
  } catch (e) {
    if (e.status !== 401) throw e;
    state.user = null;
  }
  state.options = null;
  window.dispatchEvent(new Event("auth-change"));
  return state.user;
}
export async function options() {
  if (!state.options) state.options = await api("/options");
  return state.options;
}
export async function allPages(path) {
  const rows = [];
  for (let offset = 0; offset < 10000; offset += 100) {
    const page = await api(
      path + (path.includes("?") ? "&" : "?") + `limit=100&offset=${offset}`,
    );
    rows.push(...page);
    if (page.length < 100) break;
  }
  return rows;
}
export function pager(root, load, count, offset, size = 12) {
  const el = document.createElement("div");
  el.className = "pager";
  el.innerHTML = `<button class="ghost" ${offset === 0 ? "disabled" : ""} data-prev>이전</button><span>${Math.floor(offset / size) + 1}페이지</span><button class="ghost" ${count < size ? "disabled" : ""} data-next>다음</button>`;
  root.append(el);
  click(el, "[data-prev]", () => load(Math.max(0, offset - size)));
  click(el, "[data-next]", () => load(offset + size));
}
export function table(headers, rows) {
  return rows.length
    ? `<div class="table-wrap"><table><thead><tr>${headers.map((h) => `<th scope="col">${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${cell ?? ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
    : empty("표시할 내역이 없습니다.");
}
export async function confirmAction(title, message, action) {
  const root = modal(
    title,
    `<form><p>${esc(message)}</p>${formEnd("확인")}</form>`,
  );
  bindForm($("form", root), async () => {
    await action();
    closeModal();
  });
}
export function safeImage(url) {
  try {
    const u = new URL(url, location.origin);
    return ["http:", "https:"].includes(u.protocol) ? esc(u.href) : "";
  } catch {
    return "";
  }
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-close]")) closeModal();
});

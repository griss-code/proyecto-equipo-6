import { S } from "../estado.js";
import { ico } from "./iconos.js";

export const e = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[m],
  );
export const initials = (name) =>
  name
    .split(/\s+/)
    .slice(0, 2)
    .map((x) => x[0] || "")
    .join("")
    .toUpperCase();

/**
 * Presenta una fecha en la zona horaria de México.
 *
 * Sin argumentos utiliza la fecha actual. Las fechas
 * ausentes o inválidas se muestran como un guion.
 */
export const dateTime = (valor = new Date()) => {
  const fecha = new Date(valor ?? NaN);

  if (Number.isNaN(fecha.getTime())) {
    return "—";
  }

  return fecha.toLocaleString("es-MX", {
    timeZone: "America/Mexico_City",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
};
export const statusTag = (s) =>
  ["Aprobada", "Aprobado", "Solucionado"].includes(s)
    ? `<span class="tag green">${ico("check", "sm")}${e(s)}</span>`
    : s === "Rechazada" || s === "Rechazado"
      ? `<span class="tag red">${ico("x", "sm")}${e(s)}</span>`
      : `<span class="tag orange">${ico("clock", "sm")}${e(s)}</span>`;
export const strideTag = (s) => `<span class="tag purple">${e(s)}</span>`;
const publishedTag = (v) =>
  v ? '<span class="tag green">Publicado</span>' : '<span class="tag gray">No publicado</span>';
export const pageHeader = (title, subtitle = "", extra = "") =>
  `<div class="page-head">
      <div>
      <div class="eyebrow">${S.role === "auditor" ? "Panel del Auditor Líder" : "Espacio del Analista"}</div>
      <h1 class="h1">${e(title)}</h1>${subtitle ? `<p>${e(subtitle)}</p>` : ""}</div>${extra}</div>`;
export const pan = (body, classes = "") => `<section class="panel ${classes}">${body}</section>`;
export const titlebar = (title, action = "") =>
  `<div class="panel-titlebar">
      <h2 class="h2">${e(title)}</h2>${action}</div>`;
export const kv = (key, val) =>
  `<div class="kv">
      <div class="kv-key">${e(key)}</div>
      <div class="kv-value">${val}</div></div>`;
export const field = (label, id, type = "text", opts = {}) =>
  `<div class="field ${opts.class || ""}">
      <label class="label" for="${id}">${e(label)}${opts.required ? ' <span class="required">*</span>' : ""}</label>${type === "textarea" ? `<textarea class="form-control" id="${id}" name="${id}" rows="${opts.rows || 3}" placeholder="${e(opts.placeholder || "")}" ${opts.required ? "required" : ""}></textarea>` : type === "select" ? `<select class="form-control" id="${id}" name="${id}" ${opts.required ? "required" : ""}>${(opts.options || []).map(([v, l]) => `<option value="${e(v)}"${opts.value === v ? " selected" : ""}>${e(l)}</option>`).join("")}</select>` : `<input class="form-control" type="${type}" id="${id}" name="${id}" placeholder="${e(opts.placeholder || "")}" value="${e(opts.value || "")}" ${opts.required ? "required" : ""}/>`}${opts.hint ? `<p class="form-hint">${e(opts.hint)}</p>` : ""}</div>`;
export const fileField = (label, id, hint = "") =>
  `<div class="field">
      <label class="label" for="${id}">${e(label)}</label>
      <label class="file-box" for="${id}">${ico("upload")}<div><strong>Seleccionar archivo</strong><br/><span>${e(hint || "Sin archivo seleccionado")}</span></div><input type="file" id="${id}" name="${id}" accept="${id === "solution-file" ? ".sh,.py" : ".sh,.py,.env,.txt,.conf,.cfg"}" /></label>
      <div class="file-selected" id="chosen-${id}"></div></div>`;
export const breadcrumbs = (items) =>
  `<div class="breadcrumbs">${items.map((x, i) => (i ? ico("chevron") : "") + (x.page ? `<button type="button" data-page="${x.page}">${e(x.name)}</button>` : `<span>${e(x.name)}</span>`)).join("")}</div>`;
export const demoNotice =
  '<div class="notice">' +
  ico("info") +
  "<span>Los datos se mantienen solo durante esta sesión.</span></div>";
export function stats(rows) {
  return `<div class="stat-grid">${rows
    .map((r, i) =>
      pan(
        `<div class="stat-label">${e(r.label)}</div>
      <div class="stat-num">${e(r.value)}</div><span class="stat-mark ${r.cls || ""}">${ico(r.icon || "grid")}</span>`,
        "stat",
      ),
    )
    .join("")}</div>`;
}
export function toast(message) {
  document.querySelector(".toast")?.remove();
  const box = document.createElement("div");
  box.className = "toast";
  box.setAttribute("role", "status");
  box.innerHTML = ico("info") + `<span>${e(message)}</span>`;
  document.body.appendChild(box);
  setTimeout(() => box.remove(), 4200);
}


/**
 * Genera el identificador visual de un incidente STRIDE.
 *
 * Conserva el identificador numérico utilizado por
 * PostgreSQL y la API sin modificar su valor original.
 */
export function formatoIncidente(id) {
    const valor = String(id);

    if (!/^[1-9][0-9]*$/.test(valor)) {
        return "INC-???";
    }

    return `INC-${valor.padStart(3, "0")}`;
}


/**
 * Genera el identificador visual de una solución.
 */
export function formatoSolucion(id) {
    return `SOL-${String(id).padStart(3, "0")}`;
}

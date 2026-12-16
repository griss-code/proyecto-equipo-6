import { formatoIncidente } from "../../componentes/comunes.js";
import { S } from "../../estado.js";
import { incident } from "../../api/cliente.js";
import { ico } from "../../componentes/iconos.js";
import {
  e,
  statusTag,
  strideTag,
  pageHeader,
  pan,
  titlebar,
  kv,
  breadcrumbs,
} from "../../componentes/comunes.js";

/**
 * El estado es individual por analista: el auditor no
 * envía soluciones y no lo visualiza.
 */
const esAnalista = () => S.role === "analyst";

const etiquetaEstado = (x) =>
  statusTag(x.solved ? "Solucionado" : "Pendiente");


export function catalog() {
  const items = S.incidents.filter((x) => x.published);
  return (
    pageHeader(
      "Catálogo de incidentes",
      "Explora los casos Linux disponibles y selecciona uno para revisar su objetivo.",
    ) +
    pan(
      `<div class="table-top">
      <div>${titlebar("Incidentes publicados")}<span class="muted small">${items.length} incidentes</span></div></div>
      <div id="catalog-table">${catalogTable(items)}</div>`,
    )
  );
}
function catalogTable(items) {
  if (!items.length)
    return `<div class="empty">${ico("search")}<p>No hay incidentes con ese criterio.</p></div>`;
  return `<div class="table-wrap">
      <table class="data-table">
      <thead>
      <tr><th>ID</th><th>Incidente</th><th>Categoría STRIDE</th>${esAnalista() ? "<th>Estado</th>" : ""}<th>Acción</th></tr></thead>
      <tbody>${items
        .map(
          (
            x,
          ) => `<tr><td><span class="pill-id">${e(formatoIncidente(x.id))}</span></td><td><strong>${e(x.name)}</strong>
      <div class="list-sub">${e(x.short)}</div></td><td>${strideTag(x.stride)}</td>${esAnalista() ? `<td>${etiquetaEstado(x)}</td>` : ""}<td>
      <button class="btn secondary sm" data-action="view-incident" data-id="${e(x.id)}">${ico("eye", "sm")}Ver incidente</button></td></tr>`,
        )
        .join("")}</tbody></table></div>`;
}
function accionEnvio(x) {
  if (!esAnalista()) {
    return "";
  }

  if (x.solved) {
    return `<div class="result-banner ok mt-22" role="status">${ico("check")}<div><strong>Incidente solucionado</strong>
      <div class="small">Ya cuentas con una solución aprobada para este incidente.</div></div></div>`;
  }

  return `<button class="btn primary full mt-22" data-action="go-submit" data-id="${e(x.id)}">Presentar solución ${ico("arrow")}</button>`;
}


export function incidentDetail() {
  const x = incident(S.incidentId);
  if (!x || !x.published)
    return `<div class="notice warn">${ico("warn")}El incidente solicitado no está disponible para el Analista.</div>`;
  return (
    breadcrumbs([
      esAnalista()
        ? { name: "Catálogo", page: "catalog" }
        : { name: "Supervisar incidentes", page: "oversee" },
      { name: formatoIncidente(x.id) },
    ]) +
    `<div class="detail-hero"><span class="tag">${e(formatoIncidente(x.id))} · Incidente Linux</span>
      <h2>${e(x.name)}</h2><p>${e(x.short)}</p></div>
      <div class="detail-grid">${pan(
        `<h2 class="h2">Descripción del incidente</h2><p class="lead" style="line-height:1.8;margin-top:16px">${e(x.description)}</p>
      <div class="hr"></div>
      <h2 class="h2">Objetivo de remediación</h2><p class="lead" style="line-height:1.8;margin-top:14px">${e(x.objective)}</p>
      <div class="hr"></div>
      <h2 class="h2">Contrato de ejecución</h2>
      <div class="mt-16">${kv("Entradas de prueba", `<span class="preserve-lines">${e(x.testInputs || "No especificadas")}</span>`)}${kv("Salida esperada", `<span class="mono">${e(x.expected || "No definida")}</span>`)}</div>`,
        "panel-pad",
      )}${pan(
        `<h2 class="h2">Información general</h2>
      <div class="mt-16">${kv("Identificador", `<span class="pill-id">${e(formatoIncidente(x.id))}</span>`)}${kv("Categoría", strideTag(x.stride))}${kv("Plataforma", "Linux")}${esAnalista() ? kv("Estado", etiquetaEstado(x)) : ""}</div>
      ${accionEnvio(x)}`,
        "panel-pad",
      )}</div>`
  );
}

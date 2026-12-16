/**
 * Vistas de supervisión de soluciones del auditor.
 *
 * Presenta las soluciones de todos los analistas, su código
 * fuente y los resultados de su evaluación.
 */

import { S } from "../../estado.js";
import { solution } from "../../api/cliente.js";
import { ico } from "../../componentes/iconos.js";
import {
  e,
  pageHeader,
  pan,
  titlebar,
  kv,
  breadcrumbs,
  dateTime,
  formatoIncidente,
  formatoSolucion,
} from "../../componentes/comunes.js";
import {
  etiquetaAnalisis,
  etiquetaEjecucion,
  etiquetaResultado,
  resumenTecnico,
  motivo,
  seccionSonarQube,
} from "../../componentes/evaluaciones.js";


const AVISOS_CODIGO = {
  ALTERADO:
    "El archivo almacenado no coincide con la huella registrada. Su contenido no se muestra.",
  NO_DISPONIBLE: "El código fuente no está disponible en este momento.",
};


export function review() {
  return (
    pageHeader(
      "Scripts y evaluaciones",
      "Consulta el código enviado y los resultados de cada evaluación.",
    ) +
    pan(
      `<div class="table-top">${titlebar("Soluciones recibidas")}<span class="muted small">${S.solutions.length} registros</span></div>
      <div id="review-table">${reviewTable(S.solutions)}</div>`,
    )
  );
}


function reviewTable(items) {
  return items.length
    ? `<div class="table-wrap">
      <table class="data-table">
      <thead>
      <tr><th>ID</th><th>Analista</th><th>Incidente</th><th>Envío</th><th>Análisis</th><th>Ejecución</th><th>Resultado</th><th>Acción</th></tr></thead>
      <tbody>${items
        .map(
          (x) => `<tr><td><span class="pill-id">${e(formatoSolucion(x.id))}</span></td><td>${e(x.analyst)}</td><td><strong>${e(x.incident)}</strong></td><td class="nowrap">${e(dateTime(x.date))}</td><td>${etiquetaAnalisis(x)}</td><td>${etiquetaEjecucion(x)}</td><td>${etiquetaResultado(x)}</td><td>
      <button class="btn secondary sm" data-action="view-solution" data-id="${e(x.id)}">Ver evaluación</button></td></tr>`,
        )
        .join("")}</tbody></table></div>`
    : '<div class="empty">No se encontraron soluciones.</div>';
}


function codigoFuente(x) {
  if (x.codeStatus !== "DISPONIBLE") {
    return `<div class="notice warn mt-16">${ico("warn")}<span>${e(AVISOS_CODIGO[x.codeStatus] ?? AVISOS_CODIGO.NO_DISPONIBLE)}</span></div>`;
  }

  // Los números permiten localizar las líneas de los hallazgos.
  const lineas = x.code
    .split(/\r\n|\r|\n/)
    .map((linea) => `<span class="code-line">${e(linea)}</span>`)
    .join("\n");

  return `<pre class="code-block mt-16">${lineas}</pre>`;
}


export function solutionAdmin() {
  const x = solution(S.solutionId);

  if (!x) {
    return '<div class="notice warn">La solución solicitada no está disponible.</div>';
  }

  const identificador = formatoSolucion(x.id);
  const rechazada = ["RECHAZADA", "ERROR"].includes(x.result);

  return (
    breadcrumbs([
      { name: "Scripts y evaluaciones", page: "review" },
      { name: identificador },
    ]) +
    pageHeader(
      "Detalle de solución",
      `Consulta la solución ${identificador} y los resultados registrados.`,
    ) +
    `<div class="cols-equal">${pan(
      `<h2 class="h2">Datos de la solución</h2>
      <div class="mt-16">${kv("ID solución", `<span class="pill-id">${e(identificador)}</span>`)}${kv("Analista", e(x.analyst))}${kv("Incidente", e(x.incident))}${kv("ID incidente", `<span class="pill-id">${e(formatoIncidente(x.incidentId))}</span>`)}${kv("Enviado", e(dateTime(x.date)))}${kv("Evaluado", e(dateTime(x.evaluated)))}${kv("Hash SHA-256", `<span class="mono small">${e(x.hash)}</span>`)}</div>`,
      "panel-pad",
    )}${pan(
      resumenTecnico(x, "Resultados de evaluación") +
        (rechazada
          ? `<div class="notice warn mt-16">${ico("info")}<span>${e(motivo(x))}</span></div>`
          : ""),
      "panel-pad",
    )}</div>` +
    seccionSonarQube(x) +
    pan(
      `<h2 class="h2">Código fuente</h2>
      ${codigoFuente(x)}`,
      "panel-pad mt-22",
    )
  );
}

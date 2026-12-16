/**
 * Vista de reportes del auditor.
 *
 * Presenta los criterios, los indicadores, la distribución y
 * el detalle de las evaluaciones que entrega el servidor.
 */

import { S } from "../../estado.js";
import { ico } from "../../componentes/iconos.js";
import {
  e,
  pageHeader,
  pan,
  titlebar,
  field,
  stats,
  strideTag,
  dateTime,
  formatoIncidente,
  formatoSolucion,
} from "../../componentes/comunes.js";
import {
  etiquetaAnalisis,
  etiquetaEjecucion,
  etiquetaResultado,
} from "../../componentes/evaluaciones.js";


const ESTADOS = [
  ["", "Todos los resultados"],
  ["APROBADA", "Aprobadas"],
  ["RECHAZADA", "Rechazadas"],
  ["PENDIENTE", "Pendientes"],
  ["ERROR", "En error"],
];

/**
 * Resultados finales: indicador, nombre, icono y color.
 */
const RESULTADOS = [
  ["approved", "Aprobadas", "check", "green"],
  ["rejected", "Rechazadas", "x", "red"],
  ["pending", "Pendientes", "clock", "orange"],
  ["error", "En error", "warn", "purple"],
];


function opcionesIncidente() {
  return [
    ["", "Todos los incidentes"],
    ...S.reportOptions.incidents.map((x) => [
      String(x.id),
      `${formatoIncidente(x.id)} — ${x.nombre}`,
    ]),
  ];
}


function opcionesAnalista() {
  const analistas = S.reportOptions.analysts;

  return [
    ["", "Todos los analistas"],
    ...analistas.map((x) => [
      String(x.id),
      // El identificador distingue a las personas homónimas.
      analistas.filter((y) => y.nombre === x.nombre).length > 1
        ? `${x.nombre} (ID ${x.id})`
        : x.nombre,
    ]),
  ];
}


function nombre(opciones, valor) {
  return opciones.find(([clave]) => clave === valor)?.[1] ?? valor;
}


export function reports() {
  const f = S.reportFilters;

  return (
    pageHeader(
      "Generar reportes",
      "Filtra las evaluaciones y consulta sus resultados.",
    ) +
    pan(
      `<h2 class="h2">Criterios del reporte</h2>
      <form id="report-form" class="form-grid mt-22">${field("Incidente", "report-incident", "select", { options: opcionesIncidente(), value: f.incident })}${field("Analista", "report-analyst", "select", { options: opcionesAnalista(), value: f.analyst })}${field("Estado de evaluación", "report-status", "select", { options: ESTADOS, value: f.status })}<div class="report-submit">
      <button class="btn primary" type="submit">${ico("chart")}Generar reporte</button></div></form>`,
      "panel-pad",
    ) +
    (S.report ? resultado(S.report) : "")
  );
}


function resultado({ filters, summary, rows, generated }) {
  const criterios = [
    `Incidente: ${nombre(opcionesIncidente(), filters.incident)}`,
    `Analista: ${nombre(opcionesAnalista(), filters.analyst)}`,
    `Estado: ${nombre(ESTADOS, filters.status)}`,
    `Generado: ${dateTime(generated)}`,
  ].join(" · ");

  return `<div id="report-out" class="mt-22">
      ${titlebar("Resumen de resultados")}
      <p class="muted small">${e(criterios)}</p>
      <div class="report-summary">${stats([
        { label: "Soluciones recibidas", value: summary.received, icon: "code" },
        { label: "Evaluaciones aprobadas", value: summary.approved, icon: "check", cls: "green" },
        { label: "Evaluaciones rechazadas", value: summary.rejected, icon: "x", cls: "red" },
        { label: "Evaluaciones pendientes", value: summary.pending, icon: "clock", cls: "orange" },
        { label: "Evaluaciones en error", value: summary.error, icon: "warn", cls: "purple" },
      ])}</div>${
        rows.length
          ? distribucion(summary) + detalle(rows)
          : `<div class="notice" role="status">${ico("info")}<span>No existen evaluaciones que coincidan con los criterios seleccionados.</span></div>`
      }</div>`;
}


/**
 * Gráfica de barras de los resultados finales.
 *
 * El nombre, la cantidad y el porcentaje acompañan a cada
 * barra: el color no es la única referencia.
 */
function distribucion(summary) {
  const filas = RESULTADOS.map(([clave, titulo, icono, color]) => {
    const proporcion = (summary[clave] / summary.received) * 100;
    const porcentaje = proporcion.toLocaleString("es-MX", {
      maximumFractionDigits: 1,
    });

    return `<li><span class="report-name ${color}">${ico(icono, "sm")}<span>${titulo}</span></span>
      <svg class="report-bar ${color}" aria-hidden="true"><rect class="track" width="100%" height="100%" rx="4"></rect><rect class="value" width="${proporcion}%" height="100%" rx="4"></rect></svg>
      <span class="report-value"><strong>${summary[clave]}</strong> ${porcentaje} %</span></li>`;
  }).join("");

  return pan(
    `${titlebar("Distribución de los resultados")}
      <ul class="report-chart">${filas}</ul>`,
    "panel-pad",
  );
}


function detalle(rows) {
  const filas = rows
    .map(
      (x) => `<tr><td><span class="pill-id">${e(formatoSolucion(x.id))}</span></td><td><span class="pill-id">${e(formatoIncidente(x.incidentId))}</span><div class="report-incident"><strong>${e(x.incident)}</strong></div></td><td>${strideTag(x.stride)}</td><td>${e(x.analyst)}</td><td>${e(dateTime(x.date))}</td><td>${e(dateTime(x.evaluated))}</td><td>${etiquetaAnalisis(x)}</td><td>${etiquetaEjecucion(x)}</td><td>${etiquetaResultado(x)}</td><td>
      <button class="btn secondary sm nowrap" data-action="view-solution" data-id="${e(x.id)}">Ver evaluación</button></td></tr>`,
    )
    .join("");

  return pan(
    `<div class="table-top">${titlebar("Detalle de evaluaciones")}<span class="muted small">${rows.length} ${rows.length === 1 ? "registro" : "registros"}</span></div>
      <div class="table-wrap">
      <table class="data-table report-table">
      <thead>
      <tr><th>Solución</th><th>Incidente</th><th>Categoría</th><th>Analista</th><th>Envío</th><th>Evaluación</th><th>Análisis estático</th><th>Ejecución dinámica</th><th>Resultado final</th><th>Acción</th></tr></thead>
      <tbody>${filas}</tbody></table></div>`,
    "mt-22",
  );
}

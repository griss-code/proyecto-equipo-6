/**
 * Vistas de supervisión de incidentes del auditor.
 *
 * Un incidente se considera solucionado cuando al menos un
 * analista cuenta con una solución aprobada. Este estado no
 * interviene en los envíos de los demás analistas.
 */

import { S } from "../../estado.js";
import { incident } from "../../api/cliente.js";
import { ico } from "../../componentes/iconos.js";
import {
  e,
  dateTime,
  formatoIncidente,
  formatoSolucion,
  kv,
  pageHeader,
  pan,
  statusTag,
  strideTag,
  titlebar,
} from "../../componentes/comunes.js";
import { etiquetaResultado } from "../../componentes/evaluaciones.js";
import { incidentDetail } from "../analista/catalogo.js";


const etiquetaEstado = (analistas) =>
  statusTag(analistas > 0 ? "Solucionado" : "Pendiente");


export function overview() {
  return (
    pageHeader(
      "Supervisar incidentes",
      "Consulta los incidentes registrados y los analistas que los solucionaron.",
    ) +
    pan(
      `<div class="table-top">
      <div>${titlebar("Incidentes registrados")}<span class="muted small">${S.incidents.length} incidentes</span></div></div>
      ${tablaIncidentes(S.incidents)}`,
    )
  );
}


function tablaIncidentes(registros) {
  if (!registros.length) {
    return '<div class="empty">No hay incidentes registrados.</div>';
  }

  return `<div class="table-wrap">
      <table class="data-table">
      <thead>
      <tr><th>ID</th><th>Incidente</th><th>Categoría STRIDE</th><th>Estado</th><th>Analista</th><th>Acción</th></tr></thead>
      <tbody>${registros
        .map(
          (x) => `<tr><td><span class="pill-id">${e(formatoIncidente(x.id))}</span></td><td><strong>${e(x.name)}</strong>
      <div class="list-sub">${e(x.short)}</div></td><td>${strideTag(x.stride)}</td><td>${etiquetaEstado(x.solvedBy)}</td><td>${e(x.solvers.join(", ") || "—")}</td><td class="nowrap">
      <button class="btn secondary sm" data-action="view-admin-incident" data-id="${e(x.id)}">${ico("eye", "sm")}Ver incidente</button></td></tr>`,
        )
        .join("")}</tbody></table></div>`;
}


export function incidentAdmin() {
  const x = incident(S.incidentId);

  return incidentDetail() + (x ? panelAprobaciones(x) : "");
}


function panelAprobaciones(x) {
  return pan(
    `<div class="panel-pad">
      <h2 class="h2">Soluciones aprobadas</h2>
      <div class="mt-16">${kv("Estado del incidente", etiquetaEstado(x.solvedBy))}${kv("Analistas que lo solucionaron", e(x.solvedBy))}</div></div>
      ${tablaAprobaciones(x.approvals)}`,
    "mt-22",
  );
}


function tablaAprobaciones(registros) {
  if (!registros.length) {
    return '<div class="empty">No existen soluciones aprobadas para este incidente.</div>';
  }

  return `<div class="table-wrap">
      <table class="data-table">
      <thead>
      <tr><th>Analista</th><th>Solución</th><th>Fecha de evaluación</th><th>Resultado final</th></tr></thead>
      <tbody>${registros
        .map(
          (x) => `<tr><td><strong>${e(x.analyst)}</strong></td><td><span class="pill-id">${e(formatoSolucion(x.id))}</span></td><td class="nowrap">${e(dateTime(x.evaluated))}</td><td>${etiquetaResultado(x)}</td></tr>`,
        )
        .join("")}</tbody></table></div>`;
}

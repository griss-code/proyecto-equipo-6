/**
 * Vistas de evaluaciones del analista.
 *
 * Presenta los estados recuperados de la API y, en el detalle,
 * las métricas y hallazgos de SonarQube.
 */

import { S } from "../../estado.js";
import {
  MAXIMO_REGISTROS,
  solution,
} from "../../api/cliente.js";
import { ico } from "../../componentes/iconos.js";
import {
  e,
  pageHeader,
  pan,
  titlebar,
  kv,
  breadcrumbs,
  dateTime,
  formatoSolucion,
} from "../../componentes/comunes.js";
import {
  etiquetaAnalisis,
  etiquetaEjecucion,
  etiquetaResultado,
  evaluacionEnCurso,
  rechazoConfirmado,
  motivo,
  resumenTecnico,
  seccionSonarQube,
} from "../../componentes/evaluaciones.js";


export function results() {
  const propias = S.solutions;
  const cantidad =
    propias.length >= MAXIMO_REGISTROS
      ? `Últimos ${propias.length} registros`
      : `${propias.length} registros`;

  return (
    pageHeader(
      "Mis evaluaciones",
      "Revisa las soluciones presentadas y el estado de cada evaluación.",
    ) +
    pan(
      `<div class="table-top">${titlebar("Soluciones del Analista")}<span class="muted small">${cantidad}</span></div>
      ${tablaEvaluaciones(propias)}`,
    )
  );
}


function tablaEvaluaciones(registros) {
  if (!registros.length) {
    return '<div class="empty">Aún no has presentado soluciones.</div>';
  }

  return `<div class="table-wrap">
      <table class="data-table">
      <thead>
      <tr><th>ID</th><th>Incidente</th><th>Análisis estático</th><th>Ejecución</th><th>Resultado</th><th>Evaluación</th><th>Acción</th></tr></thead>
      <tbody>${registros
        .map(
          (x) => `<tr><td><span class="pill-id">${e(formatoSolucion(x.id))}</span></td><td><strong>${e(x.incident)}</strong></td><td>${etiquetaAnalisis(x)}</td><td>${etiquetaEjecucion(x)}</td><td>${etiquetaResultado(x)}</td><td class="nowrap">${e(dateTime(x.evaluated))}</td><td>
      <button class="btn secondary sm" data-action="view-result" data-id="${e(x.id)}">Ver resultado</button></td></tr>`,
        )
        .join("")}</tbody></table></div>`;
}


function etapa(nombre, estado, descripcion) {
  const simbolos = { done: "check", fail: "x", waiting: "clock" };
  const marca =
    estado === "running"
      ? '<span class="eval-dots" aria-label="En proceso">•••</span>'
      : estado === "skip"
        ? "—"
        : ico(simbolos[estado], "sm");

  return `<div class="step ${estado}"><span class="step-number">${marca}</span><strong>${nombre}</strong><small>${e(descripcion)}</small></div>`;
}


/**
 * El backend no distingue entre la espera y la ejecución:
 * ambas se presentan como un resultado en espera.
 */
function ejecucionPendiente(x) {
  if (x.analysisStatus !== "APROBADO") {
    return ["waiting", "En espera"];
  }

  return x.paused
    ? ["waiting", "Ejecución pendiente"]
    : ["running", "Esperando resultado…"];
}


function etapas(x) {
  const analisis = {
    PENDIENTE: ["waiting", "En espera de análisis"],
    EN_ANALISIS: ["running", "Analizando código…"],
    APROBADO: ["done", "Quality Gate aprobado"],
    RECHAZADO: [
      "fail",
      rechazoConfirmado(x) ? "Quality Gate rechazado" : "Análisis rechazado",
    ],
    ERROR: ["fail", "Análisis no completado"],
  }[x.analysisStatus] ?? ["waiting", "Estado desconocido"];

  const ejecucion = {
    PENDIENTE: ejecucionPendiente(x),
    NO_EJECUTADA: ["skip", "No ejecutado"],
    APROBADA: ["done", "Verificación aprobada"],
    RECHAZADA: ["fail", "Verificación fallida"],
    ERROR: ["fail", "Ejecución no completada"],
  }[x.exec] ?? ["waiting", "Estado desconocido"];

  const resultado = {
    PENDIENTE: ["waiting", "Pendiente"],
    APROBADA: ["done", "Aprobada"],
    RECHAZADA: ["fail", "Rechazada"],
    ERROR: ["fail", "Error"],
  }[x.result] ?? ["waiting", "Estado desconocido"];

  return (
    etapa("Script recibido", "done", "Archivo registrado") +
    etapa("Análisis estático", ...analisis) +
    etapa("Entorno aislado", ...ejecucion) +
    etapa("Resultado final", ...resultado)
  );
}


function aviso(x) {
  if (x.result === "APROBADA") {
    return `<div class="result-banner ok">${ico("check")}<div><strong>Solución aprobada</strong>
      <div class="small">La solución superó el análisis estático y las verificaciones del entorno aislado.</div></div></div>`;
  }

  if (x.result === "RECHAZADA" || x.result === "ERROR") {
    const titulo =
      x.result === "ERROR" ? "Evaluación no completada" : "Solución rechazada";

    return `<div class="result-banner fail">${ico(x.result === "ERROR" ? "warn" : "x")}<div><strong>${titulo}</strong>
      <div class="small">${e(motivo(x))}</div></div></div>`;
  }

  if (!evaluacionEnCurso(x)) {
    return `<div class="notice">${ico("info")}<span>El análisis estático fue aprobado. La ejecución dinámica aún no está habilitada para este incidente.</span></div>`;
  }

  if (x.paused) {
    return `<div class="notice warn">${ico("clock")}<span>La evaluación continúa pendiente y la actualización automática se detuvo.</span>
      <button class="btn secondary sm" data-action="view-result" data-id="${e(x.id)}">Actualizar</button></div>`;
  }

  const progreso =
    x.analysisStatus === "APROBADO"
      ? "El análisis estático fue aprobado. Esperando el resultado del entorno aislado…"
      : "Evaluación en curso…";

  return `<div class="notice">${ico("clock")}<span>${progreso}</span></div>`;
}


function accionNuevoEnvio(x) {
  return x.result === "RECHAZADA" && !x.incidentSolved
    ? `<button class="btn primary" type="button" data-action="go-submit" data-id="${e(x.incidentId)}">${ico("send")}Presentar nueva solución</button>`
    : "";
}


export function resultDetail() {
  const x = solution(S.solutionId);

  if (!x) {
    return '<div class="notice warn">La evaluación solicitada no está disponible.</div>';
  }

  const identificador = formatoSolucion(x.id);

  return (
    breadcrumbs([
      { name: "Mis evaluaciones", page: "results" },
      { name: identificador },
    ]) +
    pageHeader(
      "Resultado de evaluación",
      `${identificador} · ${x.incident}`,
      accionNuevoEnvio(x),
    ) +
    pan(
      `<h2 class="h2">Estado de la evaluación</h2>
      <div class="steps" role="status" aria-live="polite">${etapas(x)}</div>
      ${aviso(x)}`,
      "panel-pad",
    ) +
    `<div class="cols-equal mt-22">${pan(
      `<h2 class="h2">Información del envío</h2>
      <div class="mt-16">${kv("Solución", `<span class="pill-id">${e(identificador)}</span>`)}${kv("Incidente", e(x.incident))}${kv("Fecha de envío", e(dateTime(x.date)))}${kv("Fecha de evaluación", e(dateTime(x.evaluated)))}</div>`,
      "panel-pad",
    )}${pan(resumenTecnico(x), "panel-pad")}</div>` +
    seccionSonarQube(x)
  );
}

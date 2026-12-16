/**
 * Presentación de evaluaciones de SecureAudit.
 *
 * Reúne las etiquetas, el resumen técnico y los hallazgos que
 * comparten las vistas del analista y del auditor.
 */

import { ico } from "./iconos.js";
import {
  codigoDuplicado,
  complejidadCiclomatica,
} from "./metricas.js";
import {
  e,
  statusTag,
  pan,
  titlebar,
  kv,
  stats,
} from "./comunes.js";


const ANALISIS = {
  PENDIENTE: "Pendiente",
  EN_ANALISIS: "En análisis",
  APROBADO: "Aprobado",
  RECHAZADO: "Rechazado",
  ERROR: "Error",
};

const EJECUCION = {
  PENDIENTE: "Pendiente",
  NO_EJECUTADA: "No ejecutada",
  APROBADA: "Aprobada",
  RECHAZADA: "Rechazada",
  ERROR: "Error",
};

const RESULTADO = {
  PENDIENTE: "Pendiente",
  APROBADA: "Aprobada",
  RECHAZADA: "Rechazada",
  ERROR: "Error",
};

const TIPOS = {
  BUG: "Bug",
  VULNERABILITY: "Vulnerabilidad",
  CODE_SMELL: "Code smell",
};

const SEVERIDADES = {
  BLOCKER: ["Bloqueante", "red"],
  CRITICAL: ["Crítica", "red"],
  MAJOR: ["Mayor", "orange"],
  MINOR: ["Menor", "gray"],
  INFO: ["Informativa", "gray"],
};

const METRICAS = {
  bugs: "Bugs",
  vulnerabilities: "Vulnerabilidades",
  code_smells: "Code smells",
};


function etiqueta(nombres, estado) {
  const texto = nombres[estado] ?? "Desconocido";

  if (estado === "ERROR") {
    return `<span class="tag red">${ico("warn", "sm")}${e(texto)}</span>`;
  }

  if (estado === "NO_EJECUTADA") {
    return `<span class="tag gray">${e(texto)}</span>`;
  }

  return statusTag(texto);
}


export function etiquetaAnalisis(x) {
  return etiqueta(ANALISIS, x.analysisStatus);
}


export function etiquetaEjecucion(x) {
  return etiqueta(EJECUCION, x.exec);
}


export function etiquetaResultado(x) {
  return etiqueta(RESULTADO, x.result);
}


/**
 * Indica si el análisis estático terminó con un veredicto
 * que SonarQube puede detallar.
 */
export function analisisConcluido(x) {
  return ["APROBADO", "RECHAZADO"].includes(x.analysisStatus);
}


/**
 * Indica si la evaluación puede cambiar sin intervención
 * del analista.
 *
 * Una solución aprobada por el análisis estático espera
 * la ejecución dinámica, sea cual sea su incidente.
 */
export function evaluacionEnCurso(x) {
  return (
    x.result === "PENDIENTE" &&
    ["PENDIENTE", "EN_ANALISIS", "APROBADO"].includes(
      x.analysisStatus
    )
  );
}


/**
 * Indica si SonarQube confirma que el rechazo se debe
 * al Quality Gate. Otras causas no se registran.
 */
export function rechazoConfirmado(x) {
  return (
    x.analysisStatus === "RECHAZADO" &&
    x.analysis?.quality_gate === "ERROR"
  );
}


export function motivo(x) {
  if (x.analysisStatus === "ERROR") {
    return "No fue posible completar el análisis estático. Este estado no califica la solución.";
  }

  if (x.exec === "RECHAZADA") {
    return "La solución no superó las verificaciones del entorno aislado.";
  }

  if (x.exec === "ERROR") {
    return "No fue posible completar la ejecución en el entorno aislado. Este estado no califica la solución.";
  }

  if (!rechazoConfirmado(x)) {
    return "La solución no superó el análisis estático.";
  }

  const condiciones = x.analysis.condiciones
    .map((c) => `${METRICAS[c.metrica] ?? c.metrica}: ${c.valor} (máximo ${c.umbral})`)
    .join(" · ");

  return `Etapa: análisis estático (Quality Gate). ${condiciones}`;
}


function qualityGate(x) {
  if (x.analysisStatus === "APROBADO") {
    return statusTag("Aprobado");
  }

  if (rechazoConfirmado(x)) {
    return statusTag("Rechazado");
  }

  return ["PENDIENTE", "EN_ANALISIS"].includes(x.analysisStatus)
    ? statusTag("Pendiente")
    : "No disponible";
}


export function resumenTecnico(x, titulo = "Resumen técnico") {
  const metricas = x.analysis?.metricas ?? {};
  const rechazo =
    x.analysisStatus === "RECHAZADO"
      ? "Análisis estático"
      : x.exec === "RECHAZADA"
        ? "Ejecución y verificaciones"
        : x.result === "PENDIENTE"
          ? "Por determinar"
          : "No aplica";
  const lineas =
    metricas.ncloc === undefined
      ? ""
      : kv("Líneas de código", e(metricas.ncloc));

  // Mientras se analiza o se consulta, aún pueden obtenerse.
  const enEspera =
    x.analysis === undefined && x.analysisStatus !== "ERROR";
  const calidad = enEspera
    ? ""
    : kv("Complejidad ciclomática", complejidadCiclomatica(metricas.complexity)) +
      kv("Código duplicado", codigoDuplicado(metricas.duplicated_lines_density));

  return `<h2 class="h2">${titulo}</h2>
      <div class="mt-16">${kv("Análisis estático", etiquetaAnalisis(x))}${kv("Quality Gate", qualityGate(x))}${kv("Ejecución", etiquetaEjecucion(x))}${kv("Resultado final", etiquetaResultado(x))}${kv("Etapa de rechazo", e(rechazo))}${lineas}${calidad}</div>`;
}


function tablaHallazgos(analisis) {
  if (!analisis.hallazgos.length) {
    return '<div class="empty">SonarQube no registró hallazgos.</div>';
  }

  const filas = analisis.hallazgos
    .map((x) => {
      const [severidad, color] = SEVERIDADES[x.severidad] ?? [
        x.severidad,
        "gray",
      ];

      return `<tr><td class="nowrap">${e(x.linea ?? "—")}</td><td><span class="tag ${color}">${e(severidad)}</span></td><td>${e(TIPOS[x.tipo] ?? x.tipo)}</td><td><span class="pill-id">${e(x.regla)}</span></td><td>${e(x.mensaje)}</td></tr>`;
    })
    .join("");

  return `<div class="table-wrap">
      <table class="data-table">
      <thead>
      <tr><th>Línea</th><th>Severidad</th><th>Tipo</th><th>Regla</th><th>Hallazgo</th></tr></thead>
      <tbody>${filas}</tbody></table></div>`;
}


export function seccionSonarQube(x) {
  if (!analisisConcluido(x)) {
    return "";
  }

  if (x.analysis === undefined) {
    return `<div class="notice mt-22" role="status">${ico("clock")}<span>Consultando métricas y hallazgos…</span></div>`;
  }

  if (x.analysis === null) {
    return `<div class="notice warn mt-22">${ico("info")}<span>Las métricas y los hallazgos de SonarQube no están disponibles para esta solución.</span></div>`;
  }

  const { metricas, hallazgos, total_hallazgos: total } = x.analysis;
  const cantidad =
    total > hallazgos.length
      ? `${hallazgos.length} de ${total} hallazgos`
      : `${total} hallazgos`;

  return `<div class="mt-22">${stats([
    { label: "Bugs", value: metricas.bugs ?? "—", icon: "warn", cls: "red" },
    { label: "Vulnerabilidades", value: metricas.vulnerabilities ?? "—", icon: "lock", cls: "red" },
    { label: "Code smells", value: metricas.code_smells ?? "—", icon: "code", cls: "purple" },
    { label: "Security hotspots", value: metricas.security_hotspots ?? "—", icon: "eye" },
  ])}</div>${pan(
    `<div class="table-top">${titlebar("Hallazgos de SonarQube")}<span class="muted small">${cantidad}</span></div>
      ${tablaHallazgos(x.analysis)}`,
  )}`;
}

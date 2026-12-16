/**
 * Consulta de los incidentes y soluciones que supervisa
 * el auditor.
 *
 * Actualiza el estado de la interfaz con las respuestas
 * de la API.
 */

import {
  S,
  establecerEvaluaciones,
  guardarEvaluacion,
} from "../../estado.js";
import {
  MAXIMO_REGISTROS,
  consultarAprobaciones,
  consultarAnalisisSolucion,
  consultarSolucion,
  consultarSoluciones,
  incident,
  solution,
} from "../../api/cliente.js";
import { nav, render } from "../../navegacion.js";


/**
 * Recupera todas las soluciones, página por página.
 */
export async function cargarSoluciones() {
  const registros = new Map();
  let pagina;
  let desplazamiento = 0;

  do {
    pagina = await consultarSoluciones(desplazamiento);

    if (!Array.isArray(pagina)) {
      throw new Error("Soluciones inválidas.");
    }

    // Un envío simultáneo puede repetir registros entre páginas.
    pagina.forEach((registro) =>
      registros.set(registro.id_solucion, registro)
    );
    desplazamiento += pagina.length;

  } while (pagina.length === MAXIMO_REGISTROS);

  establecerEvaluaciones([...registros.values()]);
}


/**
 * Agrega a un incidente sus soluciones aprobadas.
 *
 * El servidor cuenta los analistas: los nombres no permiten
 * distinguirlos.
 */
export async function cargarAprobaciones(id) {
  const respuesta = await consultarAprobaciones(id);

  if (
    !Number.isSafeInteger(respuesta?.analistas_aprobados) ||
    !Array.isArray(respuesta.aprobaciones)
  ) {
    throw new Error("Aprobaciones inválidas.");
  }

  Object.assign(incident(id), {
    solvedBy: respuesta.analistas_aprobados,
    approvals: respuesta.aprobaciones.map((registro) => ({
      id: String(registro.id_solucion),
      analyst: registro.analista ?? "",
      evaluated: registro.fecha_evaluacion,
      result: registro.resultado,
    })),
  });
}


/**
 * Abre el detalle de una solución y después solicita
 * sus métricas y hallazgos.
 *
 * @param {string} id Identificador de la solución.
 * @param {Function} alFallar Recibe los errores posteriores.
 */
export async function abrirSolucion(id, alFallar) {
  const detalle = await consultarSolucion(id);

  guardarEvaluacion(detalle.evaluacion, {
    hash: detalle.sha256,
    codeStatus: detalle.estado_codigo,
    code: detalle.codigo,
  });
  S.solutionId = id;

  await nav("solutionAdmin");

  // Continúa en segundo plano para no bloquear la interfaz.
  cargarAnalisis(id).catch(alFallar);
}


async function cargarAnalisis(id) {
  const abierta = solution(id);

  if (
    !["APROBADO", "RECHAZADO"].includes(abierta.analysisStatus)
  ) {
    return;
  }

  let analisis = null;

  try {
    analisis = await consultarAnalisisSolucion(id);

  } catch (error) {
    if (error.estado === 401) {
      throw error;
    }
  }

  abierta.analysis = analisis;

  if (
    S.page === "solutionAdmin" &&
    S.solutionId === id &&
    solution(id) === abierta
  ) {
    await render();
  }
}

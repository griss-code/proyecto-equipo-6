/**
 * Consulta y seguimiento de las evaluaciones del analista.
 *
 * Actualiza el estado de la interfaz con las respuestas de la
 * API. Ningún estado se calcula ni se anticipa en el navegador.
 */

import {
  S,
  establecerEvaluaciones,
  guardarEvaluacion,
} from "../../estado.js";
import {
  consultarAnalisis,
  consultarEvaluacion,
  consultarEvaluaciones,
  solution,
} from "../../api/cliente.js";
import {
  analisisConcluido,
  evaluacionEnCurso,
} from "../../componentes/evaluaciones.js";
import { nav, render } from "../../navegacion.js";


const INTERVALO_INICIAL = 3000;
const INTERVALO_PROLONGADO = 10000;

// Las consultas mantienen activa la sesión: se limita su duración
// para no impedir el cierre por inactividad.
const CONSULTAS_INICIALES = 20;
const CONSULTAS_MAXIMAS = 70;

// Identifica el seguimiento vigente y descarta los anteriores.
let seguimiento = 0;


export async function cargarEvaluaciones() {
  const registros = await consultarEvaluaciones();

  if (!Array.isArray(registros)) {
    throw new Error("Evaluaciones inválidas.");
  }

  establecerEvaluaciones(registros);
}


/**
 * Abre el detalle de una solución y sigue su progreso.
 *
 * @param {string} id Identificador de la solución.
 * @param {Function} alFallar Recibe los errores posteriores.
 */
export async function abrirEvaluacion(id, alFallar) {
  seguimiento += 1;
  const actual = seguimiento;

  guardarEvaluacion(await consultarEvaluacion(id));
  S.solutionId = id;

  await nav("result");

  // Continúa en segundo plano para no bloquear la interfaz.
  seguirEvaluacion(id, actual).catch((error) => {
    if (vigente(id, actual)) {
      alFallar(error);
    }
  });
}


function vigente(id, actual) {
  return (
    actual === seguimiento &&
    S.role === "analyst" &&
    S.page === "result" &&
    S.solutionId === id
  );
}


async function seguirEvaluacion(id, actual) {
  let consultas = 0;

  while (vigente(id, actual)) {
    const anterior = solution(id);

    // Las métricas se muestran sin esperar la ejecución dinámica.
    if (
      analisisConcluido(anterior) &&
      anterior.analysis === undefined
    ) {
      await cargarAnalisis(id, actual);
      continue;
    }

    if (!evaluacionEnCurso(anterior)) {
      return;
    }

    if (consultas === CONSULTAS_MAXIMAS) {
      anterior.paused = true;
      await render();
      return;
    }

    const intervalo =
      consultas < CONSULTAS_INICIALES
        ? INTERVALO_INICIAL
        : INTERVALO_PROLONGADO;

    await new Promise((resolver) =>
      setTimeout(resolver, intervalo)
    );

    if (!vigente(id, actual)) {
      return;
    }

    const registro = await consultarEvaluacion(id);

    if (!vigente(id, actual)) {
      return;
    }

    consultas += 1;
    guardarEvaluacion(registro, { analysis: anterior.analysis });

    if (cambioEstado(anterior, solution(id))) {
      await render();
    }
  }
}


function cambioEstado(anterior, reciente) {
  return ["analysisStatus", "exec", "result"].some(
    (campo) => anterior[campo] !== reciente[campo]
  );
}


async function cargarAnalisis(id, actual) {
  let analisis = null;

  try {
    analisis = await consultarAnalisis(id);

  } catch (error) {
    if (error.estado === 401) {
      throw error;
    }
  }

  if (vigente(id, actual)) {
    solution(id).analysis = analisis;
    await render();
  }
}

/**
 * Estado de la aplicación SecureAudit.
 *
 * Conserva exclusivamente en memoria la información
 * necesaria para representar la interfaz.
 *
 * Las credenciales y los identificadores de sesión
 * no se almacenan en el estado de JavaScript.
 */

function estadoInicial() {
  return {
    usuario: null,
    role: null,
    page: "login",

    incidents: [],
    solutions: [],
    categories: [],
    statistics: null,

    incidentId: null,
    solutionId: null,

    search: "",
    reviewSearch: "",

    scenario: null,
    report: null,

    reportOptions: {
      incidents: [],
      analysts: [],
    },

    reportFilters: {
      incident: "",
      analyst: "",
      status: "",
    },
  };
}

export const S = estadoInicial();

/**
 * Correspondencia entre los roles del backend
 * y los identificadores utilizados por la interfaz.
 */
const ROLES = new Map([
  ["Auditor", "auditor"],
  ["Analista", "analyst"],
]);

/**
 * Establece la identidad autenticada por el servidor.
 */
export function establecerSesion(usuario) {
  if (
    !usuario ||
    typeof usuario !== "object" ||
    !Number.isSafeInteger(usuario.id_usuario) ||
    usuario.id_usuario <= 0 ||
    typeof usuario.nombre !== "string" ||
    !usuario.nombre.trim() ||
    typeof usuario.nombre_usuario !== "string" ||
    !usuario.nombre_usuario.trim() ||
    !ROLES.has(usuario.rol)
  ) {
    throw new Error(
      "La identidad recibida es inválida."
    );
  }

  limpiarSesion();

  S.usuario = Object.freeze({
    id_usuario: usuario.id_usuario,
    nombre: usuario.nombre,
    nombre_usuario: usuario.nombre_usuario,
    rol: usuario.rol,
  });

  S.role = ROLES.get(usuario.rol);
  S.page = "home";
}

/**
 * Elimina la información de la sesión anterior.
 */
export function limpiarSesion() {
  Object.assign(S, estadoInicial());
}

/**
 * Obtiene el nombre del usuario autenticado.
 */
export function currentName() {
  return S.usuario?.nombre ?? "";
}

/**
 * Obtiene el rol proporcionado por el servidor.
 */
export function currentRole() {
  return S.usuario?.rol ?? "";
}

/**
 * Adapta una evaluación recibida de la API.
 */
function adaptarEvaluacion(registro) {
  if (
    !registro ||
    !Number.isSafeInteger(registro.id_solucion) ||
    registro.id_solucion <= 0
  ) {
    throw new Error("Evaluación inválida.");
  }

  return {
    id: String(registro.id_solucion),
    incidentId: String(registro.id_incidente),
    incident: registro.incidente ?? "",
    incidentSolved: registro.incidente_solucionado === true,
    analyst: registro.analista ?? "",
    stride: registro.categoria ?? "",
    date: registro.fecha_envio,
    evaluated: registro.fecha_evaluacion,
    analysisStatus: registro.analisis_estatico,
    exec: registro.ejecucion,
    result: registro.resultado,
  };
}

/**
 * Indicadores que recibe cada rol en su pantalla de inicio.
 */
const ESTADISTICAS = {
  analyst: {
    available: "incidentes_disponibles",
    submitted: "soluciones_enviadas",
    approved: "evaluaciones_aprobadas",
    rejected: "evaluaciones_rechazadas",
  },

  auditor: {
    registered: "incidentes_registrados",
    received: "soluciones_recibidas",
    approved: "evaluaciones_aprobadas",
    rejected: "evaluaciones_rechazadas",
  },
};

/**
 * Conserva las estadísticas calculadas por el servidor.
 */
export function establecerEstadisticas(registro) {
  const estadisticas = Object.fromEntries(
    Object.entries(ESTADISTICAS[S.role]).map(
      ([nombre, campo]) => [nombre, registro?.[campo]]
    )
  );

  if (
    !Object.values(estadisticas).every(
      (valor) => Number.isSafeInteger(valor) && valor >= 0
    )
  ) {
    throw new Error("Estadísticas inválidas.");
  }

  S.statistics = estadisticas;
}

/**
 * Conserva un reporte y los criterios con que se generó.
 *
 * Comprueba que el resumen corresponda a las evaluaciones
 * recibidas.
 */
export function establecerReporte(registro, criterios) {
  const { resumen, evaluaciones } = registro ?? {};

  if (!resumen || !Array.isArray(evaluaciones)) {
    throw new Error("Reporte inválido.");
  }

  const contar = (resultado) =>
    evaluaciones.filter((x) => x.resultado === resultado).length;

  if (
    resumen.recibidas !== evaluaciones.length ||
    resumen.aprobadas !== contar("APROBADA") ||
    resumen.rechazadas !== contar("RECHAZADA") ||
    resumen.pendientes !== contar("PENDIENTE") ||
    resumen.errores !== contar("ERROR")
  ) {
    throw new Error("Reporte inconsistente.");
  }

  S.report = {
    filters: criterios,
    generated: new Date(),
    summary: {
      received: resumen.recibidas,
      approved: resumen.aprobadas,
      rejected: resumen.rechazadas,
      pending: resumen.pendientes,
      error: resumen.errores,
    },
    rows: evaluaciones.map(adaptarEvaluacion),
  };
  S.reportFilters = criterios;
}

/**
 * Sustituye las evaluaciones conservadas.
 */
export function establecerEvaluaciones(registros) {
  S.solutions = registros.map(adaptarEvaluacion);
}

/**
 * Conserva una evaluación y sus datos adicionales.
 */
export function guardarEvaluacion(registro, adicionales = {}) {
  const evaluacion = {
    ...adaptarEvaluacion(registro),
    ...adicionales,
  };
  const posicion = S.solutions.findIndex(
    (elemento) => elemento.id === evaluacion.id
  );

  if (posicion >= 0) {
    S.solutions[posicion] = evaluacion;
  } else {
    S.solutions.unshift(evaluacion);
  }
}

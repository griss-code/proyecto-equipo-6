/**
 * Consulta de los reportes del auditor.
 *
 * Solicita los criterios y los resultados a la API y los
 * conserva en el estado de la interfaz.
 */

import { S, establecerReporte } from "../../estado.js";
import {
  consultarCriteriosReporte,
  consultarReporte,
} from "../../api/cliente.js";


function opcionesValidas(registros) {
  return (
    Array.isArray(registros) &&
    registros.every(
      (registro) =>
        Number.isSafeInteger(registro?.id) &&
        registro.id > 0 &&
        typeof registro.nombre === "string"
    )
  );
}


/**
 * Recupera los incidentes y analistas seleccionables.
 */
export async function cargarCriterios() {
  const respuesta = await consultarCriteriosReporte();

  if (
    !opcionesValidas(respuesta?.incidentes) ||
    !opcionesValidas(respuesta.analistas)
  ) {
    throw new Error("Criterios inválidos.");
  }

  S.reportOptions = {
    incidents: respuesta.incidentes,
    analysts: respuesta.analistas,
  };
}


/**
 * Genera el reporte con los criterios del formulario.
 */
export async function generarReporte(formulario) {
  const criterios = {
    incident: formulario.elements["report-incident"].value,
    analyst: formulario.elements["report-analyst"].value,
    status: formulario.elements["report-status"].value,
  };

  establecerReporte(
    await consultarReporte(criterios),
    criterios
  );
}

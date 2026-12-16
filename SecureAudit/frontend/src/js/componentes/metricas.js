/**
 * Presentación de las métricas de SonarQube.
 *
 * La comparten las vistas del analista y del auditor. Las
 * interpretaciones son informativas: no intervienen en el
 * Quality Gate ni en el resultado de la evaluación.
 */

import { ico } from "./iconos.js";
import { e } from "./comunes.js";


const NO_DISPONIBLE = "No disponible";

/**
 * Escala orientativa de SecureAudit: límite superior,
 * rango, categoría y color.
 */
const COMPLEJIDAD = [
  [10, "1–10", "Baja", "green"],
  [20, "11–20", "Moderada", "yellow"],
  [50, "21–50", "Alta", "orange"],
  [Infinity, "51 o más", "Muy alta", "red"],
];


/**
 * Agrega a un valor una explicación desplegable.
 */
function conInformacion(valor, titulo, explicacion) {
  return `<details class="metric-info">
      <summary aria-label="Información sobre ${e(titulo)}" title="Más información">${valor}${ico("info", "sm")}</summary>
      <div class="metric-help">${explicacion}</div></details>`;
}


function interpretarComplejidad(valor) {
  const cantidad = Number(valor);

  if (!Number.isInteger(cantidad) || cantidad < 1) {
    return e(valor);
  }

  const [, , categoria, color] = COMPLEJIDAD.find(
    ([limite]) => cantidad <= limite
  );

  return `<span class="tag ${color}">${e(valor)} — ${categoria}</span>`;
}


export function complejidadCiclomatica(valor) {
  const rangos = COMPLEJIDAD.map(
    ([, rango, categoria, color]) =>
      `<li><span class="tag ${color}">${rango}: ${categoria}</span></li>`
  ).join("");

  return conInformacion(
    valor === undefined ? NO_DISPONIBLE : interpretarComplejidad(valor),
    "la complejidad ciclomática",
    `<ul>${rangos}</ul><p>La complejidad ciclomática no tiene un máximo fijo. Esta escala es orientativa y propia de SecureAudit; no es una clasificación oficial de SonarQube ni afecta el resultado.</p>`
  );
}


export function codigoDuplicado(valor) {
  return conInformacion(
    valor === undefined ? NO_DISPONIBLE : e(`${valor} %`),
    "el código duplicado",
    "<p>Porcentaje de líneas involucradas en bloques de código duplicados detectados por SonarQube. No representa una comparación entre las soluciones de distintos analistas.</p>"
  );
}

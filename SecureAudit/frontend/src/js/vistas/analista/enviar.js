/**
 * Vista de envío de soluciones para el analista.
 */

import { S } from "../../estado.js";
import { incident } from "../../api/cliente.js";
import { ico } from "../../componentes/iconos.js";
import {
  e,
  formatoIncidente,
  strideTag,
  pageHeader,
  pan,
  kv,
  fileField,
  breadcrumbs,
} from "../../componentes/comunes.js";


export function submit() {
  const x = incident(S.incidentId);

  if (!x || !x.published) {
    return `
      <div class="notice warn" role="alert">
        ${ico("warn")}
        El incidente solicitado no está disponible.
      </div>
    `;
  }

  const identificador = formatoIncidente(x.id);

  return (
    breadcrumbs([
      { name: "Catálogo", page: "catalog" },
      { name: identificador, page: "incident" },
      { name: "Presentar solución" },
    ]) +
    pageHeader(
      "Presentar solución",
      "Selecciona el script Python que corrige el incidente elegido.",
    ) +
    `<div>${pan(`
      <div class="panel-pad">
        <h2 class="h2">Script de remediación</h2>

        <div class="mt-22">
          ${kv("Incidente", e(x.name))}
          ${kv("ID", `<span class="pill-id">${e(identificador)}</span>`)}
          ${kv("Categoría", strideTag(x.stride))}
          ${kv(
            "Entradas de prueba",
            `<span class="preserve-lines">${e(x.testInputs || "No especificadas")}</span>`,
          )}
          ${kv(
            "Salida esperada",
            `<span class="mono">${e(x.expected || "No definida")}</span>`,
          )}
        </div>

        <form id="submit-solution-form" class="mt-22">
          ${fileField(
            "Archivo Python de la solución *",
            "solution-file",
            "Formato admitido: .py. Tamaño máximo: 256 KiB.",
          )}

          <p
            class="form-error"
            id="submit-error"
            role="alert"
            aria-live="polite">
          </p>

          <button
            id="submit-solution-button"
            class="btn primary"
            type="submit">
            ${ico("send")}
            Enviar solución
          </button>
        </form>
      </div>
    `)}</div>`
  );
}

/**
 * Pantalla de inicio del auditor.
 *
 * Presenta los indicadores calculados por el servidor
 * para las soluciones de todos los analistas.
 */

import { S } from "../../estado.js";
import { pageHeader, stats } from "../../componentes/comunes.js";


export function dashAuditor() {
  // Si no pudieron consultarse, no se muestran valores en cero.
  const valor = (nombre) => S.statistics?.[nombre] ?? "—";

  return (
    pageHeader(
      "Resumen de auditoría",
      "Incidentes registrados y resultados de las soluciones.",
    ) +
    stats([
      {
        label: "Incidentes registrados",
        value: valor("registered"),
        icon: "grid",
      },
      {
        label: "Evaluaciones rechazadas",
        value: valor("rejected"),
        icon: "x",
        cls: "red",
      },
      {
        label: "Soluciones recibidas",
        value: valor("received"),
        icon: "code",
      },
      {
        label: "Evaluaciones aprobadas",
        value: valor("approved"),
        icon: "check",
        cls: "green",
      },
    ])
  );
}

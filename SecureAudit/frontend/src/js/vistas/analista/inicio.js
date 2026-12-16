/**
 * Pantalla de inicio del analista.
 *
 * Presenta las estadísticas calculadas por el servidor
 * para el usuario autenticado.
 */

import { S, currentName } from "../../estado.js";
import { pageHeader, stats } from "../../componentes/comunes.js";


export function dashAnalyst() {
  // Si no pudieron consultarse, no se muestran valores en cero.
  const valor = (nombre) => S.statistics?.[nombre] ?? "—";

  return (
    pageHeader(
      `Te damos la bienvenida, ${currentName()}`,
      "Consulta los incidentes y el resultado de tus soluciones.",
    ) +
    stats([
      {
        label: "Incidentes disponibles",
        value: valor("available"),
        icon: "grid",
      },
      {
        label: "Soluciones enviadas",
        value: valor("submitted"),
        icon: "upload",
        cls: "purple",
      },
      {
        label: "Evaluaciones aprobadas",
        value: valor("approved"),
        icon: "check",
        cls: "green",
      },
      {
        label: "Evaluaciones rechazadas",
        value: valor("rejected"),
        icon: "x",
        cls: "red",
      },
    ])
  );
}

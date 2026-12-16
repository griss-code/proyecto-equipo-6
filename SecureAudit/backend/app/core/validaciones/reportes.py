"""
Criterios de los reportes de evaluaciones de SecureAudit.

Define los resultados finales admitidos y valida los filtros antes de
consultar PostgreSQL.
"""

from dataclasses import dataclass
from enum import StrEnum


ID_MAXIMO_BIGINT = 9223372036854775807


class ResultadoFinal(StrEnum):
    """
    Resultado final de una solución.

    Es independiente del análisis estático: una solución con el
    análisis aprobado puede terminar rechazada.
    """

    APROBADA = "APROBADA"
    RECHAZADA = "RECHAZADA"
    PENDIENTE = "PENDIENTE"
    ERROR = "ERROR"


@dataclass(frozen=True)
class CriteriosReporte:
    """
    Filtros de un reporte. None consulta todos los registros.

    Raises:
        ValueError: Si un identificador o el resultado es inválido.
    """

    id_incidente: int | None = None
    id_analista: int | None = None
    resultado: ResultadoFinal | None = None

    def __post_init__(self) -> None:
        for identificador in (self.id_incidente, self.id_analista):
            if identificador is not None and (
                type(identificador) is not int
                or not 1 <= identificador <= ID_MAXIMO_BIGINT
            ):
                raise ValueError("El identificador es inválido.")

        if self.resultado is not None and not isinstance(
            self.resultado, ResultadoFinal,
        ):
            raise ValueError("El resultado es inválido.")

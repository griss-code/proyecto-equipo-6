"""
Estados del análisis estático de las soluciones.

Define los valores almacenados en la tabla evaluacion y la
correspondencia entre el estado del análisis, la etapa de
ejecución y el resultado general de la evaluación.
"""

from enum import StrEnum
from types import MappingProxyType
from typing import Mapping


class EstadoAnalisis(StrEnum):
    """
    Estados del análisis estático de una solución.

    PENDIENTE no se almacena: corresponde a una solución que aún
    no tiene una fila en la tabla evaluacion.
    """

    PENDIENTE = "PENDIENTE"
    EN_ANALISIS = "EN_ANALISIS"
    APROBADO = "APROBADO"
    RECHAZADO = "RECHAZADO"
    ERROR = "ERROR"


class EstadoEjecucion(StrEnum):
    """Estados de ejecución que puede asignar el análisis."""

    PENDIENTE = "PENDIENTE"
    NO_EJECUTADA = "NO_EJECUTADA"


class ResultadoEvaluacion(StrEnum):
    """Resultados generales que puede asignar el análisis."""

    PENDIENTE = "PENDIENTE"
    RECHAZADA = "RECHAZADA"
    ERROR = "ERROR"


# Un análisis aprobado no aprueba la evaluación: la solución queda
# pendiente de la etapa de ejecución.
DESENLACES: Mapping[
    EstadoAnalisis,
    tuple[EstadoEjecucion, ResultadoEvaluacion],
] = MappingProxyType({
    EstadoAnalisis.APROBADO: (
        EstadoEjecucion.PENDIENTE,
        ResultadoEvaluacion.PENDIENTE,
    ),
    EstadoAnalisis.RECHAZADO: (
        EstadoEjecucion.NO_EJECUTADA,
        ResultadoEvaluacion.RECHAZADA,
    ),
    EstadoAnalisis.ERROR: (
        EstadoEjecucion.NO_EJECUTADA,
        ResultadoEvaluacion.ERROR,
    ),
})

"""
Persistencia de la ejecución dinámica de soluciones.

El reclamo consiste en un bloqueo de la fila de evaluacion durante
toda la ejecución. Así no se necesita un estado intermedio: si el
trabajador se interrumpe, PostgreSQL libera la fila y la solución
continúa pendiente.
"""

from collections.abc import Collection
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.ejecuciones.modelos import ResultadoEjecucion


class ErrorEjecucionPerdida(Exception):
    """Indica que la evaluación ya no estaba pendiente."""


@dataclass(frozen=True)
class EjecucionReclamada:
    """Solución asignada al trabajador de ejecución."""

    id_evaluacion: int
    id_solucion: int
    id_incidente: int
    ruta: str = field(repr=False)
    sha256: str = field(repr=False)


RECLAMAR = text("""
    SELECT
        e.id_evaluacion,
        s.id_solucion,
        s.id_incidente,
        s.ruta,
        s.sha256
    FROM public.evaluacion AS e
    JOIN public.solucion AS s USING (id_solucion)
    WHERE e.analisis_estatico = 'APROBADO'
      AND e.ejecucion = 'PENDIENTE'
      AND e.resultado = 'PENDIENTE'
      AND s.id_incidente <> ALL(CAST(:excluidos AS bigint[]))
    ORDER BY e.fecha_evaluacion, e.id_evaluacion
    LIMIT 1
    FOR UPDATE OF e SKIP LOCKED
""")

# CURRENT_TIMESTAMP correspondería al inicio de la ejecución.
REGISTRAR = text("""
    UPDATE public.evaluacion
    SET ejecucion = :resultado,
        resultado = :resultado,
        fecha_evaluacion = clock_timestamp()
    WHERE id_evaluacion = :id_evaluacion
      AND analisis_estatico = 'APROBADO'
      AND ejecucion = 'PENDIENTE'
      AND resultado = 'PENDIENTE'
""")


def reclamar_ejecucion(
    conexion: Connection,
    excluidos: Collection[int] = (),
) -> EjecucionReclamada | None:
    """
    Bloquea la solución pendiente más antigua.

    Las filas bloqueadas por otro trabajador se omiten. El reclamo
    dura hasta el final de la transacción activa.

    Args:
        conexion: Conexión con una transacción activa.
        excluidos: Incidentes cuyo contrato no puede ejecutarse.

    Returns:
        Solución reclamada o None si no hay pendientes.

    Raises:
        SQLAlchemyError: Si ocurre un error en la base de datos.
    """
    registro = conexion.execute(
        RECLAMAR,
        {"excluidos": list(excluidos)},
    ).mappings().one_or_none()

    if registro is None:
        return None

    return EjecucionReclamada(**registro)


def registrar_ejecucion(
    conexion: Connection,
    ejecucion: EjecucionReclamada,
    resultado: ResultadoEjecucion,
) -> None:
    """
    Registra el resultado en la transacción del reclamo.

    Raises:
        ErrorEjecucionPerdida: Si ya no estaba pendiente.
        SQLAlchemyError: Si ocurre un error en la base de datos.
    """
    actualizacion = conexion.execute(
        REGISTRAR,
        {
            "resultado": resultado.value,
            "id_evaluacion": ejecucion.id_evaluacion,
        },
    )

    if actualizacion.rowcount != 1:
        raise ErrorEjecucionPerdida(
            "La evaluación ya no estaba pendiente."
        )

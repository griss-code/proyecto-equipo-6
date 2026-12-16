"""
Persistencia de las evaluaciones de soluciones de SecureAudit.

Permite reclamar soluciones pendientes, registrar el resultado de
su análisis estático y consultar su estado. La capa de servicios
controla las transacciones.

Una solución pendiente es la que no tiene una fila en evaluacion.
La restricción única sobre id_solucion garantiza que no pueda ser
reclamada dos veces.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.evaluaciones.analisis import (
    DESENLACES,
    EstadoAnalisis,
)


# Supera la suma de los tiempos máximos de un análisis, de modo que
# solo se recuperan reclamos de trabajadores interrumpidos.
MINUTOS_RECLAMO_ABANDONADO = 30

# Identificador arbitrario del bloqueo consultivo de los reclamos.
BLOQUEO_RECLAMOS = 7301001


class ErrorReclamoPerdido(Exception):
    """Indica que la evaluación ya no pertenece al trabajador."""


@dataclass(frozen=True)
class EvaluacionReclamada:
    """
    Representa una solución asignada a un trabajador.

    La fecha de reclamo identifica al titular: cambia cuando otro
    trabajador recupera la evaluación.
    """

    id_evaluacion: int
    id_solucion: int
    fecha_reclamo: datetime
    ruta: str = field(repr=False)
    sha256: str = field(repr=False)


BLOQUEAR_RECLAMOS = text("""
    SELECT pg_advisory_xact_lock(:bloqueo)
""")

RECUPERAR_ABANDONADA = text("""
    UPDATE public.evaluacion AS e
    SET fecha_evaluacion = CURRENT_TIMESTAMP
    FROM public.solucion AS s
    WHERE s.id_solucion = e.id_solucion
      AND e.id_evaluacion = (
          SELECT id_evaluacion
          FROM public.evaluacion
          WHERE analisis_estatico = 'EN_ANALISIS'
            AND fecha_evaluacion < CURRENT_TIMESTAMP
                - make_interval(mins => :minutos)
          ORDER BY fecha_evaluacion
          LIMIT 1
      )
    RETURNING
        e.id_evaluacion,
        e.id_solucion,
        e.fecha_evaluacion AS fecha_reclamo,
        s.ruta,
        s.sha256
""")

RECLAMAR_PENDIENTE = text("""
    WITH pendiente AS (
        SELECT s.id_solucion, s.ruta, s.sha256
        FROM public.solucion AS s
        WHERE NOT EXISTS (
            SELECT 1
            FROM public.evaluacion AS e
            WHERE e.id_solucion = s.id_solucion
        )
        ORDER BY s.fecha_envio, s.id_solucion
        LIMIT 1
    ),
    reclamada AS (
        INSERT INTO public.evaluacion (
            analisis_estatico,
            ejecucion,
            resultado,
            fecha_evaluacion,
            id_solucion
        )
        SELECT
            'EN_ANALISIS',
            'PENDIENTE',
            'PENDIENTE',
            CURRENT_TIMESTAMP,
            id_solucion
        FROM pendiente
        ON CONFLICT (id_solucion) DO NOTHING
        RETURNING id_evaluacion, id_solucion, fecha_evaluacion
    )
    SELECT
        r.id_evaluacion,
        r.id_solucion,
        r.fecha_evaluacion AS fecha_reclamo,
        p.ruta,
        p.sha256
    FROM reclamada AS r
    JOIN pendiente AS p USING (id_solucion)
""")

REGISTRAR_RESULTADO = text("""
    UPDATE public.evaluacion
    SET analisis_estatico = :analisis,
        ejecucion = :ejecucion,
        resultado = :resultado,
        fecha_evaluacion = CURRENT_TIMESTAMP
    WHERE id_evaluacion = :id_evaluacion
      AND analisis_estatico = 'EN_ANALISIS'
      AND fecha_evaluacion = :fecha_reclamo
""")

CONSULTAR_ESTADO = text("""
    SELECT e.analisis_estatico
    FROM public.solucion AS s
    LEFT JOIN public.evaluacion AS e USING (id_solucion)
    WHERE s.id_solucion = :id_solucion
""")


def reclamar_solucion(
    conexion: Connection,
) -> EvaluacionReclamada | None:
    """
    Asigna una solución al trabajador que realiza la consulta.

    Recupera primero los reclamos abandonados y después la solución
    pendiente más antigua. El bloqueo consultivo ordena a los
    trabajadores simultáneos hasta el final de la transacción; sin
    él, el segundo intentaría reclamar la misma fila y concluiría
    que no hay trabajo.

    Args:
        conexion: Conexión con una transacción activa, que debe
            confirmarse antes de iniciar el análisis.

    Returns:
        Evaluación reclamada o None si no hay soluciones.

    Raises:
        SQLAlchemyError: Si ocurre un error en la base de datos.
    """
    conexion.execute(
        BLOQUEAR_RECLAMOS,
        {"bloqueo": BLOQUEO_RECLAMOS},
    )

    registro = conexion.execute(
        RECUPERAR_ABANDONADA,
        {"minutos": MINUTOS_RECLAMO_ABANDONADO},
    ).mappings().one_or_none()

    if registro is None:
        registro = conexion.execute(
            RECLAMAR_PENDIENTE
        ).mappings().one_or_none()

    if registro is None:
        return None

    return EvaluacionReclamada(**registro)


def registrar_resultado(
    conexion: Connection,
    evaluacion: EvaluacionReclamada,
    estado: EstadoAnalisis,
) -> None:
    """
    Registra el estado final del análisis estático.

    Args:
        conexion: Conexión activa con la base de datos.
        evaluacion: Evaluación reclamada por el trabajador.
        estado: Estado final del análisis.

    Raises:
        ValueError: Si el estado no es final.
        ErrorReclamoPerdido: Si otro trabajador recuperó la
            evaluación, cuyo resultado no debe sobrescribirse.
        SQLAlchemyError: Si ocurre un error en la base de datos.
    """
    if estado not in DESENLACES:
        raise ValueError(
            "El estado del análisis no es final."
        )

    ejecucion, resultado = DESENLACES[estado]

    actualizacion = conexion.execute(
        REGISTRAR_RESULTADO,
        {
            "analisis": estado.value,
            "ejecucion": ejecucion.value,
            "resultado": resultado.value,
            "id_evaluacion": evaluacion.id_evaluacion,
            "fecha_reclamo": evaluacion.fecha_reclamo,
        },
    )

    if actualizacion.rowcount != 1:
        raise ErrorReclamoPerdido(
            "La evaluación ya no pertenece al trabajador."
        )


def obtener_estado_analisis(
    conexion: Connection,
    id_solucion: int,
) -> EstadoAnalisis | None:
    """
    Consulta el estado del análisis de una solución.

    Returns:
        Estado del análisis, PENDIENTE si aún no fue reclamada o
        None si la solución no existe.

    Raises:
        SQLAlchemyError: Si ocurre un error en la base de datos.
    """
    registro = conexion.execute(
        CONSULTAR_ESTADO,
        {"id_solucion": id_solucion},
    ).one_or_none()

    if registro is None:
        return None

    if registro[0] is None:
        return EstadoAnalisis.PENDIENTE

    return EstadoAnalisis(registro[0])

"""
Consulta de evaluaciones para los reportes de SecureAudit.

Reutiliza la consulta general de evaluaciones, para que los estados
de un reporte coincidan con los de la supervisión, y la restringe
mediante criterios parametrizados.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.validaciones.reportes import CriteriosReporte

from app.infraestructura.persistencia.soluciones import (
    CONSULTA_EVALUACIONES,
)


@dataclass(frozen=True)
class EvaluacionReporte:
    """Evaluación incluida en un reporte."""

    id_solucion: int
    id_incidente: int
    incidente: str
    categoria: str
    analista: str
    fecha_envio: datetime
    fecha_evaluacion: datetime | None
    analisis_estatico: str
    ejecucion: str
    resultado: str


@dataclass(frozen=True)
class OpcionReporte:
    """Incidente o analista disponible como criterio."""

    id: int
    nombre: str


def listar_evaluaciones_reporte(
    conexion: Connection,
    criterios: CriteriosReporte,
) -> list[EvaluacionReporte]:
    """
    Recupera las evaluaciones que cumplen todos los criterios.

    El filtro se aplica sobre el resultado final. Una solución sin
    evaluación registrada se considera pendiente.
    """
    resultado = conexion.execute(
        text(f"""
            SELECT
                r.id_solucion,
                r.id_incidente,
                r.incidente,
                c.nombre AS categoria,
                r.analista,
                r.fecha_envio,
                r.fecha_evaluacion,
                r.analisis_estatico,
                r.ejecucion,
                r.resultado
            FROM ({CONSULTA_EVALUACIONES}) AS r
            JOIN public.incidente AS i USING (id_incidente)
            JOIN public.categoria_stride AS c USING (id_categoria)
            WHERE (
                    CAST(:id_incidente AS BIGINT) IS NULL
                    OR r.id_incidente = :id_incidente
                )
              AND (
                    CAST(:id_analista AS BIGINT) IS NULL
                    OR r.id_analista = :id_analista
                )
              AND (
                    CAST(:resultado AS TEXT) IS NULL
                    OR r.resultado = :resultado
                )
            ORDER BY r.fecha_envio DESC,
                     r.id_solucion DESC
        """),
        {
            "id_incidente": criterios.id_incidente,
            "id_analista": criterios.id_analista,
            "resultado": (
                criterios.resultado.value
                if criterios.resultado is not None
                else None
            ),
        },
    )

    return [
        EvaluacionReporte(**registro)
        for registro in resultado.mappings().all()
    ]


def listar_incidentes_reporte(
    conexion: Connection,
) -> list[OpcionReporte]:
    """Recupera todos los incidentes registrados."""
    resultado = conexion.execute(
        text("""
            SELECT id_incidente AS id, nombre
            FROM public.incidente
            ORDER BY id_incidente
        """),
    )

    return [
        OpcionReporte(**registro)
        for registro in resultado.mappings().all()
    ]


def listar_analistas_reporte(
    conexion: Connection,
) -> list[OpcionReporte]:
    """
    Recupera los analistas y los autores de soluciones.

    Conserva a quien envió soluciones y después cambió de rol.
    """
    resultado = conexion.execute(
        text("""
            SELECT u.id_usuario AS id, u.nombre
            FROM public.usuario AS u
            JOIN public.rol AS r USING (id_rol)
            WHERE r.nombre = 'Analista'
               OR EXISTS (
                    SELECT 1
                    FROM public.solucion AS s
                    WHERE s.id_analista = u.id_usuario
               )
            ORDER BY u.nombre, u.id_usuario
        """),
    )

    return [
        OpcionReporte(**registro)
        for registro in resultado.mappings().all()
    ]

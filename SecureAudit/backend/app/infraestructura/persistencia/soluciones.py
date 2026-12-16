"""
Persistencia de soluciones enviadas a SecureAudit.

Permite registrar los metadatos del script proporcionado
por un analista y recuperar las soluciones almacenadas,
junto con el estado de su evaluación.

Las rutas se generan a partir del UUID proporcionado por
el repositorio seguro. La capa de servicios controla las
transacciones.
"""

import re

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.infraestructura.almacenamiento.integridad import (
    MetadatosScript,
)


ID_MAXIMO_BIGINT = 9223372036854775807

PATRON_SHA256 = re.compile(
    r"[0-9a-fA-F]{64}"
)


@dataclass(frozen=True)
class SolucionRegistrada:
    """Representa una solución almacenada."""

    id_solucion: int
    ruta: str
    sha256: str
    fecha_envio: datetime
    id_incidente: int
    id_analista: int


@dataclass(frozen=True)
class EvaluacionSolucion:
    """
    Representa una solución y el estado de su evaluación.

    Excluye la ruta y la huella del archivo. La fecha de
    evaluación es None mientras el análisis no ha terminado.
    """

    id_solucion: int
    id_evaluacion: int | None
    id_incidente: int
    id_analista: int
    analista: str
    incidente: str
    fecha_envio: datetime
    fecha_evaluacion: datetime | None
    analisis_estatico: str
    ejecucion: str
    resultado: str

    # Indica si su analista ya solucionó el incidente, con esta
    # solución o con otra.
    incidente_solucionado: bool = False


@dataclass(frozen=True)
class EstadisticasAnalista:
    """Resumen de la actividad de un analista."""

    incidentes_disponibles: int
    soluciones_enviadas: int
    evaluaciones_aprobadas: int
    evaluaciones_rechazadas: int


@dataclass(frozen=True)
class EstadisticasAuditoria:
    """Resumen de los incidentes y de todas las soluciones."""

    incidentes_registrados: int
    soluciones_recibidas: int
    evaluaciones_aprobadas: int
    evaluaciones_rechazadas: int


# Una solución sin fila en evaluacion está pendiente. Durante el
# análisis, fecha_evaluacion contiene la fecha del reclamo.
CONSULTA_EVALUACIONES = """
    SELECT
        s.id_solucion,
        e.id_evaluacion,
        s.id_incidente,
        s.id_analista,
        u.nombre AS analista,
        i.nombre AS incidente,
        s.fecha_envio,
        CASE
            WHEN e.analisis_estatico <> 'EN_ANALISIS'
            THEN e.fecha_evaluacion
        END AS fecha_evaluacion,
        COALESCE(e.analisis_estatico, 'PENDIENTE')
            AS analisis_estatico,
        COALESCE(e.ejecucion, 'PENDIENTE') AS ejecucion,
        COALESCE(e.resultado, 'PENDIENTE') AS resultado,
        EXISTS (
            SELECT 1
            FROM public.solucion AS propia
            JOIN public.evaluacion AS final USING (id_solucion)
            WHERE propia.id_incidente = s.id_incidente
              AND propia.id_analista = s.id_analista
              AND final.resultado = 'APROBADA'
        ) AS incidente_solucionado
    FROM public.solucion AS s
    JOIN public.incidente AS i USING (id_incidente)
    JOIN public.usuario AS u ON u.id_usuario = s.id_analista
    LEFT JOIN public.evaluacion AS e USING (id_solucion)
"""


def _validar_identificador(
    identificador: int,
    nombre: str,
) -> None:
    """
    Comprueba un identificador compatible con BIGINT.
    """

    if (
        type(identificador) is not int
        or not 1 <= identificador <= ID_MAXIMO_BIGINT
    ):
        raise ValueError(
            f"El identificador de {nombre} es inválido."
        )


def _validar_metadatos(
    metadatos: MetadatosScript,
) -> None:
    """
    Comprueba los metadatos del repositorio seguro.
    """

    if not isinstance(metadatos, MetadatosScript):
        raise TypeError(
            "Los metadatos de la solución son inválidos."
        )

    if (
        not isinstance(metadatos.identificador, UUID)
        or metadatos.identificador.version != 4
    ):
        raise ValueError(
            "El identificador del archivo es inválido."
        )

    if (
        not isinstance(metadatos.sha256, str)
        or not PATRON_SHA256.fullmatch(
            metadatos.sha256
        )
    ):
        raise ValueError(
            "La huella SHA-256 es inválida."
        )

    if (
        type(metadatos.tamano) is not int
        or metadatos.tamano <= 0
    ):
        raise ValueError(
            "El tamaño del archivo es inválido."
        )


def registrar_solucion(
    conexion: Connection,
    id_incidente: int,
    id_analista: int,
    metadatos: MetadatosScript,
) -> int:
    """
    Registra una solución enviada por un analista.

    Returns:
        Identificador generado por PostgreSQL.
    """

    _validar_identificador(
        id_incidente,
        "incidente",
    )

    _validar_identificador(
        id_analista,
        "analista",
    )

    _validar_metadatos(metadatos)

    consulta = text("""
        INSERT INTO public.solucion (
            ruta,
            sha256,
            fecha_envio,
            id_incidente,
            id_analista
        )
        VALUES (
            :ruta,
            :sha256,
            CURRENT_TIMESTAMP,
            :id_incidente,
            :id_analista
        )
        RETURNING id_solucion
    """)

    resultado = conexion.execute(
        consulta,
        {
            "ruta": (
                f"{metadatos.identificador}.py"
            ),
            "sha256": metadatos.sha256.lower(),
            "id_incidente": id_incidente,
            "id_analista": id_analista,
        },
    )

    return resultado.scalar_one()


def obtener_solucion_por_id(
    conexion: Connection,
    id_solucion: int,
) -> SolucionRegistrada | None:
    """
    Recupera una solución por su identificador.
    """

    _validar_identificador(
        id_solucion,
        "solución",
    )

    resultado = conexion.execute(
        text("""
            SELECT
                id_solucion,
                ruta,
                sha256,
                fecha_envio,
                id_incidente,
                id_analista
            FROM public.solucion
            WHERE id_solucion = :id_solucion
        """),
        {"id_solucion": id_solucion},
    )

    registro = resultado.mappings().one_or_none()

    if registro is None:
        return None

    return SolucionRegistrada(**registro)


def listar_soluciones_analista(
    conexion: Connection,
    id_analista: int,
) -> list[SolucionRegistrada]:
    """
    Recupera las soluciones pertenecientes a un analista.
    """

    _validar_identificador(
        id_analista,
        "analista",
    )

    resultado = conexion.execute(
        text("""
            SELECT
                id_solucion,
                ruta,
                sha256,
                fecha_envio,
                id_incidente,
                id_analista
            FROM public.solucion
            WHERE id_analista = :id_analista
            ORDER BY fecha_envio DESC,
                     id_solucion DESC
        """),
        {"id_analista": id_analista},
    )

    return [
        SolucionRegistrada(**registro)
        for registro
        in resultado.mappings().all()
    ]


def listar_evaluaciones_analista(
    conexion: Connection,
    id_analista: int,
    limite: int,
    desplazamiento: int,
) -> list[EvaluacionSolucion]:
    """
    Recupera una página de las evaluaciones de un analista.
    """

    _validar_identificador(
        id_analista,
        "analista",
    )

    resultado = conexion.execute(
        text(CONSULTA_EVALUACIONES + """
            WHERE s.id_analista = :id_analista
            ORDER BY s.fecha_envio DESC,
                     s.id_solucion DESC
            LIMIT :limite
            OFFSET :desplazamiento
        """),
        {
            "id_analista": id_analista,
            "limite": limite,
            "desplazamiento": desplazamiento,
        },
    )

    return [
        EvaluacionSolucion(**registro)
        for registro
        in resultado.mappings().all()
    ]


def listar_evaluaciones(
    conexion: Connection,
    limite: int,
    desplazamiento: int,
) -> list[EvaluacionSolucion]:
    """
    Recupera una página de las evaluaciones de todos los analistas.
    """

    resultado = conexion.execute(
        text(CONSULTA_EVALUACIONES + """
            ORDER BY s.fecha_envio DESC,
                     s.id_solucion DESC
            LIMIT :limite
            OFFSET :desplazamiento
        """),
        {
            "limite": limite,
            "desplazamiento": desplazamiento,
        },
    )

    return [
        EvaluacionSolucion(**registro)
        for registro
        in resultado.mappings().all()
    ]


def obtener_evaluacion_solucion(
    conexion: Connection,
    id_solucion: int,
) -> EvaluacionSolucion | None:
    """
    Recupera una solución y el estado de su evaluación.
    """

    _validar_identificador(
        id_solucion,
        "solución",
    )

    registro = conexion.execute(
        text(CONSULTA_EVALUACIONES + """
            WHERE s.id_solucion = :id_solucion
        """),
        {"id_solucion": id_solucion},
    ).mappings().one_or_none()

    if registro is None:
        return None

    return EvaluacionSolucion(**registro)


def listar_incidentes_solucionados(
    conexion: Connection,
    id_analista: int,
) -> frozenset[int]:
    """
    Recupera los incidentes solucionados por un analista.

    Un incidente está solucionado cuando una solución propia
    tiene el resultado final APROBADA.
    """

    _validar_identificador(
        id_analista,
        "analista",
    )

    resultado = conexion.execute(
        text("""
            SELECT DISTINCT s.id_incidente
            FROM public.solucion AS s
            JOIN public.evaluacion AS e USING (id_solucion)
            WHERE s.id_analista = :id_analista
              AND e.resultado = 'APROBADA'
        """),
        {"id_analista": id_analista},
    )

    return frozenset(resultado.scalars())


def obtener_estadisticas_analista(
    conexion: Connection,
    id_analista: int,
) -> EstadisticasAnalista:
    """
    Calcula las estadísticas de un analista.

    Los incidentes disponibles son los que todavía no ha
    solucionado. Los resultados PENDIENTE y ERROR no se cuentan
    como aprobaciones ni como rechazos.
    """

    _validar_identificador(
        id_analista,
        "analista",
    )

    registro = conexion.execute(
        text("""
            SELECT
                (SELECT COUNT(*) FROM public.incidente)
                    - COUNT(DISTINCT s.id_incidente)
                        FILTER (WHERE e.resultado = 'APROBADA')
                    AS incidentes_disponibles,
                COUNT(*) AS soluciones_enviadas,
                COUNT(*) FILTER (WHERE e.resultado = 'APROBADA')
                    AS evaluaciones_aprobadas,
                COUNT(*) FILTER (WHERE e.resultado = 'RECHAZADA')
                    AS evaluaciones_rechazadas
            FROM public.solucion AS s
            LEFT JOIN public.evaluacion AS e USING (id_solucion)
            WHERE s.id_analista = :id_analista
        """),
        {"id_analista": id_analista},
    ).mappings().one()

    return EstadisticasAnalista(**registro)


def obtener_estadisticas_auditoria(
    conexion: Connection,
) -> EstadisticasAuditoria:
    """
    Calcula las estadísticas de todos los analistas.

    Los resultados PENDIENTE y ERROR no se cuentan como
    aprobaciones ni como rechazos.
    """

    registro = conexion.execute(
        text("""
            SELECT
                (SELECT COUNT(*) FROM public.incidente)
                    AS incidentes_registrados,
                COUNT(*) AS soluciones_recibidas,
                COUNT(*) FILTER (WHERE e.resultado = 'APROBADA')
                    AS evaluaciones_aprobadas,
                COUNT(*) FILTER (WHERE e.resultado = 'RECHAZADA')
                    AS evaluaciones_rechazadas
            FROM public.solucion AS s
            LEFT JOIN public.evaluacion AS e USING (id_solucion)
        """),
    ).mappings().one()

    return EstadisticasAuditoria(**registro)


def listar_analistas_aprobados(
    conexion: Connection,
) -> dict[int, list[str]]:
    """
    Recupera los analistas que solucionaron cada incidente.

    Un analista con varias aprobaciones aparece una sola vez.

    Returns:
        Nombres por incidente. Omite los que no tienen
        soluciones aprobadas.
    """

    resultado = conexion.execute(
        text("""
            SELECT DISTINCT
                s.id_incidente,
                u.id_usuario,
                u.nombre
            FROM public.solucion AS s
            JOIN public.evaluacion AS e USING (id_solucion)
            JOIN public.usuario AS u
                ON u.id_usuario = s.id_analista
            WHERE e.resultado = 'APROBADA'
            ORDER BY s.id_incidente, u.nombre, u.id_usuario
        """),
    )

    analistas: dict[int, list[str]] = {}

    for registro in resultado:
        analistas.setdefault(
            registro.id_incidente,
            [],
        ).append(registro.nombre)

    return analistas


def listar_aprobaciones_incidente(
    conexion: Connection,
    id_incidente: int,
) -> list[EvaluacionSolucion]:
    """
    Recupera las soluciones aprobadas de un incidente.
    """

    _validar_identificador(
        id_incidente,
        "incidente",
    )

    resultado = conexion.execute(
        text(CONSULTA_EVALUACIONES + """
            WHERE s.id_incidente = :id_incidente
              AND e.resultado = 'APROBADA'
            ORDER BY e.fecha_evaluacion DESC,
                     s.id_solucion DESC
        """),
        {"id_incidente": id_incidente},
    )

    return [
        EvaluacionSolucion(**registro)
        for registro
        in resultado.mappings().all()
    ]

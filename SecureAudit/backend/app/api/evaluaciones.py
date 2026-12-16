"""
API de consulta de evaluaciones de SecureAudit.

Permite al analista consultar el estado de sus soluciones y los
resultados del análisis estático. El estado procede de PostgreSQL;
las métricas y los hallazgos se solicitan a SonarQube únicamente en
la ruta de análisis.

El token de SonarQube permanece en el servidor.
"""

from datetime import datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Path,
    Query,
    Request,
)

from pydantic import BaseModel, ConfigDict

from app.api.autenticacion import (
    COOKIE,
    comprobar_solicitud,
    obtener_ip,
)

from app.core.configuracion import configuracion

from app.infraestructura.persistencia.conexion import motor

from app.infraestructura.persistencia.incidentes import (
    ID_MAXIMO_BIGINT,
    LIMITE_MAXIMO,
    LIMITE_PREDETERMINADO,
)

from app.infraestructura.sonarqube.consulta import (
    ResultadoSonarQube,
)

from app.servicios.evaluaciones.consultar_evaluaciones import (
    consultar_analisis,
    consultar_evaluacion,
    consultar_evaluaciones,
    consultar_estadisticas,
)


class EvaluacionPublica(BaseModel):
    """
    Información de una evaluación que puede recibir el frontend.

    Excluye los identificadores internos del analista y de la
    evaluación.
    """

    model_config = ConfigDict(from_attributes=True)

    id_solucion: int
    id_incidente: int
    incidente: str
    fecha_envio: datetime
    fecha_evaluacion: datetime | None
    analisis_estatico: str
    ejecucion: str
    resultado: str
    incidente_solucionado: bool


class EstadisticasPublicas(BaseModel):
    """Resumen de la actividad del analista autenticado."""

    model_config = ConfigDict(from_attributes=True)

    incidentes_disponibles: int
    soluciones_enviadas: int
    evaluaciones_aprobadas: int
    evaluaciones_rechazadas: int


IdSolucion = Annotated[
    int,
    Path(
        ge=1,
        le=ID_MAXIMO_BIGINT,
        description="Identificador numérico de la solución",
    ),
]


router = APIRouter(
    prefix="/api/evaluaciones",
    tags=["Evaluaciones"],
    dependencies=[Depends(comprobar_solicitud)],
)


def _direccion_ip(request: Request) -> str | None:
    """Recupera la dirección IP validada del cliente."""
    direccion = obtener_ip(request)

    return str(direccion) if direccion is not None else None


@router.get(
    "",
    response_model=list[EvaluacionPublica],
    summary="Consultar las evaluaciones propias",
)
def obtener_evaluaciones(
    request: Request,
    limite: Annotated[
        int,
        Query(ge=1, le=LIMITE_MAXIMO),
    ] = LIMITE_PREDETERMINADO,
    desplazamiento: Annotated[
        int,
        Query(ge=0, le=ID_MAXIMO_BIGINT),
    ] = 0,
):
    """Recupera las evaluaciones del analista autenticado."""
    return consultar_evaluaciones(
        motor,
        request.cookies.get(COOKIE),
        limite,
        desplazamiento,
        direccion_ip=_direccion_ip(request),
    )


# Debe preceder a la ruta que recibe el identificador.
@router.get(
    "/estadisticas",
    response_model=EstadisticasPublicas,
    summary="Consultar las estadísticas propias",
)
def obtener_estadisticas(request: Request):
    """Recupera el resumen del analista autenticado."""
    return consultar_estadisticas(
        motor,
        request.cookies.get(COOKIE),
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/{id_solucion}",
    response_model=EvaluacionPublica,
    summary="Consultar el estado de una evaluación propia",
)
def obtener_evaluacion(
    request: Request,
    id_solucion: IdSolucion,
):
    """Recupera el estado vigente sin consultar SonarQube."""
    return consultar_evaluacion(
        motor,
        request.cookies.get(COOKIE),
        id_solucion,
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/{id_solucion}/analisis",
    response_model=ResultadoSonarQube | None,
    summary="Consultar métricas y hallazgos de una solución propia",
)
def obtener_analisis(
    request: Request,
    id_solucion: IdSolucion,
):
    """Recupera los resultados de SonarQube, si están disponibles."""
    return consultar_analisis(
        motor,
        request.cookies.get(COOKIE),
        id_solucion,
        configuracion.SONAR_URL,
        configuracion.SONAR_TOKEN_CONSULTA,
        direccion_ip=_direccion_ip(request),
    )

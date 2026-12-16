"""
API de supervisión de incidentes de SecureAudit.

Proporciona al auditor los indicadores generales y las soluciones
aprobadas de cada incidente. Todas las rutas requieren el permiso de
supervisión, exclusivo del rol Auditor.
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

from app.infraestructura.persistencia.conexion import motor

from app.infraestructura.persistencia.incidentes import (
    ID_MAXIMO_BIGINT,
    LIMITE_MAXIMO,
    LIMITE_PREDETERMINADO,
)

from app.infraestructura.persistencia.soluciones import (
    EstadisticasAuditoria,
)

from app.servicios.catalogo_stride.supervisar_incidentes import (
    IncidenteSupervisado,
    supervisar_aprobaciones,
    supervisar_estadisticas,
    supervisar_incidentes,
)


class AprobacionPublica(BaseModel):
    """Solución aprobada que puede consultar el auditor."""

    model_config = ConfigDict(from_attributes=True)

    id_solucion: int
    analista: str
    fecha_evaluacion: datetime
    resultado: str


class AprobacionesPublicas(BaseModel):
    """Soluciones aprobadas y analistas distintos."""

    model_config = ConfigDict(from_attributes=True)

    analistas_aprobados: int
    aprobaciones: list[AprobacionPublica]


router = APIRouter(
    prefix="/api/supervision",
    tags=["Supervisión"],
    dependencies=[Depends(comprobar_solicitud)],
)


def _direccion_ip(request: Request) -> str | None:
    """Recupera la dirección IP validada del cliente."""
    direccion = obtener_ip(request)

    return str(direccion) if direccion is not None else None


@router.get(
    "/estadisticas",
    response_model=EstadisticasAuditoria,
    summary="Consultar los indicadores de auditoría",
)
def obtener_estadisticas(request: Request):
    """Recupera los indicadores de todos los analistas."""
    return supervisar_estadisticas(
        motor,
        request.cookies.get(COOKIE),
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/incidentes",
    response_model=list[IncidenteSupervisado],
    summary="Supervisar los incidentes registrados",
)
def obtener_incidentes(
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
    """Recupera los incidentes y los analistas que los solucionaron."""
    return supervisar_incidentes(
        motor,
        request.cookies.get(COOKIE),
        limite,
        desplazamiento,
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/incidentes/{id_incidente}/aprobaciones",
    response_model=AprobacionesPublicas,
    summary="Supervisar las soluciones aprobadas de un incidente",
)
def obtener_aprobaciones(
    request: Request,
    id_incidente: Annotated[
        int,
        Path(ge=1, le=ID_MAXIMO_BIGINT),
    ],
):
    """Recupera las soluciones aprobadas de todos los analistas."""
    return supervisar_aprobaciones(
        motor,
        request.cookies.get(COOKIE),
        id_incidente,
        direccion_ip=_direccion_ip(request),
    )

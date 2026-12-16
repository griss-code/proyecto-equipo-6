"""
API de reportes de SecureAudit.

Permite al auditor consultar el resumen y el detalle de las
evaluaciones según un incidente, un analista y un resultado final.
Todas las rutas requieren el permiso de generar reportes, exclusivo
del rol Auditor.
"""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Query,
    Request,
)

from app.api.autenticacion import (
    COOKIE,
    comprobar_solicitud,
    obtener_ip,
)

from app.core.validaciones.reportes import (
    ID_MAXIMO_BIGINT,
    CriteriosReporte,
    ResultadoFinal,
)

from app.infraestructura.persistencia.conexion import motor

from app.servicios.reportes.generar_reporte import (
    OpcionesReporte,
    Reporte,
    consultar_opciones,
    generar_reporte,
)


Identificador = Annotated[
    int | None,
    Query(ge=1, le=ID_MAXIMO_BIGINT),
]


router = APIRouter(
    prefix="/api/reportes",
    tags=["Reportes"],
    dependencies=[Depends(comprobar_solicitud)],
)


def _direccion_ip(request: Request) -> str | None:
    """Recupera la dirección IP validada del cliente."""
    direccion = obtener_ip(request)

    return str(direccion) if direccion is not None else None


@router.get(
    "/criterios",
    response_model=OpcionesReporte,
    summary="Consultar los criterios disponibles",
)
def obtener_criterios(request: Request):
    """Recupera los incidentes y analistas que pueden seleccionarse."""
    return consultar_opciones(
        motor,
        request.cookies.get(COOKIE),
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "",
    response_model=Reporte,
    summary="Generar un reporte de evaluaciones",
)
def obtener_reporte(
    request: Request,
    id_incidente: Identificador = None,
    id_analista: Identificador = None,
    resultado: ResultadoFinal | None = None,
):
    """Recupera el resumen y el detalle según los criterios."""
    return generar_reporte(
        motor,
        request.cookies.get(COOKIE),
        CriteriosReporte(
            id_incidente=id_incidente,
            id_analista=id_analista,
            resultado=resultado,
        ),
        direccion_ip=_direccion_ip(request),
    )

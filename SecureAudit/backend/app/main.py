"""
Punto de entrada de la API web de SecureAudit.

Inicializa la aplicación mediante FastAPI y centraliza el
registro de las rutas de autenticación, catálogo STRIDE,
envío de soluciones, consulta de evaluaciones y reportes.

Implementa un manejo centralizado de excepciones para evitar
la divulgación de información sensible, detalles internos
de infraestructura, credenciales y consultas SQL.

Las respuestas de error incorporan restricciones de caché
para reducir el almacenamiento de información sensible.

Incluye una ruta de comprobación de disponibilidad que permite
verificar el funcionamiento básico de la API.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from sqlalchemy.exc import SQLAlchemyError

from app.api.frontend import configurar_frontend

from app.api.autenticacion import (
    SIN_CACHE,
    router as router_autenticacion,
)

from app.api.catalogo_stride import (
    router as router_catalogo,
)

from app.api.evaluaciones import (
    router as router_evaluaciones,
)

from app.api.reportes import (
    router as router_reportes,
)

from app.api.soluciones import (
    router as router_soluciones,
)

from app.api.supervision import (
    router as router_supervision,
)

from app.infraestructura.captcha.cloudflare import (
    ErrorServicioCaptcha,
)

from app.infraestructura.almacenamiento.cliente import (
    ErrorRepositorio,
)

from app.infraestructura.validacion.cliente import (
    ErrorValidador,
)

from app.servicios.autenticacion.autorizacion import (
    ErrorSesionInvalida,
    ErrorAccesoDenegado,
)

from app.servicios.autenticacion.login import (
    ErrorCaptchaInvalido,
)

from app.servicios.autenticacion.proteccion import (
    ErrorAccesoBloqueado,
)

from app.servicios.catalogo_stride.crear_incidente import (
    ErrorCategoriaInexistente,
    ErrorContratoIncompatible,
    ErrorScriptsIncidente,
)

from app.servicios.catalogo_stride.consultar_catalogo import (
    ErrorIncidenteInexistente,
)

from app.servicios.soluciones.enviar_solucion import (
    ErrorIncidenteSolucionado,
)

from app.servicios.soluciones.supervisar_soluciones import (
    ErrorSolucionInexistente,
)


logger = logging.getLogger(__name__)


app = FastAPI(
    title="SecureAudit",
    description=(
        "API para la gestión de incidentes STRIDE "
        "y evaluación de soluciones."
    ),
    version="1.0.0",
    debug=False,
)


# Registro de las rutas de la aplicación.
app.include_router(router_autenticacion)
app.include_router(router_catalogo)
app.include_router(router_soluciones)
app.include_router(router_evaluaciones)
app.include_router(router_supervision)
app.include_router(router_reportes)

# Publicación de la interfaz web.
configurar_frontend(app)


def respuesta_error(
    codigo: int,
    mensaje: str,
) -> JSONResponse:
    """
    Construye una respuesta de error controlada.

    Args:
        codigo: Código de estado HTTP.
        mensaje: Mensaje autorizado para el cliente.

    Returns:
        Respuesta JSON con restricciones de caché.
    """

    return JSONResponse(
        status_code=codigo,
        content={
            "detail": mensaje,
        },
        headers=SIN_CACHE,
    )


@app.exception_handler(RequestValidationError)
async def manejar_error_validacion(
    request: Request,
    error: RequestValidationError,
) -> JSONResponse:
    """
    Gestiona los errores de validación de solicitudes HTTP.

    Evita devolver los valores originales proporcionados
    por el cliente.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción de validación.

    Returns:
        Respuesta HTTP 422.
    """

    return respuesta_error(
        422,
        "Datos de solicitud inválidos.",
    )


@app.exception_handler(ErrorSesionInvalida)
async def manejar_sesion_invalida(
    request: Request,
    error: ErrorSesionInvalida,
) -> JSONResponse:
    """
    Gestiona sesiones inexistentes, revocadas o expiradas.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción de sesión inválida.

    Returns:
        Respuesta HTTP 401.
    """

    return respuesta_error(
        401,
        "Sesión inválida o expirada.",
    )


@app.exception_handler(ErrorAccesoBloqueado)
async def manejar_acceso_bloqueado(
    request: Request,
    error: ErrorAccesoBloqueado,
) -> JSONResponse:
    """
    Gestiona los bloqueos temporales del inicio de sesión.

    La respuesta es la misma para cuentas existentes, inexistentes
    y direcciones bloqueadas.

    Args:
        request: Solicitud HTTP recibida.
        error: Bloqueo con la espera pendiente.

    Returns:
        Respuesta HTTP 429 con la cabecera Retry-After.
    """

    return JSONResponse(
        status_code=429,
        content={
            "detail": "Demasiados intentos de inicio de sesión.",
            "codigo": "ACCESO_BLOQUEADO",
        },
        headers={
            **SIN_CACHE,
            "Retry-After": str(error.segundos),
        },
    )


@app.exception_handler(ErrorCaptchaInvalido)
async def manejar_captcha_invalido(
    request: Request,
    error: ErrorCaptchaInvalido,
) -> JSONResponse:
    """
    Gestiona los CAPTCHA rechazados por Cloudflare.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción del CAPTCHA.

    Returns:
        Respuesta HTTP 400, distinta de un error de credenciales.
    """

    return JSONResponse(
        status_code=400,
        content={
            "detail": "La verificación de seguridad no es válida.",
            "codigo": "CAPTCHA_INVALIDO",
        },
        headers=SIN_CACHE,
    )


@app.exception_handler(ErrorAccesoDenegado)
async def manejar_acceso_denegado(
    request: Request,
    error: ErrorAccesoDenegado,
) -> JSONResponse:
    """
    Gestiona las operaciones rechazadas por autorización.

    Evita divulgar los permisos internos y las reglas
    utilizadas para determinar el acceso.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción de autorización.

    Returns:
        Respuesta HTTP 403.
    """

    return respuesta_error(
        403,
        "No tiene autorización para realizar esta operación.",
    )


@app.exception_handler(ErrorIncidenteInexistente)
async def manejar_incidente_inexistente(
    request: Request,
    error: ErrorIncidenteInexistente,
) -> JSONResponse:
    """
    Gestiona la consulta de incidentes inexistentes.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción del catálogo.

    Returns:
        Respuesta HTTP 404.
    """

    return respuesta_error(
        404,
        "El incidente solicitado no existe.",
    )


@app.exception_handler(ErrorIncidenteSolucionado)
async def manejar_incidente_solucionado(
    request: Request,
    error: ErrorIncidenteSolucionado,
) -> JSONResponse:
    """
    Gestiona los envíos a incidentes ya solucionados.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción del envío.

    Returns:
        Respuesta HTTP 409.
    """

    return respuesta_error(
        409,
        "Ya cuentas con una solución aprobada para este incidente.",
    )


@app.exception_handler(ErrorSolucionInexistente)
async def manejar_solucion_inexistente(
    request: Request,
    error: ErrorSolucionInexistente,
) -> JSONResponse:
    """
    Gestiona la consulta de soluciones inexistentes.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción de la supervisión.

    Returns:
        Respuesta HTTP 404.
    """

    return respuesta_error(
        404,
        "La solución solicitada no existe.",
    )


@app.exception_handler(ErrorCategoriaInexistente)
async def manejar_categoria_inexistente(
    request: Request,
    error: ErrorCategoriaInexistente,
) -> JSONResponse:
    """
    Gestiona solicitudes con categorías STRIDE inexistentes.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción de categoría inexistente.

    Returns:
        Respuesta HTTP 422.
    """

    return respuesta_error(
        422,
        "La categoría STRIDE seleccionada no es válida.",
    )


@app.exception_handler(ErrorScriptsIncidente)
async def manejar_scripts_invalidos(
    request: Request,
    error: ErrorScriptsIncidente,
) -> JSONResponse:
    """
    Gestiona archivos incompatibles con el incidente.

    Evita divulgar nombres, contenido de scripts y detalles
    internos del proceso de validación.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción de validación de scripts.

    Returns:
        Respuesta HTTP 422.
    """

    return respuesta_error(
        422,
        "Los archivos proporcionados son inválidos.",
    )


@app.exception_handler(ErrorContratoIncompatible)
async def manejar_contrato_incompatible(
    request: Request,
    error: ErrorContratoIncompatible,
) -> JSONResponse:
    """
    Gestiona incidentes que el motor no podría evaluar.

    Incluye un código controlado para que el auditor identifique el
    script que debe corregir.

    Args:
        request: Solicitud HTTP recibida.
        error: Causa de la incompatibilidad.

    Returns:
        Respuesta HTTP 422.
    """

    return JSONResponse(
        status_code=422,
        content={
            "detail": "El contrato de ejecución es incompatible.",
            "codigo": error.motivo.value,
        },
        headers=SIN_CACHE,
    )


@app.exception_handler(ErrorValidador)
async def manejar_error_validador(
    request: Request,
    error: ErrorValidador,
) -> JSONResponse:
    """
    Gestiona la indisponibilidad del validador de incidentes.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción del validador.

    Returns:
        Respuesta HTTP 503.
    """

    logger.error("Validador de incidentes no disponible.")

    return respuesta_error(
        503,
        "El servicio no está disponible temporalmente.",
    )


@app.exception_handler(ErrorRepositorio)
async def manejar_error_repositorio(
    request: Request,
    error: ErrorRepositorio,
) -> JSONResponse:
    """
    Gestiona errores de comunicación con el repositorio.

    Evita divulgar rutas físicas, nombres de sockets,
    identificadores y mensajes internos del servicio.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción del repositorio.

    Returns:
        Respuesta HTTP 503.
    """

    logger.error(
        "Repositorio no disponible. Tipo de error: %s",
        type(error).__name__,
    )

    return respuesta_error(
        503,
        "Servicio temporalmente no disponible.",
    )


@app.exception_handler(SQLAlchemyError)
async def manejar_error_base_datos(
    request: Request,
    error: SQLAlchemyError,
) -> JSONResponse:
    """
    Gestiona los errores de acceso a PostgreSQL.

    Registra únicamente el tipo de excepción para evitar
    exponer consultas SQL, parámetros y datos de conexión.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción generada por SQLAlchemy.

    Returns:
        Respuesta HTTP 503.
    """

    logger.error(
        "Error de persistencia. Tipo de error: %s",
        type(error).__name__,
    )

    return respuesta_error(
        503,
        "Servicio temporalmente no disponible.",
    )


@app.exception_handler(ErrorServicioCaptcha)
async def manejar_error_captcha(
    request: Request,
    error: ErrorServicioCaptcha,
) -> JSONResponse:
    """
    Gestiona errores del servicio de verificación CAPTCHA.

    Evita divulgar detalles internos de comunicación
    con el proveedor externo.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción del servicio CAPTCHA.

    Returns:
        Respuesta HTTP 503.
    """

    logger.error(
        "Servicio CAPTCHA no disponible. Tipo de error: %s",
        type(error).__name__,
    )

    return respuesta_error(
        503,
        "Servicio temporalmente no disponible.",
    )


@app.exception_handler(Exception)
async def manejar_error_inesperado(
    request: Request,
    error: Exception,
) -> JSONResponse:
    """
    Gestiona excepciones inesperadas de la aplicación.

    Registra únicamente el tipo de error y evita devolver
    al cliente trazas de ejecución o información interna.

    Args:
        request: Solicitud HTTP recibida.
        error: Excepción inesperada.

    Returns:
        Respuesta HTTP 500.
    """

    logger.error(
        "Error interno inesperado. Tipo de error: %s",
        type(error).__name__,
    )

    return respuesta_error(
        500,
        "Error interno del servidor.",
    )


@app.get(
    "/api/estado",
    tags=["Sistema"],
    summary="Comprobar la disponibilidad de la API",
)
def comprobar_estado() -> dict[str, str]:
    """
    Comprueba la disponibilidad de la API web.

    Returns:
        Estado operativo de la aplicación.
    """

    return {"estado": "disponible"}
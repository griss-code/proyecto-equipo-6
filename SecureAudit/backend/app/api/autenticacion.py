"""
API de autenticación de SecureAudit.

Define las rutas HTTP correspondientes al inicio, consulta
y cierre de sesión mediante FastAPI.

La comunicación se restringe a HTTPS y los identificadores
de sesión se administran mediante cookies con los atributos
Secure, HttpOnly y SameSite.

Se comprueba el origen de las solicitudes que modifican
el estado de la sesión como medida de mitigación frente
a ataques de falsificación de solicitudes entre sitios (CSRF).

Las respuestas contienen únicamente la información necesaria
para identificar al usuario autenticado, evitando exponer
contraseñas, hashes e identificadores de sesión en el JSON.
"""

import logging

from ipaddress import IPv4Address, IPv6Address, ip_address

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)

from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.core.configuracion import configuracion

from app.core.seguridad.sesiones import gestor_sesiones

from app.core.validaciones.autenticacion import (
    SolicitudAutenticacion,
)

from app.infraestructura.persistencia.conexion import motor

from app.servicios.autenticacion.autorizacion import (
    ErrorSesionInvalida,
    obtener_identidad,
)

from app.servicios.autenticacion.login import (
    autenticar_usuario,
)

from app.servicios.autenticacion.logout import (
    cerrar_sesion,
)


ORIGEN_PORTAL = "https://secureaudit.test"
COOKIE = "__Host-secureaudit"
SIN_CACHE = {"Cache-Control": "no-store"}

logger = logging.getLogger(__name__)


class ClaveCaptcha(BaseModel):
    """Clave pública con la que el navegador solicita el desafío."""

    clave_publica: str


class IdentidadPublica(BaseModel):
    """
    Información del usuario que puede recibir el frontend.

    Limita los campos de las respuestas de autenticación
    para evitar la exposición de información sensible.
    """

    id_usuario: int
    nombre: str
    nombre_usuario: str
    rol: str


def comprobar_solicitud(
    request: Request,
    response: Response,
) -> None:
    """
    Comprueba las condiciones de seguridad de la solicitud.

    Args:
        request: Solicitud HTTP recibida.
        response: Respuesta HTTP que será enviada al cliente.

    Raises:
        HTTPException: Si la comunicación no utiliza HTTPS
            o la solicitud POST incumple las restricciones
            de origen y cabecera de seguridad.
    """
    response.headers.update(SIN_CACHE)

    if request.url.scheme != "https":
        raise HTTPException(
            status_code=403,
            detail="Se requiere HTTPS.",
            headers=SIN_CACHE,
        )

    if request.method == "POST" and (
        request.headers.getlist("origin") != [ORIGEN_PORTAL]
        or request.headers.getlist("x-secureaudit") != ["1"]
    ):
        raise HTTPException(
            status_code=403,
            detail="Solicitud no permitida.",
            headers=SIN_CACHE,
        )


router = APIRouter(
    prefix="/api/autenticacion",
    tags=["Autenticación"],
    dependencies=[Depends(comprobar_solicitud)],
)


def obtener_ip(
    request: Request,
) -> IPv4Address | IPv6Address | None:
    """
    Obtiene la dirección IP del cliente conectado a la API.

    Args:
        request: Solicitud HTTP recibida.

    Returns:
        Dirección IPv4 o IPv6 validada.
        None si la dirección no está disponible o es inválida.
    """
    if request.client is None:
        return None

    try:
        return ip_address(request.client.host)

    except ValueError:
        return None


def eliminar_cookie(response: Response) -> None:
    """
    Solicita al navegador eliminar la cookie de sesión.

    Args:
        response: Respuesta HTTP enviada al cliente.
    """
    response.delete_cookie(
        key=COOKIE,
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )


@router.get(
    "/captcha",
    response_model=ClaveCaptcha,
    summary="Consultar la clave pública del CAPTCHA",
)
def consultar_captcha() -> ClaveCaptcha:
    """
    Entrega la clave pública de Turnstile configurada.

    No requiere sesión: se utiliza antes de iniciarla. La clave
    secreta permanece en el servidor.
    """
    return ClaveCaptcha(
        clave_publica=configuracion.TURNSTILE_SITE_KEY,
    )


@router.post(
    "/login",
    response_model=IdentidadPublica,
    summary="Iniciar sesión",
)
def iniciar_sesion(
    solicitud: SolicitudAutenticacion,
    request: Request,
    response: Response,
) -> IdentidadPublica:
    """
    Autentica al usuario y establece una sesión segura.

    Args:
        solicitud: Credenciales y token CAPTCHA validados.
        request: Solicitud HTTP recibida.
        response: Respuesta utilizada para establecer la cookie.

    Returns:
        Identidad pública del usuario autenticado.

    Raises:
        HTTPException: Si la autenticación es rechazada.
        ErrorAccesoBloqueado: Si existe un bloqueo temporal.
        ErrorCaptchaInvalido: Si el CAPTCHA fue rechazado.
        SQLAlchemyError: Si falla el acceso a PostgreSQL.
        ErrorServicioCaptcha: Si falla la verificación CAPTCHA.
    """
    usuario = autenticar_usuario(
        motor,
        solicitud,
        obtener_ip(request),
    )

    if usuario is None:
        raise HTTPException(
            status_code=401,
            detail="No se pudo iniciar sesión.",
            headers=SIN_CACHE,
        )

    identidad = IdentidadPublica.model_validate(
        usuario,
        from_attributes=True,
    )

    token = gestor_sesiones.crear_sesion(
        usuario.id_usuario,
        token_anterior=request.cookies.get(COOKIE),
    )

    response.set_cookie(
        key=COOKIE,
        value=token,
        path="/",
        secure=True,
        httponly=True,
        samesite="strict",
    )

    return identidad


@router.get(
    "/sesion",
    response_model=IdentidadPublica,
    summary="Consultar sesión activa",
)
def consultar_sesion(request: Request) -> IdentidadPublica:
    """
    Recupera la identidad asociada a una sesión vigente.

    La consulta automática de la sesión conserva el plazo
    de inactividad establecido por el gestor de sesiones.

    Args:
        request: Solicitud HTTP que contiene la cookie de sesión.

    Returns:
        Identidad y rol vigente del usuario.

    Raises:
        HTTPException: Si la sesión es inválida o ha expirado.
        SQLAlchemyError: Si falla la consulta del usuario.
    """
    try:
        usuario = obtener_identidad(
            motor,
            request.cookies.get(COOKIE),
        )

    except ErrorSesionInvalida:
        raise HTTPException(
            status_code=401,
            detail="Sesión inválida o expirada.",
            headers=SIN_CACHE,
        ) from None

    return IdentidadPublica.model_validate(
        usuario,
        from_attributes=True,
    )


@router.post(
    "/logout",
    status_code=204,
    response_class=Response,
    summary="Cerrar sesión",
)
def finalizar_sesion(request: Request) -> Response:
    """
    Revoca la sesión activa y elimina la cookie del navegador.

    Args:
        request: Solicitud HTTP que contiene la cookie de sesión.

    Returns:
        Respuesta HTTP 204 cuando el cierre se completa.
        Respuesta HTTP 503 si falla el registro de auditoría.

    La cookie se elimina incluso cuando ocurre un error
    de persistencia durante el registro del cierre.
    """
    try:
        cerrar_sesion(
            motor,
            request.cookies.get(COOKIE),
            obtener_ip(request),
        )

    except SQLAlchemyError:
        logger.error(
            "No se pudo registrar el cierre de sesión."
        )

        respuesta = Response(
            status_code=503,
            headers=SIN_CACHE,
        )

    else:
        respuesta = Response(
            status_code=204,
            headers=SIN_CACHE,
        )

    eliminar_cookie(respuesta)

    return respuesta
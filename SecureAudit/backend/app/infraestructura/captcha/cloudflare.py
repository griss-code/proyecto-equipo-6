"""
Módulo de verificación de CAPTCHA mediante Cloudflare Turnstile.

Permite verificar la autenticidad de los tokens recibidos desde
el formulario de inicio de sesión mediante solicitudes HTTPS
al servicio de verificación de Cloudflare, utilizando la
biblioteca HTTPX.

Se valida el tipo y la longitud del token antes de enviarlo al
servicio externo. Asimismo, se establecen tiempos de espera y
se manejan las excepciones derivadas de problemas de comunicación
o respuestas inesperadas.

Se distingue entre el rechazo de un token y la indisponibilidad
del servicio para permitir que el proceso de autenticación
gestione cada situación de manera independiente.
"""

import logging

import httpx

from app.core.configuracion import configuracion


# Parámetros de comunicación con Cloudflare Turnstile.
URL_VERIFICACION = (
    "https://challenges.cloudflare.com/turnstile/v0/siteverify"
)

TIEMPO_ESPERA_SEGUNDOS = 5.0
LONGITUD_MAXIMA_TOKEN = 2048

logger = logging.getLogger(__name__)


class ErrorServicioCaptcha(Exception):
    """
    Excepción de dominio que representa un fallo de comunicación
    o procesamiento de la respuesta del servicio CAPTCHA.
    """


def interpretar_respuesta(resultado: dict) -> bool:
    """
    Interpreta la respuesta del servicio de verificación de Cloudflare.

    Args:
        resultado: Respuesta del servicio en formato de diccionario.

    Returns:
        True si el token fue aprobado para este sitio.
        False si el token es inválido, expiró, fue utilizado o
            pertenece a otro sitio.

    Raises:
        ErrorServicioCaptcha: Si la respuesta presenta un formato
            inesperado o contiene un error del servicio.
    """
    if not isinstance(resultado, dict):
        raise ErrorServicioCaptcha(
            "Formato de respuesta inesperado."
        )

    if resultado.get("success") is True:
        # Un token resuelto en otro sitio no autoriza el acceso.
        if resultado.get("hostname") == configuracion.TURNSTILE_HOSTNAME:
            return True

        logger.warning("Token CAPTCHA de un sitio no autorizado.")

        return False

    errores = resultado.get("error-codes")

    # Códigos de Cloudflare asociados al rechazo del token.
    errores_token = (
        "invalid-input-response",
        "missing-input-response",
        "timeout-or-duplicate",
    )

    if resultado.get("success") is False:
        if isinstance(errores, list) and errores:
            if all(error in errores_token for error in errores):
                return False

    raise ErrorServicioCaptcha(
        "No se pudo completar la verificación CAPTCHA."
    )


def verificar_captcha(token: str) -> bool:
    """
    Valida el token recibido y solicita su verificación a Cloudflare.

    Args:
        token: Token generado por el CAPTCHA del formulario.

    Returns:
        True si Cloudflare aprueba el token.
        False si el token incumple las restricciones o es rechazado.

    Raises:
        ErrorServicioCaptcha: Si se agota el tiempo de espera,
            falla la comunicación o se recibe una respuesta inválida.
    """
    if not isinstance(token, str):
        return False

    if not token.strip() or len(token) > LONGITUD_MAXIMA_TOKEN:
        return False

    datos = {
        "secret": configuracion.TURNSTILE_SECRET_KEY.get_secret_value(),
        "response": token,
    }

    try:
        respuesta = httpx.post(
            URL_VERIFICACION,
            data=datos,
            timeout=TIEMPO_ESPERA_SEGUNDOS,
        )

        respuesta.raise_for_status()
        resultado = respuesta.json()

    except httpx.TimeoutException as error:
        logger.error("Tiempo de espera agotado en Cloudflare.")

        raise ErrorServicioCaptcha(
            "Servicio CAPTCHA no disponible."
        ) from error

    except httpx.HTTPError as error:
        logger.error(
            "Error de comunicación con Cloudflare: %s",
            type(error).__name__,
        )

        raise ErrorServicioCaptcha(
            "Error de comunicación con el servicio CAPTCHA."
        ) from error

    except ValueError as error:
        logger.error("Respuesta JSON inválida de Cloudflare.")

        raise ErrorServicioCaptcha(
            "Respuesta CAPTCHA inválida."
        ) from error

    return interpretar_respuesta(resultado)
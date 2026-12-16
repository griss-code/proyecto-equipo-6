"""
Cliente del validador de incidentes.

Permite a la API comprobar los scripts de un incidente sin acceso a
Docker: los ejecuta la cuenta aislada del ejecutor.
"""

import json
import socket

from base64 import b64encode
from pathlib import Path

from app.core.ejecuciones.modelos import Motivo
from app.core.validaciones.casos_prueba import CasosPruebaIncidente
from app.core.validaciones.parametros import ParametrosIncidente

from app.infraestructura.validacion.protocolo import (
    MAXIMO_RESPUESTA,
)


RUTA_SOCKET = Path("/run/secureaudit-validador.sock")

# Superior a la duración máxima del servicio.
TIEMPO_ESPERA = 100.0


class ErrorValidador(Exception):
    """Indica que no fue posible comprobar el incidente."""


def _codificar(contenido: bytes | None) -> str | None:
    """Codifica un script en Base64."""
    return (
        None
        if contenido is None
        else b64encode(contenido).decode("ascii")
    )


def solicitar_validacion(
    contrato: ParametrosIncidente,
    pruebas: CasosPruebaIncidente,
    inicializador: bytes,
    verificador: bytes,
    verificador_entrada: bytes | None,
) -> Motivo | None:
    """
    Solicita la comprobación de un incidente.

    Returns:
        Causa de la incompatibilidad o None si es compatible.

    Raises:
        ErrorValidador: Si el servicio no pudo comprobarlo.
    """
    solicitud = json.dumps({
        "parametros": contrato.model_dump(),
        "casos": pruebas.model_dump(),
        "inicializador": _codificar(inicializador),
        "verificador": _codificar(verificador),
        "verificador_entrada": _codificar(verificador_entrada),
    }).encode("utf-8")

    try:
        with socket.socket(
            socket.AF_UNIX,
            socket.SOCK_STREAM,
        ) as conexion:
            conexion.settimeout(TIEMPO_ESPERA)
            conexion.connect(str(RUTA_SOCKET))
            conexion.sendall(solicitud)
            conexion.shutdown(socket.SHUT_WR)

            with conexion.makefile("rb") as entrada:
                respuesta = json.loads(
                    entrada.readline(MAXIMO_RESPUESTA)
                )

        if respuesta == {"compatible": True}:
            return None

        return Motivo(respuesta["motivo"])

    except (OSError, ValueError, KeyError, TypeError):
        raise ErrorValidador(
            "No fue posible comprobar el incidente."
        ) from None

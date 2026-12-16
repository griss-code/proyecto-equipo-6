"""
Cliente local del repositorio de scripts de SecureAudit.

Permite solicitar el almacenamiento, la lectura de soluciones y
la eliminación controlada de archivos mediante un socket de dominio Unix, sin conceder a
la API acceso directo a los directorios del repositorio.
"""

import json
import socket

from base64 import b64decode

from pathlib import Path
from uuid import UUID

from app.core.validaciones.archivos import (
    MAXIMO_BYTES_SCRIPT,
    validar_script,
)

from app.infraestructura.almacenamiento.integridad import (
    MetadatosScript,
    verificar_integridad,
)

from app.infraestructura.almacenamiento.repositorio import (
    Destino,
)


RUTA_SOCKET = Path(
    "/run/secureaudit-repositorio.sock"
)

TIEMPO_ESPERA = 5.0
MAXIMO_RESPUESTA = 1024
MAXIMO_CABECERA = 512

# Base64 ocupa cuatro caracteres por cada tres bytes.
MAXIMO_RESPUESTA_LECTURA = (
    MAXIMO_BYTES_SCRIPT // 3 + 1
) * 4 + MAXIMO_RESPUESTA


class ErrorRepositorio(Exception):
    """Representa un fallo de comunicación o almacenamiento."""


def _codificar_cabecera(datos: dict) -> bytes:
    """Codifica y limita una cabecera del protocolo local."""

    cabecera = (
        json.dumps(
            datos,
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )

    if len(cabecera) > MAXIMO_CABECERA:
        raise ValueError(
            "La cabecera supera el tamaño permitido."
        )

    return cabecera


def _intercambiar(
    cabecera: bytes,
    contenido: bytes = b"",
    maximo_respuesta: int = MAXIMO_RESPUESTA,
) -> object:
    """Envía una solicitud y recupera su respuesta JSON."""

    try:
        with socket.socket(
            socket.AF_UNIX,
            socket.SOCK_STREAM,
        ) as conexion:

            conexion.settimeout(TIEMPO_ESPERA)
            conexion.connect(str(RUTA_SOCKET))
            conexion.sendall(cabecera)

            if contenido:
                conexion.sendall(contenido)

            conexion.shutdown(socket.SHUT_WR)

            with conexion.makefile("rb") as entrada:
                linea = entrada.readline(
                    maximo_respuesta + 1
                )

                if (
                    len(linea) > maximo_respuesta
                    or not linea.endswith(b"\n")
                ):
                    raise ErrorRepositorio(
                        "Respuesta incompleta o demasiado larga."
                    )

                return json.loads(
                    linea.decode("utf-8")
                )

    except TimeoutError:
        raise ErrorRepositorio(
            "Tiempo de espera agotado en el repositorio."
        ) from None

    except OSError:
        raise ErrorRepositorio(
            "No fue posible comunicarse con el repositorio."
        ) from None

    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ErrorRepositorio(
            "El repositorio devolvió una respuesta inválida."
        ) from None


def interpretar_respuesta(
    respuesta: object,
    contenido: bytes,
) -> MetadatosScript:
    """Comprueba la respuesta de una operación de guardado."""

    if not isinstance(respuesta, dict):
        raise ErrorRepositorio(
            "Respuesta inválida del repositorio."
        )

    if respuesta.get("ok") is not True:
        raise ErrorRepositorio(
            "El repositorio rechazó el almacenamiento."
        )

    campos = {
        "ok",
        "nombre",
        "sha256",
        "tamano",
    }

    if set(respuesta) != campos:
        raise ErrorRepositorio(
            "La respuesta contiene campos inesperados."
        )

    nombre = respuesta["nombre"]
    huella = respuesta["sha256"]
    tamano = respuesta["tamano"]

    if (
        not isinstance(nombre, str)
        or not nombre.endswith(".py")
    ):
        raise ErrorRepositorio(
            "Nombre de almacenamiento inválido."
        )

    try:
        identificador = UUID(nombre[:-3])

    except ValueError:
        raise ErrorRepositorio(
            "El identificador del archivo es inválido."
        ) from None

    if (
        identificador.version != 4
        or nombre != f"{identificador}.py"
    ):
        raise ErrorRepositorio(
            "El nombre almacenado no corresponde a un UUID válido."
        )

    if (
        type(tamano) is not int
        or tamano != len(contenido)
    ):
        raise ErrorRepositorio(
            "El tamaño del archivo no coincide."
        )

    try:
        integridad = verificar_integridad(
            contenido,
            huella,
        )

    except (ValueError, TypeError):
        raise ErrorRepositorio(
            "La huella recibida es inválida."
        ) from None

    if not integridad:
        raise ErrorRepositorio(
            "La integridad del archivo no coincide."
        )

    return MetadatosScript(
        identificador=identificador,
        sha256=huella.lower(),
        tamano=tamano,
    )


def interpretar_eliminacion(
    respuesta: object,
) -> None:
    """Comprueba una confirmación de eliminación."""

    if not isinstance(respuesta, dict):
        raise ErrorRepositorio(
            "Respuesta inválida del repositorio."
        )

    if respuesta.get("ok") is not True:
        raise ErrorRepositorio(
            "El repositorio rechazó la eliminación."
        )

    if set(respuesta) != {"ok"}:
        raise ErrorRepositorio(
            "La respuesta contiene campos inesperados."
        )


def enviar_script(
    destino: Destino,
    nombre: str,
    contenido: bytes,
) -> MetadatosScript:
    """Solicita el almacenamiento seguro de un script."""

    if not isinstance(destino, Destino):
        raise ValueError(
            "Destino de almacenamiento inválido."
        )

    script = validar_script(
        nombre,
        contenido,
    )

    cabecera = _codificar_cabecera({
        "destino": destino.value,
        "nombre": nombre,
        "tamano": script.tamano,
    })

    respuesta = _intercambiar(
        cabecera,
        script.contenido,
    )

    return interpretar_respuesta(
        respuesta,
        script.contenido,
    )


def eliminar_script(
    destino: Destino,
    identificador: UUID,
) -> None:
    """
    Solicita la eliminación de un script por su UUID.

    No admite nombres de archivo ni rutas proporcionadas
    por el cliente.
    """

    if not isinstance(destino, Destino):
        raise ValueError(
            "Destino de almacenamiento inválido."
        )

    if (
        not isinstance(identificador, UUID)
        or identificador.version != 4
    ):
        raise ValueError(
            "Identificador de almacenamiento inválido."
        )

    cabecera = _codificar_cabecera({
        "operacion": "eliminar",
        "destino": destino.value,
        "identificador": str(identificador),
    })

    respuesta = _intercambiar(cabecera)

    interpretar_eliminacion(respuesta)


def leer_solucion(identificador: UUID) -> bytes:
    """
    Solicita el contenido de una solución por su UUID.

    El llamador debe comprobar la huella registrada.

    Raises:
        ValueError: Si el identificador es inválido.
        ErrorRepositorio: Si el archivo no puede leerse o la
            respuesta es inválida.
    """

    if (
        not isinstance(identificador, UUID)
        or identificador.version != 4
    ):
        raise ValueError(
            "Identificador de almacenamiento inválido."
        )

    respuesta = _intercambiar(
        _codificar_cabecera({
            "operacion": "leer",
            "identificador": str(identificador),
        }),
        maximo_respuesta=MAXIMO_RESPUESTA_LECTURA,
    )

    if (
        not isinstance(respuesta, dict)
        or respuesta.get("ok") is not True
        or not isinstance(respuesta.get("contenido"), str)
    ):
        raise ErrorRepositorio(
            "El repositorio rechazó la lectura."
        )

    try:
        contenido = b64decode(
            respuesta["contenido"],
            validate=True,
        )

    except ValueError:
        raise ErrorRepositorio(
            "El contenido recibido es inválido."
        ) from None

    if len(contenido) > MAXIMO_BYTES_SCRIPT:
        raise ErrorRepositorio(
            "El contenido supera el tamaño permitido."
        )

    return contenido

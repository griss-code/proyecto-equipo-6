"""
Servidor local del repositorio de scripts de SecureAudit.

Recibe solicitudes de almacenamiento, lectura y eliminación
mediante una conexión local administrada por systemd.

Las respuestas no incluyen rutas absolutas ni detalles internos
de las excepciones. El contenido de un script solo se devuelve
en la operación de lectura, limitada a las soluciones.
"""

import json
import sys

from base64 import b64encode

from typing import BinaryIO
from uuid import UUID

from app.core.validaciones.archivos import (
    MAXIMO_BYTES_SCRIPT,
)

from app.infraestructura.almacenamiento.repositorio import (
    Destino,
    eliminar_script,
    guardar_script,
    leer_script,
)


MAXIMO_CABECERA = 512

CAMPOS_GUARDADO = frozenset({
    "destino",
    "nombre",
    "tamano",
})

CAMPOS_ELIMINACION = frozenset({
    "operacion",
    "destino",
    "identificador",
})

# Sin destino: los scripts de los incidentes no pueden leerse.
CAMPOS_LECTURA = frozenset({
    "operacion",
    "identificador",
})


def _recibir_guardado(
    datos: dict,
    entrada: BinaryIO,
) -> dict:
    """Procesa una solicitud compatible de almacenamiento."""

    destino = Destino(datos["destino"])
    tamano = datos["tamano"]

    if (
        type(tamano) is not int
        or not 1 <= tamano <= MAXIMO_BYTES_SCRIPT
    ):
        raise ValueError(
            "El tamaño del archivo es inválido."
        )

    nombre = datos["nombre"]

    if not isinstance(nombre, str):
        raise ValueError(
            "El nombre del archivo es inválido."
        )

    contenido = entrada.read(tamano)

    if len(contenido) != tamano:
        raise ValueError(
            "El contenido del archivo está incompleto."
        )

    metadatos = guardar_script(
        destino,
        nombre,
        contenido,
    )

    return {
        "ok": True,
        "nombre": metadatos.nombre_almacenamiento,
        "sha256": metadatos.sha256,
        "tamano": metadatos.tamano,
    }


def _recibir_identificador(
    datos: dict,
    entrada: BinaryIO,
    operacion: str,
) -> UUID:
    """Valida una solicitud limitada a un UUID, sin contenido."""

    if datos["operacion"] != operacion:
        raise ValueError(
            "La operación solicitada es inválida."
        )

    valor = datos["identificador"]

    if not isinstance(valor, str):
        raise ValueError(
            "El identificador es inválido."
        )

    try:
        identificador = UUID(valor)

    except ValueError:
        raise ValueError(
            "El identificador es inválido."
        ) from None

    if (
        identificador.version != 4
        or valor != str(identificador)
    ):
        raise ValueError(
            "El identificador es inválido."
        )

    if entrada.read(1):
        raise ValueError(
            "La solicitud contiene datos inesperados."
        )

    return identificador


def _recibir_lectura(
    datos: dict,
    entrada: BinaryIO,
) -> dict:
    """Procesa la lectura de una solución por su UUID."""

    contenido = leer_script(
        Destino.SOLUCIONES,
        _recibir_identificador(
            datos,
            entrada,
            "leer",
        ),
    )

    return {
        "ok": True,
        "contenido": b64encode(contenido).decode("ascii"),
    }


def _recibir_eliminacion(
    datos: dict,
    entrada: BinaryIO,
) -> dict:
    """Procesa una eliminación limitada a un UUID."""

    destino = Destino(datos["destino"])
    identificador = _recibir_identificador(
        datos,
        entrada,
        "eliminar",
    )

    eliminar_script(
        destino,
        identificador,
    )

    return {
        "ok": True,
    }


def recibir(entrada: BinaryIO) -> dict:
    """Recibe y procesa una solicitud del repositorio."""

    linea = entrada.readline(MAXIMO_CABECERA + 1)

    if (
        len(linea) > MAXIMO_CABECERA
        or not linea.endswith(b"\n")
    ):
        raise ValueError(
            "La cabecera de la solicitud es inválida."
        )

    datos = json.loads(
        linea.decode("utf-8")
    )

    if type(datos) is not dict:
        raise ValueError(
            "La estructura de la solicitud es inválida."
        )

    campos = frozenset(datos)

    if campos == CAMPOS_GUARDADO:
        return _recibir_guardado(
            datos,
            entrada,
        )

    if campos == CAMPOS_LECTURA:
        return _recibir_lectura(
            datos,
            entrada,
        )

    if campos == CAMPOS_ELIMINACION:
        return _recibir_eliminacion(
            datos,
            entrada,
        )

    raise ValueError(
        "La estructura de la solicitud es inválida."
    )


def atender(
    entrada: BinaryIO,
    salida: BinaryIO,
) -> None:
    """Atiende una solicitud con respuestas controladas."""

    try:
        respuesta = recibir(entrada)

    except ValueError:
        respuesta = {
            "ok": False,
            "error": "SOLICITUD_INVALIDA",
        }

    except FileExistsError:
        respuesta = {
            "ok": False,
            "error": "COLISION",
        }

    except OSError as error:
        print(
            type(error).__name__,
            file=sys.stderr,
        )

        respuesta = {
            "ok": False,
            "error": "ERROR_ALMACENAMIENTO",
        }

    salida.write(
        json.dumps(respuesta).encode("utf-8")
        + b"\n"
    )

    salida.flush()


if __name__ == "__main__":
    atender(
        sys.stdin.buffer,
        sys.stdout.buffer,
    )

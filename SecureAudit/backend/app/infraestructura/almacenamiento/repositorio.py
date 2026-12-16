"""
Componente de almacenamiento de scripts de SecureAudit.

Permite almacenar y retirar archivos correspondientes a los
incidentes STRIDE y las soluciones entregadas por los analistas.

Utiliza identificadores UUID, comprobaciones de integridad
mediante SHA-256 y permisos restringidos del sistema operativo.

Los archivos se escriben inicialmente en una ubicación temporal
dentro del directorio autorizado y se publican después de
comprobar su integridad.

La eliminación acepta exclusivamente identificadores UUID y
destinos enumerados. Nunca recibe rutas proporcionadas por el
cliente.

Las operaciones de escritura están diseñadas para ejecutarse
bajo la cuenta de servicio secureaudit_repositorio. La lectura
corresponde a secureaudit_evaluador, que pertenece al grupo
secureaudit_lectura y no puede modificar los archivos.
"""

import os
import stat

from enum import Enum
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID

from app.core.validaciones.archivos import (
    MAXIMO_BYTES_SCRIPT,
    validar_script,
)

from app.infraestructura.almacenamiento.integridad import (
    MetadatosScript,
    generar_metadatos,
    verificar_integridad,
)


RAIZ = Path("/srv/secureaudit/repositorio")

PERMISOS_ARCHIVO = 0o640


class Destino(Enum):
    """Destinos autorizados del repositorio."""

    INCIDENTES = "incidentes"
    SOLUCIONES = "soluciones"


def _validar_destino(destino: Destino) -> None:
    """Comprueba que el destino pertenezca a la enumeración."""

    if not isinstance(destino, Destino):
        raise ValueError(
            "Destino de almacenamiento inválido."
        )


def _obtener_directorio(destino: Destino) -> Path:
    """Obtiene el directorio autorizado y rechaza enlaces."""

    directorio = RAIZ / destino.value

    if directorio.is_symlink() or not directorio.is_dir():
        raise NotADirectoryError(
            directorio
        )

    return directorio


def _validar_identificador(
    identificador: UUID,
) -> UUID:
    """Comprueba que el identificador sea un UUID versión 4."""

    if (
        not isinstance(identificador, UUID)
        or identificador.version != 4
    ):
        raise ValueError(
            "Identificador de almacenamiento inválido."
        )

    return identificador


def guardar_script(
    destino: Destino,
    nombre: str,
    contenido: bytes,
) -> MetadatosScript:
    """
    Almacena un script en el repositorio correspondiente.

    Valida el archivo, genera sus metadatos y comprueba
    la integridad del contenido escrito antes de publicar
    el archivo con su nombre definitivo.

    Args:
        destino: Directorio autorizado de almacenamiento.
        nombre: Nombre original del archivo recibido.
        contenido: Contenido binario del script.

    Returns:
        Metadatos del archivo almacenado.
    """

    _validar_destino(destino)

    script = validar_script(
        nombre,
        contenido,
    )

    metadatos = generar_metadatos(script)

    directorio = _obtener_directorio(destino)

    ruta_final = (
        directorio / metadatos.nombre_almacenamiento
    )

    with NamedTemporaryFile(
        mode="w+b",
        dir=directorio,
        prefix=".carga-",
        delete=True,
    ) as temporal:

        temporal.write(script.contenido)
        temporal.flush()
        temporal.seek(0)

        contenido_almacenado = temporal.read()

        if not verificar_integridad(
            contenido_almacenado,
            metadatos.sha256,
        ):
            raise OSError(
                "Falló la comprobación de integridad."
            )

        os.fchmod(
            temporal.fileno(),
            PERMISOS_ARCHIVO,
        )

        os.fsync(
            temporal.fileno()
        )

        os.link(
            temporal.name,
            ruta_final,
            follow_symlinks=False,
        )

    return metadatos


def leer_script(
    destino: Destino,
    identificador: UUID,
) -> bytes:
    """
    Lee un script almacenado sin modificarlo.

    La apertura rechaza enlaces simbólicos y no se bloquea ante
    archivos especiales. El tipo y el tamaño se comprueban sobre
    el descriptor abierto para evitar sustituciones intermedias.

    Args:
        destino: Directorio autorizado de almacenamiento.
        identificador: UUID asignado al archivo.

    Returns:
        Contenido original del script.

    Raises:
        ValueError: Si los argumentos son inválidos.
        OSError: Si el archivo no existe, no es regular, excede
            el tamaño permitido o no puede leerse.
    """

    _validar_destino(destino)
    identificador = _validar_identificador(
        identificador
    )

    ruta = (
        _obtener_directorio(destino)
        / f"{identificador}.py"
    )

    descriptor = os.open(
        ruta,
        os.O_RDONLY
        | os.O_NOFOLLOW
        | os.O_NONBLOCK
        | os.O_CLOEXEC,
    )

    with os.fdopen(descriptor, "rb") as archivo:
        if not stat.S_ISREG(
            os.fstat(archivo.fileno()).st_mode
        ):
            raise OSError(
                "El recurso almacenado no es un archivo regular."
            )

        contenido = archivo.read(MAXIMO_BYTES_SCRIPT + 1)

    if len(contenido) > MAXIMO_BYTES_SCRIPT:
        raise OSError(
            "El archivo almacenado supera el tamaño permitido."
        )

    return contenido


def eliminar_script(
    destino: Destino,
    identificador: UUID,
) -> None:
    """
    Elimina un script previamente almacenado.

    La ruta se construye exclusivamente con un destino
    enumerado y un UUID versión 4. La apertura del directorio
    rechaza enlaces simbólicos y la eliminación se realiza
    de forma relativa a su descriptor.

    Args:
        destino: Directorio autorizado de almacenamiento.
        identificador: UUID asignado al archivo.

    Raises:
        ValueError: Si los argumentos son inválidos.
        NotADirectoryError: Si el destino no es válido.
        FileNotFoundError: Si el archivo no existe.
        OSError: Si la eliminación no puede completarse.
    """

    _validar_destino(destino)
    identificador = _validar_identificador(
        identificador
    )

    directorio = _obtener_directorio(destino)

    nombre = f"{identificador}.py"

    banderas = os.O_RDONLY

    if hasattr(os, "O_DIRECTORY"):
        banderas |= os.O_DIRECTORY

    if hasattr(os, "O_NOFOLLOW"):
        banderas |= os.O_NOFOLLOW

    descriptor = os.open(
        directorio,
        banderas,
    )

    try:
        os.unlink(
            nombre,
            dir_fd=descriptor,
        )

        os.fsync(descriptor)

    finally:
        os.close(descriptor)

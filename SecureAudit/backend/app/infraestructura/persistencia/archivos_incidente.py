"""
Persistencia de metadatos de archivos de incidentes de SecureAudit.

Permite registrar y recuperar la información de los scripts
de inicialización y verificación asociados a los incidentes
del catálogo STRIDE.

Las rutas se construyen mediante identificadores UUID generados
por el repositorio y las huellas SHA-256 se comprueban antes
de realizar las operaciones de persistencia.

Se utilizan consultas parametrizadas mediante SQLAlchemy
y objetos inmutables para representar los registros recuperados.

El control de las transacciones corresponde a la capa
de servicios.
"""

import re

from dataclasses import dataclass
from enum import Enum
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.infraestructura.almacenamiento.integridad import (
    MetadatosScript,
)


ID_MAXIMO_BIGINT = 9223372036854775807

PATRON_SHA256 = re.compile(
    r"[0-9a-fA-F]{64}"
)


class TipoArchivoIncidente(str, Enum):
    """
    Define los tipos de archivos autorizados para los
    incidentes del catálogo STRIDE.
    """

    INICIALIZACION = "INICIALIZACION"

    VERIFICACION_ENTRADA = "VERIFICACION_ENTRADA"

    VERIFICACION_FINAL = "VERIFICACION_FINAL"


@dataclass(frozen=True)
class ArchivoIncidente:
    """
    Representa los metadatos de un archivo registrado.

    La ruta corresponde al nombre relativo del archivo
    dentro del repositorio de incidentes.
    """

    id_archivo: int
    tipo: TipoArchivoIncidente
    ruta: str
    sha256: str
    id_incidente: int


def _validar_id_incidente(
    id_incidente: int,
) -> None:
    """
    Comprueba que el identificador del incidente sea válido.

    Args:
        id_incidente: Identificador del incidente asociado.

    Raises:
        ValueError: Si el identificador es inválido.
    """
    if (
        type(id_incidente) is not int
        or not 1 <= id_incidente <= ID_MAXIMO_BIGINT
    ):
        raise ValueError(
            "El identificador del incidente es inválido."
        )


def _validar_metadatos(
    metadatos: MetadatosScript,
) -> None:
    """
    Comprueba la estructura de los metadatos proporcionados
    por el componente de almacenamiento.

    Args:
        metadatos: Información del archivo almacenado.

    Raises:
        TypeError: Si el objeto recibido es incorrecto.
        ValueError: Si el UUID, la huella o el tamaño
            presentan valores inválidos.
    """
    if not isinstance(metadatos, MetadatosScript):
        raise TypeError(
            "Los metadatos del archivo son inválidos."
        )

    if (
        not isinstance(metadatos.identificador, UUID)
        or metadatos.identificador.version != 4
    ):
        raise ValueError(
            "El identificador del archivo es inválido."
        )

    if (
        not isinstance(metadatos.sha256, str)
        or not PATRON_SHA256.fullmatch(metadatos.sha256)
    ):
        raise ValueError(
            "La huella SHA-256 es inválida."
        )

    if (
        type(metadatos.tamano) is not int
        or metadatos.tamano <= 0
    ):
        raise ValueError(
            "El tamaño del archivo es inválido."
        )


def registrar_archivo_incidente(
    conexion: Connection,
    id_incidente: int,
    tipo: TipoArchivoIncidente,
    metadatos: MetadatosScript,
) -> int:
    """
    Registra los metadatos de un archivo asociado a un incidente.

    El nombre de almacenamiento se obtiene exclusivamente
    del identificador UUID generado por el repositorio.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente asociado.
        tipo: Función del script dentro del escenario.
        metadatos: Metadatos devueltos por el repositorio.

    Returns:
        Identificador del archivo registrado.

    Raises:
        ValueError: Si los datos proporcionados son inválidos.
        TypeError: Si los metadatos son incorrectos.
        SQLAlchemyError: Si ocurre un error de persistencia.
    """
    _validar_id_incidente(id_incidente)

    if not isinstance(tipo, TipoArchivoIncidente):
        raise ValueError(
            "El tipo de archivo no está autorizado."
        )

    _validar_metadatos(metadatos)

    consulta = text("""
        INSERT INTO public.archivo_incidente (
            tipo,
            ruta,
            sha256,
            id_incidente
        )
        VALUES (
            :tipo,
            :ruta,
            :sha256,
            :id_incidente
        )
        RETURNING id_archivo
    """)

    parametros = {
        "tipo": tipo.value,
        "ruta": f"{metadatos.identificador}.py",
        "sha256": metadatos.sha256.lower(),
        "id_incidente": id_incidente,
    }

    resultado = conexion.execute(
        consulta,
        parametros,
    )

    return resultado.scalar_one()


def listar_archivos_incidente(
    conexion: Connection,
    id_incidente: int,
) -> list[ArchivoIncidente]:
    """
    Recupera los metadatos de los archivos asociados a un
    incidente del catálogo STRIDE.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente solicitado.

    Returns:
        Lista de archivos registrados o una lista vacía
        cuando no existen archivos asociados.

    Raises:
        ValueError: Si el identificador es inválido.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    _validar_id_incidente(id_incidente)

    consulta = text("""
        SELECT
            id_archivo,
            tipo,
            ruta,
            sha256,
            id_incidente
        FROM public.archivo_incidente
        WHERE id_incidente = :id_incidente
        ORDER BY id_archivo ASC
    """)

    resultado = conexion.execute(
        consulta,
        {"id_incidente": id_incidente},
    )

    registros = resultado.mappings().all()

    return [
        ArchivoIncidente(
            id_archivo=registro["id_archivo"],
            tipo=TipoArchivoIncidente(registro["tipo"]),
            ruta=registro["ruta"],
            sha256=registro["sha256"],
            id_incidente=registro["id_incidente"],
        )
        for registro in registros
    ]


def obtener_archivo_incidente(
    conexion: Connection,
    id_incidente: int,
    tipo: TipoArchivoIncidente,
) -> ArchivoIncidente | None:
    """
    Recupera un archivo específico de un incidente mediante
    su tipo de participación dentro del escenario.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente.
        tipo: Tipo de archivo solicitado.

    Returns:
        Metadatos del archivo encontrado o None si no existe.

    Raises:
        ValueError: Si el identificador o el tipo son inválidos.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    _validar_id_incidente(id_incidente)

    if not isinstance(tipo, TipoArchivoIncidente):
        raise ValueError(
            "El tipo de archivo no está autorizado."
        )

    consulta = text("""
        SELECT
            id_archivo,
            tipo,
            ruta,
            sha256,
            id_incidente
        FROM public.archivo_incidente
        WHERE id_incidente = :id_incidente
          AND tipo = :tipo
    """)

    resultado = conexion.execute(
        consulta,
        {
            "id_incidente": id_incidente,
            "tipo": tipo.value,
        },
    )

    registro = resultado.mappings().one_or_none()

    if registro is None:
        return None

    return ArchivoIncidente(
        id_archivo=registro["id_archivo"],
        tipo=TipoArchivoIncidente(registro["tipo"]),
        ruta=registro["ruta"],
        sha256=registro["sha256"],
        id_incidente=registro["id_incidente"],
    )
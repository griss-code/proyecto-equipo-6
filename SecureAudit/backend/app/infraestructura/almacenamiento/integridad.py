"""
Componente de identificación e integridad de archivos de SecureAudit.

Genera identificadores UUID versión 4 para establecer nombres
de almacenamiento independientes de los proporcionados por
los usuarios.

Calcula huellas criptográficas SHA-256 sobre los bytes originales
de los scripts y permite comprobar su integridad mediante
una referencia previamente registrada.

Este componente no modifica el contenido de los archivos,
no realiza operaciones de almacenamiento y no ejecuta
el código recibido.
"""

import hashlib
import hmac
import re

from dataclasses import dataclass
from uuid import UUID, uuid4

from app.core.validaciones.archivos import (
    ScriptValidado,
)


# Representación hexadecimal de una huella SHA-256.
PATRON_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class MetadatosScript:
    """
    Representa los metadatos de identificación e integridad
    de un script procesado por SecureAudit.

    El identificador permite establecer un nombre independiente
    del nombre original y la huella permite comprobar el
    contenido durante las etapas posteriores.
    """

    identificador: UUID
    sha256: str
    tamano: int

    @property
    def nombre_almacenamiento(self) -> str:
        """
        Construye el nombre de almacenamiento del archivo.

        Returns:
            Identificador UUID acompañado de la extensión Python.
        """
        return f"{self.identificador}.py"


def generar_identificador() -> UUID:
    """
    Genera un identificador aleatorio UUID versión 4.

    El identificador se utiliza para evitar la dependencia
    de nombres de archivo proporcionados por el usuario.

    Returns:
        Identificador UUID generado por el servidor.
    """
    return uuid4()


def interpretar_nombre_almacenamiento(nombre: str) -> UUID:
    """
    Obtiene el UUID de un nombre de almacenamiento.

    Solo se acepta la forma canónica "<uuid4>.py", lo que excluye
    directorios, rutas relativas y nombres originales.

    Args:
        nombre: Nombre registrado en la base de datos.

    Returns:
        Identificador UUID versión 4 del archivo.

    Raises:
        ValueError: Si el nombre no tiene la forma esperada.
    """
    try:
        identificador = UUID(nombre.removesuffix(".py"))

    except (AttributeError, ValueError):
        raise ValueError(
            "El nombre de almacenamiento es inválido."
        ) from None

    if (
        identificador.version != 4
        or nombre != f"{identificador}.py"
    ):
        raise ValueError(
            "El nombre de almacenamiento es inválido."
        )

    return identificador


def calcular_sha256(contenido: bytes) -> str:
    """
    Calcula la huella criptográfica SHA-256 de un contenido.

    La operación se realiza directamente sobre los bytes
    originales, sin aplicar conversiones de codificación
    ni modificaciones al contenido.

    Args:
        contenido: Contenido binario del archivo.

    Returns:
        Huella SHA-256 en formato hexadecimal de 64 caracteres.

    Raises:
        TypeError: Si el contenido no es de tipo bytes.
    """
    if not isinstance(contenido, bytes):
        raise TypeError(
            "El contenido debe proporcionarse en bytes."
        )

    return hashlib.sha256(contenido).hexdigest()


def verificar_integridad(
    contenido: bytes,
    sha256_esperado: str,
) -> bool:
    """
    Comprueba la integridad de un archivo mediante SHA-256.

    Calcula nuevamente la huella del contenido recibido
    y la compara con la referencia esperada mediante
    una función de comparación segura.

    Args:
        contenido: Contenido binario que se desea comprobar.
        sha256_esperado: Huella registrada previamente.

    Returns:
        True si las huellas coinciden o False si el contenido
        es diferente.

    Raises:
        TypeError: Si el contenido no es de tipo bytes.
        ValueError: Si la huella esperada tiene un formato
            hexadecimal inválido.
    """
    if (
        not isinstance(sha256_esperado, str)
        or not PATRON_SHA256.fullmatch(
            sha256_esperado.lower()
        )
    ):
        raise ValueError(
            "La huella SHA-256 proporcionada es inválida."
        )

    sha256_calculado = calcular_sha256(contenido)

    return hmac.compare_digest(
        sha256_calculado,
        sha256_esperado.lower(),
    )


def generar_metadatos(
    script: ScriptValidado,
) -> MetadatosScript:
    """
    Genera los metadatos de un script previamente validado.

    Asigna un identificador UUID y calcula la huella SHA-256
    y el tamaño real del contenido.

    Args:
        script: Archivo procesado por el componente de validación.

    Returns:
        Metadatos de identificación e integridad del script.

    Raises:
        TypeError: Si el objeto recibido no corresponde
            al modelo de archivo validado.
    """
    if not isinstance(script, ScriptValidado):
        raise TypeError(
            "Se requiere un script previamente validado."
        )

    return MetadatosScript(
        identificador=generar_identificador(),
        sha256=calcular_sha256(script.contenido),
        tamano=script.tamano,
    )
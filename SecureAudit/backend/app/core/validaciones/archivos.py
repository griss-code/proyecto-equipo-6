"""
Validación de archivos Python de SecureAudit.

Comprueba las restricciones aplicables a los scripts de
inicialización, verificación y solución proporcionados por
los auditores y analistas.

Se valida el nombre del archivo, la extensión, el tamaño,
la codificación y la presencia de caracteres de control.

El contenido original se conserva en bytes para permitir
su almacenamiento y el cálculo posterior de su huella
criptográfica sin modificar los datos recibidos.

Este componente no ejecuta el código proporcionado ni
determina si su comportamiento es seguro.
"""

import re

from dataclasses import dataclass, field


# Tamaño máximo permitido por archivo: 256 KiB.
MAXIMO_BYTES_SCRIPT = 256 * 1024

# Nombre base de hasta 100 caracteres y extensión Python.
PATRON_NOMBRE = re.compile(
    r"[A-Za-z0-9_][A-Za-z0-9_-]{0,99}\.[pP][yY]"
)


@dataclass(frozen=True)
class ScriptValidado:
    """
    Representa el contenido de un archivo que ha superado
    las comprobaciones estructurales de entrada.

    El contenido se excluye de la representación textual
    para reducir su exposición accidental en los registros.
    """

    contenido: bytes = field(repr=False)

    @property
    def tamano(self) -> int:
        """
        Obtiene el tamaño real del contenido recibido.

        Returns:
            Cantidad de bytes del archivo.
        """
        return len(self.contenido)


def validar_script(
    nombre: str,
    contenido: bytes,
) -> ScriptValidado:
    """
    Comprueba las restricciones de entrada de un archivo Python.

    El nombre proporcionado por el usuario se utiliza únicamente
    durante la validación. El almacenamiento deberá utilizar
    un identificador generado por el servidor.

    El contenido se decodifica temporalmente para comprobar
    su codificación y los caracteres permitidos, conservando
    los bytes originales.

    Args:
        nombre: Nombre original del archivo recibido.
        contenido: Contenido binario del archivo.

    Returns:
        Objeto con el contenido validado del script.

    Raises:
        TypeError: Si el contenido no se proporciona en bytes.
        ValueError: Si el archivo incumple las restricciones.
    """
    if (
        not isinstance(nombre, str)
        or not PATRON_NOMBRE.fullmatch(nombre)
    ):
        raise ValueError(
            "El nombre del archivo Python es inválido."
        )

    if not isinstance(contenido, bytes):
        raise TypeError(
            "El contenido debe recibirse en bytes."
        )

    if len(contenido) > MAXIMO_BYTES_SCRIPT:
        raise ValueError(
            "El archivo supera el tamaño permitido."
        )

    try:
        texto = contenido.decode("utf-8-sig")

    except UnicodeDecodeError:
        raise ValueError(
            "El archivo debe utilizar UTF-8."
        ) from None

    if not texto.strip():
        raise ValueError(
            "El archivo está vacío."
        )

    if any(
        not caracter.isprintable()
        and caracter not in "\r\n\t"
        for caracter in texto
    ):
        raise ValueError(
            "El archivo contiene caracteres no permitidos."
        )

    return ScriptValidado(
        contenido=contenido,
    )
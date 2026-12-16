"""
Comprobación del directorio temporal del trabajador de análisis.

Las copias de las soluciones solo deben crearse en un directorio
propio y privado. Este módulo no modifica sus permisos: una
configuración insegura debe corregirla el administrador.
"""

import os
import stat

from pathlib import Path
from tempfile import mkdtemp


PERMISOS_AJENOS = stat.S_IRWXG | stat.S_IRWXO


class ErrorDirectorioTemporal(Exception):
    """Indica que el directorio temporal no puede utilizarse."""


def comprobar_directorio_temporal(directorio: Path) -> None:
    """
    Comprueba que el directorio sea real, propio y privado.

    El propietario se compara con la cuenta efectiva, que el
    trabajador valida al iniciarse. Se utiliza lstat para no
    seguir un enlace simbólico.

    Args:
        directorio: Directorio base de las copias temporales.

    Raises:
        ErrorDirectorioTemporal: Si no existe, no es seguro o no
            permite crear y eliminar directorios. El mensaje no
            incluye la ruta.
    """
    try:
        datos = os.lstat(directorio)

        if (
            not stat.S_ISDIR(datos.st_mode)
            or datos.st_uid != os.geteuid()
            or datos.st_mode & PERMISOS_AJENOS
        ):
            raise ErrorDirectorioTemporal(
                "El directorio temporal no es seguro."
            )

        os.rmdir(mkdtemp(
            prefix="comprobacion-",
            dir=directorio,
        ))

    except OSError:
        raise ErrorDirectorioTemporal(
            "El directorio temporal no está disponible."
        ) from None

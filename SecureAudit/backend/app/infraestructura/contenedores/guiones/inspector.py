"""
Describe el estado de un escenario sin modificarlo.

Se ejecuta en el contenedor de soporte, con el escenario en solo
lectura. No sigue enlaces simbólicos ni abre archivos especiales. El
volumen limita el número de objetos y su tamaño.
"""

import hashlib
import json
import os
import stat
import sys


def calcular_huella(ruta: str) -> str | None:
    """Calcula la huella de un archivo regular o devuelve None."""
    try:
        descriptor = os.open(
            ruta,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        )

        with os.fdopen(descriptor, "rb") as archivo:
            return hashlib.file_digest(archivo, "sha256").hexdigest()

    except OSError:
        return None


def calcular_huella_enlace(ruta: str) -> str | None:
    """Calcula la huella del destino de un enlace, sin seguirlo."""
    try:
        return hashlib.sha256(
            os.fsencode(os.readlink(ruta))
        ).hexdigest()

    except OSError:
        return None


def describir(ruta: str) -> dict:
    """
    Obtiene los atributos de un objeto.

    La solución puede impedir el acceso a un directorio. Ese objeto
    se describe como OTRO para que el motor lo rechace.
    """
    try:
        datos = os.lstat(ruta)

    except OSError:
        return {
            "tipo": "OTRO",
            "permisos": 0,
            "propietario": -1,
            "grupo": -1,
            "enlaces": 0,
            "inodo": 0,
            "sha256": None,
        }

    if stat.S_ISREG(datos.st_mode):
        tipo = "ARCHIVO"
    elif stat.S_ISDIR(datos.st_mode):
        tipo = "DIRECTORIO"
    elif stat.S_ISLNK(datos.st_mode):
        tipo = "ENLACE"
    else:
        tipo = "OTRO"

    huella = None

    if tipo == "ARCHIVO":
        huella = calcular_huella(ruta)
    elif tipo == "ENLACE":
        huella = calcular_huella_enlace(ruta)

    return {
        "tipo": tipo,
        "permisos": stat.S_IMODE(datos.st_mode),
        "propietario": datos.st_uid,
        "grupo": datos.st_gid,
        # En un directorio dependen de su contenido.
        "enlaces": 0 if tipo == "DIRECTORIO" else datos.st_nlink,
        "inodo": datos.st_ino,
        "sha256": huella,
    }


def main() -> None:
    """Imprime los objetos por ruta relativa."""
    raiz = sys.argv[1]
    objetos = {".": describir(raiz)}

    # Los directorios ilegibles aparecen, aunque sin contenido.
    for directorio, subdirectorios, archivos in os.walk(raiz):
        for nombre in subdirectorios + archivos:
            ruta = os.path.join(directorio, nombre)
            objetos[os.path.relpath(ruta, raiz)] = describir(ruta)

    print(json.dumps(objetos))


if __name__ == "__main__":
    main()

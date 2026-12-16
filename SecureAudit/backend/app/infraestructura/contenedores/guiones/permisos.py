"""
Aplica permisos a objetos existentes de un escenario nuevo.

El motor lo utiliza para reproducir solo los cambios de permisos de
una solución. Recibe un objeto JSON con permisos por ruta relativa.
"""

import json
import os
import sys


def main() -> None:
    """Aplica primero los permisos de las rutas más profundas."""
    permisos = json.loads(sys.argv[1])

    for ruta in sorted(permisos, key=len, reverse=True):
        if not os.path.islink(ruta):
            os.chmod(ruta, permisos[ruta])


if __name__ == "__main__":
    main()

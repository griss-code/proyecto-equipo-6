"""
Comprobación del aislamiento antes de ejecutar soluciones.

Ejecuta una sonda con las mismas opciones que recibirá una solución y
exige que todas las restricciones estén realmente aplicadas.
"""

import json

from pathlib import Path

from app.infraestructura.contenedores.cliente import ClienteDocker

from app.infraestructura.contenedores.entorno import (
    ESCENARIO_MIB,
    MAXIMO_PROCESOS,
    MEMORIA_MIB,
    TEMPORAL_MIB,
    USUARIO,
    EntornoAislado,
    leer_guion,
)

from app.infraestructura.contenedores.errores import (
    ErrorAislamiento,
)


MIB = 1024 * 1024

CONDICIONES = {
    "usuarios": [str(USUARIO)],
    "grupos": [str(USUARIO)],
    "capacidades": [0],
    "sin_privilegios_nuevos": "1",
    # 2 corresponde al modo de filtro.
    "seccomp": "2",
    "raiz_sin_privilegios": True,
    # Medio procesador en cada periodo de 100 ms.
    "cpu": "50000 100000",
    "memoria": str(MEMORIA_MIB * MIB),
    "intercambio": "0",
    "procesos": str(MAXIMO_PROCESOS),
    "procesos_creados": MAXIMO_PROCESOS,
    "memoria_limitada": True,
    "interfaces": ["lo"],
    "escribibles": [],
    "escenario_escribible": True,
    "capacidad_escenario": ESCENARIO_MIB * MIB,
    "capacidad_temporal": TEMPORAL_MIB * MIB,
    "scripts": ["sonda.py"],
    "rutas_ajenas": [],
}


def comprobar_aislamiento(
    cliente: ClienteDocker,
    directorio_temporal: Path,
) -> None:
    """
    Exige que el entorno aplique todas las restricciones.

    Raises:
        ErrorAislamiento: Si alguna no se cumple. El mensaje solo
            incluye los nombres de las condiciones.
        ErrorContenedores: Si la sonda no puede ejecutarse.
    """
    cliente.comprobar_servidor()

    with EntornoAislado(cliente, directorio_temporal) as entorno:
        proceso = entorno.ejecutar_script(
            "sonda",
            leer_guion("sonda.py"),
        )

    try:
        datos = json.loads(proceso.salida)
        incumplidas = [
            nombre
            for nombre, esperado in CONDICIONES.items()
            if datos[nombre] != esperado
        ]

    except (ValueError, KeyError, TypeError):
        raise ErrorAislamiento(
            "La sonda de aislamiento no terminó correctamente."
        ) from None

    if incumplidas:
        raise ErrorAislamiento(
            "Restricciones no aplicadas: " + ", ".join(incumplidas)
        )

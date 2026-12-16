"""
Identificadores intercambiados con SonarQube.

Genera la clave de proyecto de cada solución y valida los
identificadores que devuelven SonarScanner y la API.
"""

import re

from app.infraestructura.sonarqube.errores import (
    ErrorRespuestaSonarQube,
)


PATRON_IDENTIFICADOR = re.compile(r"[A-Za-z0-9_-]{1,200}")


def generar_clave_proyecto(id_solucion: int) -> str:
    """
    Genera la clave del proyecto a partir del ID numérico.

    Args:
        id_solucion: Identificador de la solución en PostgreSQL.

    Returns:
        Clave estable y exclusiva de la solución.

    Raises:
        ValueError: Si el identificador no es un entero positivo.
    """
    if type(id_solucion) is not int or id_solucion <= 0:
        raise ValueError(
            "El identificador de solución es inválido."
        )

    return f"secureaudit-solucion-{id_solucion}"


def validar_identificador(valor: object) -> str:
    """
    Valida un identificador recibido de SonarQube.

    Args:
        valor: Dato sin validar.

    Returns:
        Identificador con caracteres permitidos.

    Raises:
        ErrorRespuestaSonarQube: Si el formato es inesperado.
    """
    if (
        not isinstance(valor, str)
        or not PATRON_IDENTIFICADOR.fullmatch(valor)
    ):
        raise ErrorRespuestaSonarQube(
            "SonarQube devolvió un identificador inválido."
        )

    return valor

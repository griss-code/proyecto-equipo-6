"""
Protocolo local entre la API y el validador de incidentes.

Cada conexión transmite una solicitud JSON, terminada por el cierre
del envío, y una respuesta JSON de una línea.
"""

from pydantic import (
    Base64Bytes,
    BaseModel,
    ConfigDict,
    field_validator,
)

from app.core.validaciones.archivos import MAXIMO_BYTES_SCRIPT
from app.core.validaciones.casos_prueba import CasosPruebaIncidente
from app.core.validaciones.parametros import ParametrosIncidente


# Tres scripts en Base64, los parámetros y los casos de prueba.
MAXIMO_SOLICITUD = 8 * 1024 * 1024
MAXIMO_RESPUESTA = 256


class SolicitudValidacion(BaseModel):
    """Incidente que se desea comprobar antes de registrarlo."""

    model_config = ConfigDict(
        extra="forbid",
        hide_input_in_errors=True,
    )

    parametros: ParametrosIncidente
    casos: CasosPruebaIncidente
    inicializador: Base64Bytes
    verificador: Base64Bytes
    verificador_entrada: Base64Bytes | None

    @field_validator(
        "inicializador",
        "verificador",
        "verificador_entrada",
    )
    @classmethod
    def validar_tamano(cls, contenido: bytes | None) -> bytes | None:
        """Limita el tamaño de cada script."""
        if contenido is not None and not (
            0 < len(contenido) <= MAXIMO_BYTES_SCRIPT
        ):
            raise ValueError("El tamaño del script es inválido.")

        return contenido

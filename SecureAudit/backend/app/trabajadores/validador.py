"""
Validador de incidentes de SecureAudit.

Atiende una solicitud de la API por un socket local y comprueba los
scripts del incidente con el mismo aislamiento que las soluciones.
systemd inicia un proceso por conexión con la cuenta
secureaudit_ejecutor, sin acceso a PostgreSQL ni al repositorio.
"""

import json
import logging
import signal
import sys

from typing import BinaryIO

from pydantic import ValidationError

from app.core.configuracion_contenedores import (
    ConfiguracionContenedores,
)

from app.core.ejecuciones.modelos import Motivo

from app.infraestructura.almacenamiento.temporales import (
    ErrorDirectorioTemporal,
    comprobar_directorio_temporal,
)

from app.infraestructura.contenedores.aislamiento import (
    comprobar_aislamiento,
)

from app.infraestructura.contenedores.cliente import ClienteDocker

from app.infraestructura.contenedores.errores import (
    ErrorContenedores,
)

from app.infraestructura.validacion.protocolo import (
    MAXIMO_SOLICITUD,
    SolicitudValidacion,
)

from app.servicios.ejecuciones.comprobar_contrato import (
    comprobar_contrato,
)

from app.servicios.ejecuciones.preparar_escenario import (
    construir_escenario,
)


logger = logging.getLogger(__name__)


def validar(
    contenido: bytes,
    configuracion: ConfiguracionContenedores,
    cliente: ClienteDocker,
) -> Motivo | None:
    """
    Comprueba el incidente recibido.

    Raises:
        ErrorContenedores: Si el entorno no está disponible.
        ErrorDirectorioTemporal: Si el directorio no es seguro.
    """
    if len(contenido) > MAXIMO_SOLICITUD:
        return Motivo.INCIDENTE_INVALIDO

    try:
        solicitud = SolicitudValidacion.model_validate_json(contenido)
        escenario = construir_escenario(
            solicitud.parametros,
            solicitud.casos,
            solicitud.inicializador,
            solicitud.verificador,
            solicitud.verificador_entrada,
        )

    except ValueError:
        return Motivo.INCIDENTE_INVALIDO

    directorio = configuracion.EJECUTOR_DIRECTORIO_TEMPORAL
    comprobar_directorio_temporal(directorio)
    comprobar_aislamiento(cliente, directorio)

    return comprobar_contrato(cliente, directorio, escenario)


def atender(entrada: BinaryIO, salida: BinaryIO) -> int:
    """
    Atiende una solicitud con una respuesta controlada.

    Returns:
        Código de salida del proceso.
    """
    codigo = 0

    try:
        configuracion = ConfiguracionContenedores()
        motivo = validar(
            entrada.read(MAXIMO_SOLICITUD + 1),
            configuracion,
            ClienteDocker(
                configuracion.EJECUTOR_SOCKET,
                configuracion.EJECUTOR_IMAGEN,
            ),
        )
        respuesta = (
            {"compatible": True}
            if motivo is None
            else {"motivo": motivo.value}
        )

    except (
        ValidationError,
        ErrorContenedores,
        ErrorDirectorioTemporal,
        OSError,
    ) as error:
        logger.error(
            "Validación no disponible. Tipo de error: %s",
            type(error).__name__,
        )
        respuesta = {"error": "NO_DISPONIBLE"}
        codigo = 1

    salida.write(json.dumps(respuesta).encode("ascii") + b"\n")
    salida.flush()

    return codigo


def _detener(*_: object) -> None:
    """Convierte SIGTERM en una salida que elimina los recursos."""
    raise SystemExit(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    signal.signal(signal.SIGTERM, _detener)
    sys.exit(atender(sys.stdin.buffer, sys.stdout.buffer))

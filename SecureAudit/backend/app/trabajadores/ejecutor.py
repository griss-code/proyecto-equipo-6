"""
Trabajador independiente de ejecución dinámica de SecureAudit.

Ejecuta de una en una las soluciones aprobadas por el análisis
estático, en contenedores de un daemon de Docker rootless propio y
con la cuenta secureaudit_ejecutor.

Ejecución:

    python -m app.trabajadores.ejecutor [--una-vez]
"""

import argparse
import logging
import os
import pwd
import signal
import sys
import time

from types import FrameType

from pydantic import ValidationError
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.configuracion_ejecutor import (
    ConfiguracionEjecutor,
)

from app.infraestructura.almacenamiento.temporales import (
    ErrorDirectorioTemporal,
    comprobar_directorio_temporal,
)

from app.infraestructura.contenedores.aislamiento import (
    comprobar_aislamiento,
)

from app.infraestructura.contenedores.cliente import ClienteDocker

from app.infraestructura.contenedores.entorno import (
    eliminar_recursos,
)

from app.infraestructura.contenedores.errores import (
    ErrorAislamiento,
    ErrorContenedores,
)

from app.infraestructura.persistencia.ejecuciones import (
    ErrorEjecucionPerdida,
)

from app.infraestructura.persistencia.fabrica_conexiones import (
    crear_motor_conexion,
)

from app.servicios.ejecuciones.ejecutar_solucion import (
    ContratosIncidentes,
    EjecucionRegistrada,
    ejecutar_siguiente,
)


CUENTA = "secureaudit_ejecutor"
INTERVALO_SEGUNDOS = 10

# La sonda se repite aunque no haya cambios en el servicio.
VIGENCIA_AISLAMIENTO_SEGUNDOS = 300

logger = logging.getLogger(__name__)


def comprobar_cuenta() -> bool:
    """Comprueba que el proceso utilice la cuenta prevista."""
    try:
        return pwd.getpwuid(os.geteuid()).pw_name == CUENTA

    except KeyError:
        return False


def _detener(senal: int, marco: FrameType | None) -> None:
    """Convierte SIGTERM en una salida que elimina los recursos."""
    raise SystemExit(0)


class Ejecutor:
    """Procesa soluciones mientras el aislamiento sea vigente."""

    def __init__(
        self,
        motor: Engine,
        configuracion: ConfiguracionEjecutor,
        cliente: ClienteDocker,
    ) -> None:
        """Conserva las dependencias del trabajador."""
        self._motor = motor
        self._configuracion = configuracion
        self._cliente = cliente
        self._vigencia = 0.0
        self._contratos = ContratosIncidentes()

    def procesar(self) -> EjecucionRegistrada | None:
        """
        Procesa una solución si el entorno es seguro.

        El aislamiento se comprueba antes del reclamo: si no está
        disponible, las soluciones continúan pendientes.

        Raises:
            ErrorDirectorioTemporal: Si el directorio no es seguro.
            ErrorContenedores: Si falta el aislamiento.
            ErrorEjecucionPerdida: Si la evaluación cambió.
            SQLAlchemyError: Si falla PostgreSQL.
        """
        directorio = (
            self._configuracion.EJECUTOR_DIRECTORIO_TEMPORAL
        )
        comprobar_directorio_temporal(directorio)

        if time.monotonic() >= self._vigencia:
            self._vigencia = 0.0
            comprobar_aislamiento(self._cliente, directorio)
            self._vigencia = (
                time.monotonic() + VIGENCIA_AISLAMIENTO_SEGUNDOS
            )

        self._cliente.comprobar_servidor()

        registrada = ejecutar_siguiente(
            self._motor,
            self._configuracion,
            self._cliente,
            self._contratos,
        )

        if registrada is not None:
            veredicto = registrada.veredicto

            logger.info(
                "Solución %d: %s. Motivo: %s. Caso: %s",
                registrada.id_solucion,
                veredicto.resultado.value,
                veredicto.motivo.value,
                veredicto.id_caso or "-",
            )

        return registrada

    def ejecutar(self, una_vez: bool) -> int:
        """
        Procesa soluciones hasta recibir una señal.

        Returns:
            0 si terminó correctamente o 1 si el servicio no estuvo
            disponible.
        """
        while True:
            registrada = None
            codigo = 0

            try:
                registrada = self.procesar()

            except ErrorAislamiento as error:
                codigo = 1
                # Sus mensajes solo nombran las restricciones.
                logger.error("Aislamiento insuficiente. %s", error)

            except (
                ErrorDirectorioTemporal,
                ErrorContenedores,
                ErrorEjecucionPerdida,
                SQLAlchemyError,
            ) as error:
                codigo = 1
                logger.error(
                    "Ejecución no disponible. Tipo de error: %s",
                    type(error).__name__,
                )

            if una_vez:
                return codigo

            if registrada is None:
                time.sleep(INTERVALO_SEGUNDOS)


def main() -> int:
    """
    Valida el entorno e inicia el trabajador.

    Returns:
        Código de salida del proceso.
    """
    analizador = argparse.ArgumentParser(
        description="Ejecución dinámica de soluciones.",
    )
    analizador.add_argument(
        "--una-vez",
        action="store_true",
        help="procesa como máximo una solución y termina",
    )
    opciones = analizador.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    if not comprobar_cuenta():
        logger.error("Se requiere la cuenta %s.", CUENTA)
        return 2

    try:
        configuracion = ConfiguracionEjecutor()

    except ValidationError:
        logger.error("La configuración es inválida.")
        return 2

    signal.signal(signal.SIGTERM, _detener)

    motor = crear_motor_conexion(configuracion)
    cliente = ClienteDocker(
        configuracion.EJECUTOR_SOCKET,
        configuracion.EJECUTOR_IMAGEN,
    )

    try:
        try:
            eliminar_recursos(cliente)

        except ErrorContenedores:
            # El daemon puede no estar listo: se comprueba después.
            logger.warning("No se comprobaron restos anteriores.")

        return Ejecutor(
            motor,
            configuracion,
            cliente,
        ).ejecutar(opciones.una_vez)

    except KeyboardInterrupt:
        return 0

    finally:
        motor.dispose()


if __name__ == "__main__":
    sys.exit(main())

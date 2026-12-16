"""
Trabajador independiente de análisis estático de SecureAudit.

Procesa las soluciones pendientes de una en una, en un proceso
separado de la API y con la cuenta secureaudit_evaluador.

Ejecución:

    python -m app.trabajadores.evaluador [--una-vez]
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

from app.core.configuracion_evaluador import (
    ConfiguracionEvaluador,
)

from app.infraestructura.almacenamiento.temporales import (
    ErrorDirectorioTemporal,
    comprobar_directorio_temporal,
)

from app.infraestructura.persistencia.evaluaciones import (
    ErrorReclamoPerdido,
)

from app.infraestructura.persistencia.fabrica_conexiones import (
    crear_motor_conexion,
)

from app.infraestructura.sonarqube.cliente import (
    ClienteSonarQube,
)

from app.infraestructura.sonarqube.errores import (
    ErrorSonarQube,
)

from app.infraestructura.sonarqube.escaner import (
    comprobar_escaner,
)

from app.servicios.evaluaciones.analizar_solucion import (
    AnalisisRegistrado,
    analizar_siguiente,
)


CUENTA = "secureaudit_evaluador"
INTERVALO_SEGUNDOS = 10

logger = logging.getLogger(__name__)


def comprobar_cuenta() -> bool:
    """
    Comprueba que el proceso utilice la cuenta prevista.

    Evita que el trabajador se inicie por error como root o con
    una cuenta que pueda modificar las soluciones.

    Returns:
        True si la cuenta efectiva es secureaudit_evaluador.
    """
    try:
        return pwd.getpwuid(os.geteuid()).pw_name == CUENTA

    except KeyError:
        return False


def _detener(senal: int, marco: FrameType | None) -> None:
    """
    Convierte SIGTERM en una salida ordenada.

    La acción predeterminada termina el proceso sin ejecutar los
    bloques finally, y dejaría temporales y procesos activos.
    """
    raise SystemExit(0)


def procesar(
    motor: Engine,
    configuracion: ConfiguracionEvaluador,
    cliente: ClienteSonarQube,
) -> AnalisisRegistrado | None:
    """
    Procesa una solución si el entorno de análisis está listo.

    La comprobación previa evita que una caída prolongada o una
    configuración incorrecta marquen como ERROR todas las soluciones
    pendientes.

    Returns:
        Resultado registrado o None si no hay soluciones.

    Raises:
        ErrorDirectorioTemporal: Si el directorio no es seguro.
        ErrorSonarQube: Si SonarScanner o SonarQube no están
            disponibles.
        ErrorReclamoPerdido: Si se perdió la evaluación.
        SQLAlchemyError: Si falla PostgreSQL.
    """
    comprobar_directorio_temporal(
        configuracion.EVALUADOR_DIRECTORIO_TEMPORAL
    )
    comprobar_escaner(configuracion.SONAR_SCANNER_PATH)
    cliente.comprobar_disponibilidad()

    analisis = analizar_siguiente(
        motor,
        configuracion,
        cliente,
    )

    if analisis is not None:
        logger.info(
            "Solución %d: %s",
            analisis.id_solucion,
            analisis.estado.value,
        )

    return analisis


def ejecutar(
    motor: Engine,
    configuracion: ConfiguracionEvaluador,
    cliente: ClienteSonarQube,
    una_vez: bool,
) -> int:
    """
    Procesa soluciones hasta recibir una señal de terminación.

    Args:
        motor: Motor con las credenciales del trabajador.
        configuracion: Configuración validada del trabajador.
        cliente: Cliente de la API de SonarQube.
        una_vez: Si es True, procesa como máximo una solución.

    Returns:
        Código de salida: 0 si terminó correctamente o 1 si el
        servicio no estuvo disponible.
    """
    while True:
        analisis = None
        codigo = 0

        try:
            analisis = procesar(motor, configuracion, cliente)

        except (
            ErrorDirectorioTemporal,
            ErrorSonarQube,
            ErrorReclamoPerdido,
            SQLAlchemyError,
        ) as error:
            codigo = 1

            logger.error(
                "Análisis no disponible. Tipo de error: %s",
                type(error).__name__,
            )

        if una_vez:
            return codigo

        if analisis is None:
            time.sleep(INTERVALO_SEGUNDOS)


def main() -> int:
    """
    Valida el entorno e inicia el trabajador.

    Returns:
        Código de salida del proceso.
    """
    analizador = argparse.ArgumentParser(
        description="Análisis estático de soluciones.",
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
    # HTTPX registra la dirección de cada consulta.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if not comprobar_cuenta():
        logger.error("Se requiere la cuenta %s.", CUENTA)
        return 2

    try:
        configuracion = ConfiguracionEvaluador()

    except ValidationError:
        logger.error("La configuración es inválida.")
        return 2

    signal.signal(signal.SIGTERM, _detener)

    motor = crear_motor_conexion(configuracion)
    cliente = ClienteSonarQube(
        configuracion.SONAR_URL,
        configuracion.SONAR_TOKEN,
    )

    try:
        return ejecutar(
            motor,
            configuracion,
            cliente,
            opciones.una_vez,
        )

    except KeyboardInterrupt:
        return 0

    finally:
        cliente.cerrar()
        motor.dispose()


if __name__ == "__main__":
    sys.exit(main())

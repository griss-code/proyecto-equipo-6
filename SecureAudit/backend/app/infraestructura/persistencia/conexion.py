"""
Módulo de administración de conexiones a la base de datos de SecureAudit.

Establece la comunicación con PostgreSQL mediante SQLAlchemy y psycopg,
utilizando las credenciales proporcionadas por el módulo de configuración.

Se administra un grupo de conexiones reutilizables (pool) para limitar
el consumo de recursos y evitar la creación innecesaria de conexiones.

Se establecen tiempos máximos de espera, se exige el cifrado de las
comunicaciones y se restringe la exposición de parámetros SQL en los
registros técnicos. Asimismo, se proporciona una función para comprobar
la disponibilidad de la base de datos.

La construcción del motor corresponde al módulo fabrica_conexiones,
compartido con los trabajadores independientes.
"""

import logging

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.configuracion import configuracion

from app.infraestructura.persistencia.fabrica_conexiones import (
    crear_motor_conexion,
)


logger = logging.getLogger(__name__)


def comprobar_conexion(motor: Engine) -> bool:
    """
    Comprueba la disponibilidad de PostgreSQL mediante una consulta
    que no requiere acceder a las tablas del sistema.

    Args:
        motor: Motor de conexión que se desea comprobar.

    Returns:
        True si la consulta se ejecuta correctamente.
        False si ocurre un error de acceso a la base de datos.
    """
    try:
        with motor.connect() as conexion:
            conexion.execute(text("SELECT 1"))
            return True

    except SQLAlchemyError as error:
        # Registrar el tipo de error sin exponer datos de conexión.
        logger.error(
            "No se pudo comprobar la conexión con PostgreSQL. "
            "Tipo de error: %s",
            type(error).__name__,
        )
        return False


# Motor compartido por los módulos de persistencia.
motor = crear_motor_conexion(configuracion)
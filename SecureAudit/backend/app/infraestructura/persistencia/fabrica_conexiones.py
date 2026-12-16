"""
Construcción de motores de conexión a PostgreSQL.

Reúne las funciones que no dependen de la configuración global de
la API, de modo que cada proceso pueda crear su motor con sus
propias credenciales.

Se limitan las conexiones simultáneas y los tiempos de espera, y
se ocultan los parámetros SQL en los errores.
"""

from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine

from app.core.configuracion_base_datos import (
    ConfiguracionBaseDatos,
)


# Límites y tiempos de espera del grupo de conexiones.
MAX_CONEXIONES_BASE = 5
MAX_CONEXIONES_ADICIONALES = 5
TIEMPO_ESPERA_SEGUNDOS = 10
TIEMPO_CONEXION_SEGUNDOS = 5


def construir_url_conexion(config: ConfiguracionBaseDatos) -> URL:
    """
    Construye la URL de conexión a PostgreSQL a partir de los
    parámetros de configuración del sistema.

    Args:
        config: Configuración validada de la base de datos.

    Returns:
        URL de conexión compatible con SQLAlchemy.
    """
    return URL.create(
        drivername="postgresql+psycopg",
        username=config.DB_USER,
        password=config.DB_PASSWORD.get_secret_value(),
        host=config.DB_HOST,
        port=config.DB_PORT,
        database=config.DB_NAME,
        query={"sslmode": config.DB_SSLMODE},
    )


def crear_motor_conexion(config: ConfiguracionBaseDatos) -> Engine:
    """
    Crea el motor de conexión y establece los límites de conexiones
    simultáneas y los tiempos máximos de espera.

    Args:
        config: Configuración validada de la base de datos.

    Returns:
        Motor de conexión configurado para SecureAudit.
    """
    url_conexion = construir_url_conexion(config)

    return create_engine(
        url_conexion,
        pool_pre_ping=True,
        pool_size=MAX_CONEXIONES_BASE,
        max_overflow=MAX_CONEXIONES_ADICIONALES,
        pool_timeout=TIEMPO_ESPERA_SEGUNDOS,
        connect_args={
            "connect_timeout": TIEMPO_CONEXION_SEGUNDOS
        },
        echo=False,
        hide_parameters=True,
    )

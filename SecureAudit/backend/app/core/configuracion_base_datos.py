"""
Parámetros de conexión a PostgreSQL compartidos por los procesos
de SecureAudit.

Se separan de la configuración de la API para que los trabajadores
independientes puedan conectarse a la base de datos sin recibir
secretos que no utilizan, como la clave de Cloudflare Turnstile.
"""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings


class ConfiguracionBaseDatos(BaseSettings):
    """Define y valida los parámetros de conexión a PostgreSQL."""

    DB_HOST: str = Field(min_length=1)
    DB_PORT: int = Field(ge=1, le=65535)
    DB_NAME: str = Field(min_length=1)
    DB_USER: str = Field(min_length=1)
    DB_PASSWORD: SecretStr = Field(min_length=1)
    DB_SSLMODE: str = Field(pattern=r"^require$")

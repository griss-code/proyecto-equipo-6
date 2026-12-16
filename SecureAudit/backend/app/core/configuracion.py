"""
Administración de la configuración general de SecureAudit.

Centraliza la lectura y validación de las variables de entorno
utilizadas por el backend para conectarse a PostgreSQL, utilizar
el servicio Cloudflare Turnstile y consultar SonarQube.

Se utiliza Pydantic Settings para validar los parámetros de
configuración y SecretStr para evitar la exposición accidental
de credenciales al imprimir los valores de configuración.
"""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict

from app.core.configuracion_base_datos import (
    ConfiguracionBaseDatos,
)


DIRECTORIO_BASE = Path(__file__).resolve().parents[2]


class Configuracion(ConfiguracionBaseDatos):
    """
    Define y valida los parámetros de configuración del backend.

    La ausencia de variables obligatorias o la presencia de
    valores inválidos impide la inicialización de la configuración.

    Los parámetros de PostgreSQL se heredan de ConfiguracionBaseDatos.
    """

    # Verificación CAPTCHA
    TURNSTILE_SECRET_KEY: SecretStr = Field(min_length=1)

    # La recibe el navegador: no es un secreto.
    TURNSTILE_SITE_KEY: str = Field(
        pattern=r"^[0-9A-Za-z_-]{20,64}$",
    )

    # Sitio en el que debe resolverse el desafío. Las claves de
    # prueba de Cloudflare responden example.com.
    TURNSTILE_HOSTNAME: str = Field(
        default="secureaudit.test",
        min_length=1,
    )

    # Consulta de resultados. Pertenece a una cuenta de solo lectura,
    # distinta de la que utiliza el trabajador para analizar. Sin él,
    # la API funciona, pero no muestra métricas ni hallazgos.
    SONAR_TOKEN_CONSULTA: SecretStr | None = None

    # Solo se admite la interfaz local: el token viaja sin TLS.
    SONAR_URL: str = Field(
        default="http://127.0.0.1:9000",
        pattern=r"^http://127\.0\.0\.1:[0-9]{1,5}$",
    )

    model_config = SettingsConfigDict(
        env_file=DIRECTORIO_BASE / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="forbid",
        hide_input_in_errors=True,
    )


configuracion = Configuracion()
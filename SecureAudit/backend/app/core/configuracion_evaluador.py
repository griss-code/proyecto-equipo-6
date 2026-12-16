"""
Configuración del trabajador de análisis estático de SecureAudit.

Los valores se obtienen exclusivamente del entorno del proceso. No
se lee el archivo .env de la API: el trabajador utiliza una cuenta
y credenciales propias.

A diferencia de la configuración de la API, este módulo no crea
una instancia al importarse. Así las pruebas y los demás procesos
no necesitan disponer del token de SonarQube.
"""

import re

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import SettingsConfigDict

from app.core.configuracion_base_datos import (
    ConfiguracionBaseDatos,
)


PATRON_RUTA = re.compile(r"/[A-Za-z0-9._/-]+")


class ConfiguracionEvaluador(ConfiguracionBaseDatos):
    """
    Define y valida los parámetros del trabajador de análisis.

    El token se conserva como SecretStr y los valores recibidos se
    omiten de los errores de validación.
    """

    SONAR_TOKEN: SecretStr = Field(min_length=1)

    # Solo se admite la interfaz local: el token viaja sin TLS.
    SONAR_URL: str = Field(
        default="http://127.0.0.1:9000",
        pattern=r"^http://127\.0\.0\.1:[0-9]{1,5}$",
    )

    # Instalación nativa, administrada fuera del backend.
    SONAR_SCANNER_PATH: Path = Field(repr=False)

    EVALUADOR_DIRECTORIO_TEMPORAL: Path = Field(repr=False)

    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=True,
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

    @field_validator(
        "SONAR_SCANNER_PATH",
        "EVALUADOR_DIRECTORIO_TEMPORAL",
    )
    @classmethod
    def _validar_ruta(cls, ruta: Path) -> Path:
        """
        Comprueba que la ruta sea absoluta y sin ambigüedades.

        Una ruta absoluta evita la búsqueda en PATH. Se rechazan
        los espacios porque el script de SonarScanner divide con
        ellos las opciones de Java.

        Raises:
            ValueError: Si la ruta contiene elementos no permitidos.
        """
        if (
            not PATRON_RUTA.fullmatch(str(ruta))
            or ".." in ruta.parts
        ):
            raise ValueError("La ruta es inválida.")

        return ruta

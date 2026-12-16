"""
Parámetros del daemon de contenedores de las evaluaciones.

Se separan de la conexión a PostgreSQL porque el validador de
incidentes no accede a la base de datos.
"""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfiguracionContenedores(BaseSettings):
    """Define y valida el acceso al daemon rootless."""

    # El patrón excluye el socket privilegiado de Docker.
    EJECUTOR_SOCKET: str = Field(
        pattern=r"^/run/user/[0-9]+/docker\.sock$",
    )

    # Identificador inmutable: una etiqueta podría reasignarse.
    EJECUTOR_IMAGEN: str = Field(
        pattern=r"^sha256:[0-9a-f]{64}$",
    )

    EJECUTOR_DIRECTORIO_TEMPORAL: Path = Field(repr=False)

    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=True,
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

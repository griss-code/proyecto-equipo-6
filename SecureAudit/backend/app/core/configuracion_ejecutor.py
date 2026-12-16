"""
Configuración del trabajador de ejecución dinámica de SecureAudit.

Los valores se obtienen exclusivamente del entorno del proceso. El
trabajador utiliza una cuenta y credenciales propias, y no recibe el
token de SonarQube ni el archivo .env de la API.
"""

from app.core.configuracion_base_datos import (
    ConfiguracionBaseDatos,
)

from app.core.configuracion_contenedores import (
    ConfiguracionContenedores,
)


class ConfiguracionEjecutor(
    ConfiguracionContenedores,
    ConfiguracionBaseDatos,
):
    """Define y valida los parámetros del trabajador de ejecución."""

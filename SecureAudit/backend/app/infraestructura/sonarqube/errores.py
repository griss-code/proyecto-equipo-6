"""
Excepciones de la integración con SonarQube.

Los mensajes son fijos: nunca incluyen el token, direcciones,
rutas, respuestas del servidor ni fragmentos de las soluciones.
"""


class ErrorSonarQube(Exception):
    """Representa un análisis que no pudo completarse."""


class ErrorSonarQubeNoDisponible(ErrorSonarQube):
    """Indica que no fue posible comunicarse con SonarQube."""


class ErrorTiempoAnalisis(ErrorSonarQube):
    """Indica que se agotó el tiempo máximo de una etapa."""


class ErrorRespuestaSonarQube(ErrorSonarQube):
    """Indica una respuesta inesperada o un análisis fallido."""


class ErrorSonarScanner(ErrorSonarQube):
    """Indica un fallo en la ejecución de SonarScanner."""

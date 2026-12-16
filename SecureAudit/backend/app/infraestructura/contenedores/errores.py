"""
Excepciones del entorno de ejecución aislada.

Los mensajes son fijos: no incluyen rutas, respuestas de Docker ni
datos de las soluciones.
"""


class ErrorContenedores(Exception):
    """Indica un fallo del entorno de ejecución."""


class ErrorAislamiento(ErrorContenedores):
    """Indica que el aislamiento requerido no está disponible."""


class ErrorLimpieza(ErrorContenedores):
    """Indica que quedaron recursos sin eliminar."""

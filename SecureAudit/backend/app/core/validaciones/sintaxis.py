"""
Validación sintáctica de soluciones Python de SecureAudit.

Construye el árbol sintáctico del contenido sin compilarlo a
bytecode, importarlo ni ejecutarlo.
"""

import ast
import io
import tokenize
import warnings


CODIFICACIONES_PERMITIDAS = frozenset({
    "utf-8",
    "utf-8-sig",
})


class ErrorSintaxis(Exception):
    """Representa una solución que no es Python válido."""


def validar_sintaxis(contenido: bytes) -> None:
    """
    Comprueba la sintaxis sin ejecutar el contenido.

    Se rechazan las declaraciones de codificación distintas de
    UTF-8: SonarScanner analiza el archivo como UTF-8, mientras que
    Python respetaría la declaración e interpretaría otro código.

    Args:
        contenido: Bytes originales de la solución.

    Raises:
        TypeError: Si el contenido no se proporciona en bytes.
        ErrorSintaxis: Si la sintaxis o la codificación son
            inválidas. El mensaje no incluye fragmentos del código.
    """
    if not isinstance(contenido, bytes):
        raise TypeError(
            "El contenido debe proporcionarse en bytes."
        )

    try:
        codificacion, _ = tokenize.detect_encoding(
            io.BytesIO(contenido).readline
        )

        if codificacion not in CODIFICACIONES_PERMITIDAS:
            raise ErrorSintaxis(
                "La codificación declarada no está permitida."
            )

        # Las advertencias del analizador pueden citar el código.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ast.parse(contenido, filename="<solucion>")

    # Un anidamiento excesivo agota la pila del analizador.
    except (
        SyntaxError,
        ValueError,
        RecursionError,
        MemoryError,
    ):
        raise ErrorSintaxis(
            "La solución no contiene Python válido."
        ) from None

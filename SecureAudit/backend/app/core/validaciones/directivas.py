"""
Detección de directivas que alteran el análisis de SonarQube.

La directiva NOSONAR oculta los hallazgos de una línea, por lo que
permitiría aprobar una solución sin corregirla. Solo tiene efecto
en los comentarios: se admite en cadenas e identificadores.

El contenido se divide en tokens sin importarlo ni ejecutarlo.
"""

import io
import tokenize

from app.core.validaciones.sintaxis import ErrorSintaxis


DIRECTIVA_PROHIBIDA = "nosonar"


class ErrorDirectivaProhibida(Exception):
    """Representa una solución que intenta ocultar hallazgos."""


def validar_directivas(contenido: bytes) -> None:
    """
    Rechaza las soluciones con NOSONAR en algún comentario.

    Se busca la directiva en cualquier posición del comentario y
    sin distinguir mayúsculas, porque puede combinarse con otro
    texto o con una lista de reglas.

    Args:
        contenido: Bytes de una solución con sintaxis válida.

    Raises:
        ErrorDirectivaProhibida: Si se encuentra la directiva.
        ErrorSintaxis: Si el contenido no puede dividirse en
            tokens. Los mensajes no incluyen fragmentos del código.
    """
    # Python admite un retorno de carro aislado como salto de línea,
    # pero tokenize no: omitiría los comentarios que lo siguen.
    normalizado = (
        contenido
        .replace(b"\r\n", b"\n")
        .replace(b"\r", b"\n")
    )

    try:
        prohibida = any(
            token.type == tokenize.COMMENT
            and DIRECTIVA_PROHIBIDA in token.string.casefold()
            for token in tokenize.tokenize(
                io.BytesIO(normalizado).readline
            )
        )

    except (tokenize.TokenError, SyntaxError, ValueError):
        raise ErrorSintaxis(
            "La solución no contiene Python válido."
        ) from None

    if prohibida:
        raise ErrorDirectivaProhibida(
            "La solución contiene una directiva no permitida."
        )

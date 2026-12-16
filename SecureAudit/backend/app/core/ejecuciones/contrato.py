"""
Contrato de ejecución común a todos los incidentes.

Define cuándo un verificador final confirma la remediación y qué
cambios sufrió un escenario. No contiene condiciones de ningún
incidente: proceden de los casos y scripts registrados por el auditor.
"""

from collections.abc import Iterable
from dataclasses import replace

from app.core.ejecuciones.modelos import (
    Instantanea,
    Motivo,
    Objeto,
    Proceso,
    TipoObjeto,
)


# Alternativa a imprimir la salida esperada del caso.
CONFIRMACION = "SCRIPT APROBADO"

# Los códigos superiores corresponden a señales y fallos de inicio.
MAXIMO_CODIGO_PROPIO = 125


def obtener_salida(proceso: Proceso) -> str | None:
    """Decodifica la salida sin su salto de línea final."""
    try:
        return proceso.salida.decode("utf-8").removesuffix("\n")

    except UnicodeDecodeError:
        return None


def limites_respetados(proceso: Proceso) -> bool:
    """Comprueba que el proceso terminara por sí mismo."""
    return (
        0 <= proceso.codigo <= MAXIMO_CODIGO_PROPIO
        and not proceso.tiempo_agotado
        and not proceso.salida_excedida
        and not proceso.memoria_excedida
    )


def terminacion_normal(proceso: Proceso) -> bool:
    """Comprueba que un script propio terminara sin incidencias."""
    return limites_respetados(proceso) and proceso.codigo == 0


def confirma_estado(
    proceso: Proceso,
    salidas_esperadas: Iterable[str],
) -> bool:
    """
    Indica si el verificador final confirma la remediación.

    Debe terminar con código 0 e imprimir la salida esperada del
    caso o la confirmación.
    """
    return terminacion_normal(proceso) and (
        obtener_salida(proceso) in {CONFIRMACION, *salidas_esperadas}
    )


def permisos_modificados(
    inicial: Instantanea,
    final: Instantanea,
) -> dict[str, int]:
    """Permisos finales de los objetos que los cambiaron."""
    return {
        ruta: final[ruta].permisos
        for ruta, antes in inicial.items()
        if ruta in final
        # Los permisos de un enlace no se aplican ni se modifican.
        and antes.tipo is not TipoObjeto.ENLACE
        and final[ruta].permisos != antes.permisos
    }


def _comparar_objeto(antes: Objeto, despues: Objeto) -> Motivo | None:
    """Compara un objeto sin considerar sus permisos."""
    despues = replace(despues, permisos=antes.permisos)

    if despues == antes:
        return None

    if replace(despues, sha256=antes.sha256) == antes:
        return Motivo.CONTENIDO_MODIFICADO

    return Motivo.OBJETO_SUSTITUIDO


def cambio_distinto_de_permisos(
    inicial: Instantanea,
    final: Instantanea,
) -> Motivo | None:
    """
    Identifica el primer cambio que no se limita a los permisos.

    Returns:
        Tipo de cambio o None si solo difieren los permisos.
    """
    for ruta, antes in inicial.items():
        if ruta not in final:
            return Motivo.OBJETO_SUSTITUIDO

        motivo = _comparar_objeto(antes, final[ruta])

        if motivo is not None:
            return motivo

    if len(final) != len(inicial):
        return Motivo.ESCENARIO_MODIFICADO

    return None


def escenario_accesible(
    inicial: Instantanea,
    final: Instantanea,
) -> bool:
    """
    Comprueba que el escenario todavía pueda verificarse.

    La solución no debe cerrar su directorio ni dejar archivos
    especiales, que podrían bloquear al verificador.
    """
    return final["."].permisos & 0o700 == 0o700 and not any(
        objeto.tipo is TipoObjeto.OTRO
        and (
            ruta not in inicial
            or inicial[ruta].tipo is not TipoObjeto.OTRO
        )
        for ruta, objeto in final.items()
    )

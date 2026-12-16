"""
Construcción del escenario de un incidente.

Reúne las comprobaciones que no requieren ejecutar los scripts. La
utilizan el trabajador, con los registros de PostgreSQL, y el
validador, con un incidente todavía sin registrar.
"""

from app.core.ejecuciones.modelos import (
    Caso,
    Comportamiento,
    Escenario,
)

from app.core.validaciones.casos_prueba import (
    CasosPruebaIncidente,
    validar_casos_contrato,
)

from app.core.validaciones.parametros import ParametrosIncidente


def construir_escenario(
    contrato: ParametrosIncidente,
    pruebas: CasosPruebaIncidente,
    inicializador: bytes,
    verificador: bytes,
    verificador_entrada: bytes | None,
    identificadores: list[int] | None = None,
) -> Escenario:
    """
    Comprueba el contrato y agrupa los datos de la ejecución.

    La existencia del verificador de entradas determina el modo:
    solo se registra en el modo PERSONALIZADO.

    Args:
        contrato: Parámetros del incidente.
        pruebas: Casos de prueba del incidente.
        inicializador: Script de inicialización.
        verificador: Script de verificación final.
        verificador_entrada: Script del modo PERSONALIZADO.
        identificadores: Identificadores de los casos registrados.

    Raises:
        ValueError: Si los casos no corresponden al contrato.
    """
    validar_casos_contrato(
        contrato,
        pruebas,
        "AUTOMATICO"
        if verificador_entrada is None
        else "PERSONALIZADO",
    )

    if identificadores is None:
        identificadores = list(range(1, len(pruebas.casos) + 1))

    return Escenario(
        inicializador=inicializador,
        verificador=verificador,
        verificador_entrada=verificador_entrada,
        casos=tuple(
            Caso(
                id_caso=identificador,
                argumentos=tuple(caso.argumentos),
                comportamiento=Comportamiento(
                    caso.comportamiento_esperado
                ),
                salida_esperada=caso.salida_esperada,
            )
            for identificador, caso in zip(
                identificadores,
                pruebas.casos,
                strict=True,
            )
        ),
    )

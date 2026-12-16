"""
Comprobación del contrato de ejecución de un incidente.

Ejecuta los scripts del auditor en un entorno aislado, sin ninguna
solución. Un incidente es compatible cuando:

- el inicializador termina correctamente;
- el verificador final funciona y no confirma el estado vulnerable;
- el verificador de entradas, si existe, clasifica cada caso según el
  comportamiento registrado.

Así, un defecto del laboratorio no se atribuye a las soluciones.
"""

from pathlib import Path

from app.core.ejecuciones.contrato import (
    confirma_estado,
    limites_respetados,
    obtener_salida,
    terminacion_normal,
)

from app.core.ejecuciones.modelos import (
    Comportamiento,
    Escenario,
    Motivo,
)

from app.infraestructura.contenedores.cliente import ClienteDocker

from app.infraestructura.contenedores.entorno import EntornoAislado


def _entradas_verificadas(
    entorno: EntornoAislado,
    escenario: Escenario,
) -> bool:
    """
    Comprueba la clasificación del verificador de entradas.

    Recibe los argumentos del caso e imprime ACEPTAR o RECHAZAR.
    """
    for caso in escenario.casos:
        proceso = entorno.ejecutar_script(
            f"entrada-{caso.id_caso}",
            escenario.verificador_entrada,
            caso.argumentos_presentes,
            solo_lectura=True,
        )

        if (
            not limites_respetados(proceso)
            or obtener_salida(proceso) != caso.comportamiento.value
        ):
            return False

    return True


def comprobar_contrato(
    cliente: ClienteDocker,
    directorio_temporal: Path,
    escenario: Escenario,
) -> Motivo | None:
    """
    Comprueba los scripts de un incidente.

    Args:
        cliente: Cliente del daemon rootless.
        directorio_temporal: Directorio privado del trabajador.
        escenario: Scripts y casos del incidente.

    Returns:
        Causa de la incompatibilidad o None si es compatible.

    Raises:
        ErrorContenedores: Si falla el entorno.
    """
    aceptados = [
        caso
        for caso in escenario.casos
        if caso.comportamiento is Comportamiento.ACEPTAR
    ]

    if not aceptados:
        return Motivo.INCIDENTE_INVALIDO

    with EntornoAislado(cliente, directorio_temporal) as entorno:
        if not terminacion_normal(
            entorno.ejecutar_script(
                "inicializador",
                escenario.inicializador,
            )
        ):
            return Motivo.INICIALIZADOR

        # Sin objetos no existe un estado que remediar.
        if len(entorno.obtener_instantanea()) < 2:
            return Motivo.ESTADO_INICIAL

        if (
            escenario.verificador_entrada is not None
            and not _entradas_verificadas(entorno, escenario)
        ):
            return Motivo.VERIFICADOR_ENTRADA

        verificacion = entorno.ejecutar_script(
            "verificador",
            escenario.verificador,
            aceptados[0].argumentos_presentes,
        )

        if confirma_estado(
            verificacion,
            (caso.salida_esperada for caso in aceptados),
        ):
            return Motivo.ESTADO_INICIAL

        # Un fallo de Python escribe solo en la salida de errores.
        if (
            not limites_respetados(verificacion)
            or not obtener_salida(verificacion)
        ):
            return Motivo.VERIFICADOR

    return None

"""
Módulo de persistencia de casos de prueba de SecureAudit.

Permite registrar y recuperar los escenarios de evaluación
definidos por el auditor para cada incidente STRIDE.

Los argumentos se almacenan mediante el tipo JSONB de
PostgreSQL, conservando su orden y la representación de
los argumentos ausentes.

Se utilizan consultas parametrizadas con SQLAlchemy y se
comprueba la correspondencia de los casos de prueba con
los parámetros registrados para el incidente.

El control de las transacciones corresponde a la capa de
servicios para mantener la integridad del registro conjunto
del incidente y sus componentes.
"""

from dataclasses import dataclass

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Connection

from app.core.validaciones.casos_prueba import (
    CasosPruebaIncidente,
    validar_casos_contrato,
)

from app.core.validaciones.parametros import (
    ParametroEntrada,
    ParametrosIncidente,
)

from app.infraestructura.persistencia.parametros import (
    listar_parametros,
)


# Valor máximo positivo del tipo BIGINT de PostgreSQL.
ID_MAXIMO_BIGINT = 9223372036854775807


@dataclass(frozen=True)
class CasoPruebaRegistrado:
    """
    Representa un caso de prueba almacenado en PostgreSQL.

    Los argumentos se representan mediante una tupla para
    impedir modificaciones accidentales después de recuperar
    la información.
    """

    id_caso: int
    argumentos: tuple[str | None, ...]
    comportamiento_esperado: str
    salida_esperada: str
    id_incidente: int


def _validar_id_incidente(id_incidente: int) -> None:
    """
    Comprueba que el identificador del incidente sea un entero
    positivo compatible con el tipo BIGINT de PostgreSQL.

    Args:
        id_incidente: Identificador del incidente asociado.

    Raises:
        ValueError: Si el identificador es inválido.
    """
    if (
        type(id_incidente) is not int
        or not 1 <= id_incidente <= ID_MAXIMO_BIGINT
    ):
        raise ValueError(
            "El identificador del incidente es inválido."
        )


def registrar_casos_prueba(
    conexion: Connection,
    id_incidente: int,
    pruebas: CasosPruebaIncidente,
    modo_verificacion: str = "AUTOMATICO",
) -> None:
    """
    Registra los casos de prueba asociados a un incidente.

    Recupera los parámetros previamente registrados y comprueba
    la correspondencia de los casos con el contrato de entrada.

    Los argumentos se vinculan mediante el tipo JSONB para
    conservar su estructura durante el almacenamiento.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente registrado.
        pruebas: Conjunto de casos definidos por el auditor.
        modo_verificacion: Modo de verificación de entradas.

    Raises:
        ValueError: Si el identificador es inválido, no existen
            parámetros o los casos son incompatibles.
        TypeError: Si las pruebas no corresponden al modelo esperado.
        ValidationError: Si los datos incumplen las restricciones.
        SQLAlchemyError: Si ocurre un error de persistencia.
    """
    _validar_id_incidente(id_incidente)

    if not isinstance(pruebas, CasosPruebaIncidente):
        raise TypeError(
            "El conjunto de casos de prueba es inválido."
        )

    # Revalidación del contenido antes de su almacenamiento.
    pruebas_validadas = CasosPruebaIncidente.model_validate(
        pruebas.model_dump()
    )

    parametros = listar_parametros(
        conexion,
        id_incidente,
    )

    if not parametros:
        raise ValueError(
            "El incidente no tiene parámetros registrados."
        )

    # Reconstrucción del contrato almacenado en PostgreSQL.
    contrato = ParametrosIncidente(
        parametros=[
            ParametroEntrada(
                nombre=parametro.nombre,
                tipo_dato=parametro.tipo_dato,
                valor_autorizado=parametro.valor_autorizado,
                obligatorio=parametro.obligatorio,
                posicion=parametro.posicion,
            )
            for parametro in parametros
        ],
    )

    validar_casos_contrato(
        contrato,
        pruebas_validadas,
        modo_verificacion,
    )

    consulta = text("""
        INSERT INTO public.caso_prueba (
            argumentos,
            comportamiento_esperado,
            salida_esperada,
            id_incidente
        )
        VALUES (
            :argumentos,
            :comportamiento_esperado,
            :salida_esperada,
            :id_incidente
        )
    """).bindparams(
        bindparam(
            "argumentos",
            type_=JSONB,
        )
    )

    registros = [
        {
            "argumentos": caso.argumentos,
            "comportamiento_esperado": (
                caso.comportamiento_esperado
            ),
            "salida_esperada": caso.salida_esperada,
            "id_incidente": id_incidente,
        }
        for caso in pruebas_validadas.casos
    ]

    conexion.execute(
        consulta,
        registros,
    )


def listar_casos_prueba(
    conexion: Connection,
    id_incidente: int,
) -> list[CasoPruebaRegistrado]:
    """
    Recupera los casos de prueba asociados a un incidente.

    Los registros se ordenan por identificador para mantener
    un orden determinista durante su recuperación.

    Los argumentos recuperados desde JSONB se convierten
    en tuplas para impedir modificaciones accidentales.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente solicitado.

    Returns:
        Lista de casos de prueba o una lista vacía cuando
        no existen registros asociados.

    Raises:
        ValueError: Si el identificador es inválido.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    _validar_id_incidente(id_incidente)

    consulta = text("""
        SELECT
            id_caso,
            argumentos,
            comportamiento_esperado,
            salida_esperada,
            id_incidente
        FROM public.caso_prueba
        WHERE id_incidente = :id_incidente
        ORDER BY id_caso ASC
    """)

    resultado = conexion.execute(
        consulta,
        {"id_incidente": id_incidente},
    )

    registros = resultado.mappings().all()

    return [
        CasoPruebaRegistrado(
            id_caso=registro["id_caso"],
            argumentos=tuple(registro["argumentos"]),
            comportamiento_esperado=(
                registro["comportamiento_esperado"]
            ),
            salida_esperada=registro["salida_esperada"],
            id_incidente=registro["id_incidente"],
        )
        for registro in registros
    ]
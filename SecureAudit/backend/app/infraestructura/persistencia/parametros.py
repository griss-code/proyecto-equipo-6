"""
Módulo de persistencia de parámetros de entrada de SecureAudit.

Permite registrar y recuperar los argumentos asociados a los
incidentes del catálogo STRIDE mediante consultas parametrizadas
con SQLAlchemy.

Los parámetros se recuperan respetando el orden establecido
por el auditor y se representan mediante objetos inmutables.

El control de las transacciones corresponde a la capa de
servicios para mantener la integridad del registro conjunto
de incidentes, parámetros, archivos y casos de prueba.
"""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.validaciones.parametros import (
    ParametrosIncidente,
)


# Valor máximo positivo del tipo BIGINT de PostgreSQL.
ID_MAXIMO_BIGINT = 9223372036854775807


@dataclass(frozen=True)
class ParametroRegistrado:
    """
    Representa un parámetro de entrada almacenado en PostgreSQL.

    Incluye la identificación del parámetro, el incidente al
    que pertenece y las restricciones establecidas por el auditor.
    """

    id_parametro: int
    nombre: str
    tipo_dato: str
    valor_autorizado: str
    obligatorio: bool
    posicion: int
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


def registrar_parametros(
    conexion: Connection,
    id_incidente: int,
    contrato: ParametrosIncidente,
) -> None:
    """
    Registra los parámetros de entrada de un incidente STRIDE.

    Vincula cada parámetro con el identificador del incidente
    proporcionado por la capa de servicios.

    Utiliza una sentencia parametrizada y un conjunto de
    registros para realizar la inserción de los argumentos.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente registrado.
        contrato: Conjunto de parámetros previamente validados.

    Raises:
        ValueError: Si el identificador del incidente es inválido.
        TypeError: Si el contrato no corresponde al modelo esperado.
        ValidationError: Si el contrato contiene datos inválidos.
        SQLAlchemyError: Si ocurre un error durante la inserción.
    """
    _validar_id_incidente(id_incidente)

    if not isinstance(contrato, ParametrosIncidente):
        raise TypeError(
            "El contrato de parámetros es inválido."
        )

    # Se comprueba nuevamente el contenido para detectar
    # modificaciones posteriores a la validación inicial.
    contrato_validado = ParametrosIncidente.model_validate(
        contrato.model_dump()
    )

    consulta = text("""
        INSERT INTO public.parametro_entrada (
            nombre,
            tipo_dato,
            valor_autorizado,
            obligatorio,
            posicion,
            id_incidente
        )
        VALUES (
            :nombre,
            :tipo_dato,
            :valor_autorizado,
            :obligatorio,
            :posicion,
            :id_incidente
        )
    """)

    registros = [
        {
            "nombre": parametro.nombre,
            "tipo_dato": parametro.tipo_dato,
            "valor_autorizado": parametro.valor_autorizado,
            "obligatorio": parametro.obligatorio,
            "posicion": parametro.posicion,
            "id_incidente": id_incidente,
        }
        for parametro in contrato_validado.parametros
    ]

    conexion.execute(
        consulta,
        registros,
    )


def listar_parametros(
    conexion: Connection,
    id_incidente: int,
) -> list[ParametroRegistrado]:
    """
    Recupera los parámetros asociados a un incidente STRIDE.

    Los registros se ordenan por posición ascendente para
    conservar el orden de los argumentos establecido durante
    la creación del incidente.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente solicitado.

    Returns:
        Lista ordenada de parámetros o una lista vacía cuando
        el incidente no tiene parámetros registrados.

    Raises:
        ValueError: Si el identificador del incidente es inválido.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    _validar_id_incidente(id_incidente)

    consulta = text("""
        SELECT
            id_parametro,
            nombre,
            tipo_dato,
            valor_autorizado,
            obligatorio,
            posicion,
            id_incidente
        FROM public.parametro_entrada
        WHERE id_incidente = :id_incidente
        ORDER BY posicion ASC
    """)

    resultado = conexion.execute(
        consulta,
        {"id_incidente": id_incidente},
    )

    registros = resultado.mappings().all()

    return [
        ParametroRegistrado(**registro)
        for registro in registros
    ]
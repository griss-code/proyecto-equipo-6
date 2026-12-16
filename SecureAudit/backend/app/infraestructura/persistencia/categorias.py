"""
Módulo de consulta de categorías STRIDE de SecureAudit.

Permite recuperar las categorías disponibles y consultar
una categoría específica mediante su identificador.

Utiliza consultas parametrizadas con SQLAlchemy y objetos
de datos inmutables para evitar modificaciones accidentales
de la información recuperada.

Las operaciones se limitan a la lectura del catálogo,
de acuerdo con los privilegios asignados al usuario
de aplicación en PostgreSQL.
"""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection


ID_MAXIMO_CATEGORIA = 32767


@dataclass(frozen=True)
class CategoriaStride:
    """
    Representa una categoría del modelo de amenazas STRIDE.

    Contiene únicamente el identificador y el nombre de la
    categoría registrada en PostgreSQL.
    """

    id_categoria: int
    nombre: str


def listar_categorias(
    conexion: Connection,
) -> list[CategoriaStride]:
    """
    Recupera las categorías STRIDE disponibles.

    Los registros se ordenan por identificador para mantener
    el orden establecido en el catálogo de la base de datos.

    Args:
        conexion: Conexión activa con PostgreSQL.

    Returns:
        Lista de categorías disponibles o una lista vacía
        cuando no existen registros.

    Raises:
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    consulta = text("""
        SELECT
            id_categoria,
            nombre
        FROM public.categoria_stride
        ORDER BY id_categoria
    """)

    resultado = conexion.execute(consulta)

    registros = resultado.mappings().all()

    return [
        CategoriaStride(**registro)
        for registro in registros
    ]


def obtener_categoria_por_id(
    conexion: Connection,
    id_categoria: int,
) -> CategoriaStride | None:
    """
    Consulta una categoría STRIDE mediante su identificador.

    Comprueba que el identificador sea un entero positivo
    compatible con el tipo SMALLINT de PostgreSQL.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_categoria: Identificador de la categoría solicitada.

    Returns:
        Categoría encontrada o None si el registro no existe.

    Raises:
        ValueError: Si el identificador es inválido.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    if (
        type(id_categoria) is not int
        or not 1 <= id_categoria <= ID_MAXIMO_CATEGORIA
    ):
        raise ValueError(
            "El identificador de categoría es inválido."
        )

    consulta = text("""
        SELECT
            id_categoria,
            nombre
        FROM public.categoria_stride
        WHERE id_categoria = :id_categoria
    """)

    # Vinculación del identificador como parámetro SQL.
    resultado = conexion.execute(
        consulta,
        {"id_categoria": id_categoria},
    )

    registro = resultado.mappings().one_or_none()

    if registro is None:
        return None

    return CategoriaStride(**registro)
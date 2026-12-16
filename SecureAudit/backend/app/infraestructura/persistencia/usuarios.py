"""
Módulo de consulta de usuarios y roles de SecureAudit.

Permite recuperar la información necesaria para los procesos
de autenticación y autorización mediante consultas parametrizadas
con SQLAlchemy para mitigar ataques de inyección SQL.

Se utilizan objetos de datos inmutables mediante dataclass con
frozen=True y se limita la recuperación de información sensible
según las necesidades de cada operación.

El hash de contraseña se consulta únicamente durante la
autenticación y se excluye de la representación textual
del objeto para evitar su exposición accidental.
"""

from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.engine import Connection


@dataclass(frozen=True)
class UsuarioAutenticacion:
    """Información del usuario necesaria para la autenticación."""

    id_usuario: int
    nombre: str
    nombre_usuario: str
    hash_contrasena: str = field(repr=False)
    rol: str


@dataclass(frozen=True)
class UsuarioSesion:
    """Identidad y rol vigente de un usuario con sesión activa."""

    id_usuario: int
    nombre: str
    nombre_usuario: str
    rol: str


def obtener_usuario_por_nombre(
    conexion: Connection,
    nombre_usuario: str,
) -> UsuarioAutenticacion | None:
    """
    Consulta un usuario y su rol mediante su nombre de usuario.

    Args:
        conexion: Conexión activa con PostgreSQL.
        nombre_usuario: Nombre de usuario que se desea consultar.

    Returns:
        Información del usuario encontrado o None si no existe.

    Raises:
        ValueError: Si el nombre de usuario es inválido.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    if not isinstance(nombre_usuario, str):
        raise ValueError("El nombre de usuario debe ser texto.")

    nombre_usuario = nombre_usuario.strip()

    if not nombre_usuario:
        raise ValueError("El nombre de usuario es obligatorio.")

    consulta = text("""
        SELECT
            u.id_usuario,
            u.nombre,
            u.nombre_usuario,
            u.hash_contrasena,
            r.nombre AS rol
        FROM public.usuario AS u
        INNER JOIN public.rol AS r
            ON u.id_rol = r.id_rol
        WHERE u.nombre_usuario = :nombre_usuario
    """)

    resultado = conexion.execute(
        consulta,
        {"nombre_usuario": nombre_usuario},
    )

    registro = resultado.mappings().one_or_none()

    if registro is None:
        return None

    return UsuarioAutenticacion(**registro)


def obtener_usuario_por_id(
    conexion: Connection,
    id_usuario: int,
) -> UsuarioSesion | None:
    """
    Consulta la identidad y el rol vigente de un usuario.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_usuario: Identificador obtenido de la sesión validada.

    Returns:
        Identidad y rol del usuario encontrado o None si no existe.

    Raises:
        ValueError: Si el identificador no es un entero positivo.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    if type(id_usuario) is not int or id_usuario <= 0:
        raise ValueError(
            "El identificador debe ser un entero positivo."
        )

    consulta = text("""
        SELECT
            u.id_usuario,
            u.nombre,
            u.nombre_usuario,
            r.nombre AS rol
        FROM public.usuario AS u
        INNER JOIN public.rol AS r
            ON u.id_rol = r.id_rol
        WHERE u.id_usuario = :id_usuario
    """)

    resultado = conexion.execute(
        consulta,
        {"id_usuario": id_usuario},
    )

    registro = resultado.mappings().one_or_none()

    if registro is None:
        return None

    return UsuarioSesion(**registro)
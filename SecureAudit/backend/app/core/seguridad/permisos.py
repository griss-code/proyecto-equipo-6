"""
Control de acceso y autorización de SecureAudit.

Establece los permisos asociados a cada rol mediante un modelo
de control de acceso basado en roles (RBAC).

Se utilizan enumeraciones para definir los roles y operaciones
permitidas, conjuntos inmutables para proteger la asignación de
permisos y una política de denegación por defecto.

También se comprueba la propiedad de los recursos para restringir
el acceso de los analistas a su propia información.
"""

from enum import StrEnum
from types import MappingProxyType


class Rol(StrEnum):
    """Roles reconocidos por SecureAudit."""

    AUDITOR = "Auditor"
    ANALISTA = "Analista"


class Permiso(StrEnum):
    """Operaciones sujetas a autorización."""

    CONSULTAR_CATALOGO = "consultar_catalogo"
    CREAR_INCIDENTE = "crear_incidente"
    SUPERVISAR_INCIDENTES = "supervisar_incidentes"
    ENVIAR_SOLUCION = "enviar_solucion"
    CONSULTAR_EVALUACIONES_PROPIAS = "consultar_evaluaciones_propias"
    SUPERVISAR_SOLUCIONES = "supervisar_soluciones"
    GENERAR_REPORTE = "generar_reporte"


PERMISOS_POR_ROL = MappingProxyType({
    Rol.AUDITOR: frozenset({
        Permiso.CONSULTAR_CATALOGO,
        Permiso.CREAR_INCIDENTE,
        Permiso.SUPERVISAR_INCIDENTES,
        Permiso.SUPERVISAR_SOLUCIONES,
        Permiso.GENERAR_REPORTE,
    }),
    Rol.ANALISTA: frozenset({
        Permiso.CONSULTAR_CATALOGO,
        Permiso.ENVIAR_SOLUCION,
        Permiso.CONSULTAR_EVALUACIONES_PROPIAS,
    }),
})


def tiene_permiso(rol: str, permiso: Permiso) -> bool:
    """
    Comprueba si un rol tiene autorizado un permiso.

    Args:
        rol: Rol obtenido de una fuente confiable del servidor.
        permiso: Operación que se desea realizar.

    Returns:
        True si la operación está autorizada.
        False si el rol o el permiso son inválidos o no autorizados.
    """
    if not isinstance(rol, str):
        return False

    if not isinstance(permiso, Permiso):
        return False

    try:
        rol_validado = Rol(rol)
    except ValueError:
        return False

    permisos = PERMISOS_POR_ROL.get(rol_validado, frozenset())

    return permiso in permisos


def es_propietario(id_usuario: int,id_propietario: int,) -> bool:
    """
    Comprueba si un recurso pertenece al usuario autenticado.

    Args:
        id_usuario: Identificador obtenido de la sesión activa.
        id_propietario: Identificador del propietario registrado
            en la base de datos.

    Returns:
        True si ambos identificadores son válidos y coinciden.
        False en cualquier otro caso.
    """
    if type(id_usuario) is not int or id_usuario <= 0:
        return False

    if type(id_propietario) is not int or id_propietario <= 0:
        return False

    return id_usuario == id_propietario
"""
Servicio de autorización de SecureAudit.

Coordina la validación de sesiones, la recuperación de la
identidad del usuario y la comprobación de permisos mediante
el modelo de control de acceso basado en roles (RBAC).

Los privilegios se consultan en PostgreSQL mediante el
identificador asociado a la sesión activa. Esto permite
considerar los cambios de rol realizados durante una sesión.

Se aplica una política de denegación por defecto y se registran
los intentos de acceso rechazados en la bitácora de auditoría.

La comprobación de propiedad restringe el acceso del analista
a las evaluaciones que le pertenecen.
"""

from types import MappingProxyType

from sqlalchemy.engine import Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.seguridad.permisos import (
    Permiso,
    es_propietario,
    tiene_permiso,
)

from app.core.seguridad.sesiones import gestor_sesiones

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.usuarios import (
    UsuarioSesion,
    obtener_usuario_por_id,
)


class ErrorSesionInvalida(Exception):
    """Indica que no existe una sesión válida para el usuario."""


class ErrorAccesoDenegado(Exception):
    """Indica que el usuario carece de autorización."""


# Relación entre los permisos y sus eventos de auditoría.
EVENTOS_POR_PERMISO = MappingProxyType({
    Permiso.CONSULTAR_CATALOGO: (
        Accion.CONSULTA_CATALOGO,
        TipoRecurso.INCIDENTE,
    ),
    Permiso.CREAR_INCIDENTE: (
        Accion.CREACION_INCIDENTE,
        TipoRecurso.INCIDENTE,
    ),
    Permiso.SUPERVISAR_INCIDENTES: (
        Accion.SUPERVISION_INCIDENTES,
        TipoRecurso.INCIDENTE,
    ),
    Permiso.ENVIAR_SOLUCION: (
        Accion.ENVIO_SOLUCION,
        TipoRecurso.SOLUCION,
    ),
    Permiso.CONSULTAR_EVALUACIONES_PROPIAS: (
        Accion.CONSULTA_EVALUACIONES_PROPIAS,
        TipoRecurso.EVALUACION,
    ),
    Permiso.SUPERVISAR_SOLUCIONES: (
        Accion.SUPERVISION_SOLUCIONES,
        TipoRecurso.SOLUCION,
    ),
    Permiso.GENERAR_REPORTE: (
        Accion.GENERACION_REPORTE,
        TipoRecurso.REPORTE,
    ),
})


def obtener_identidad(
    motor: Engine,
    token: str | None,
) -> UsuarioSesion:
    """
    Recupera la identidad asociada a una sesión vigente.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de sesión recibido del cliente.

    Returns:
        Identidad y rol vigente del usuario.

    Raises:
        ErrorSesionInvalida: Si la sesión ha expirado, es
            inexistente o el usuario ya no está registrado.
        SQLAlchemyError: Si ocurre un error de persistencia.
    """
    id_usuario = gestor_sesiones.consultar_sesion(token)

    if id_usuario is None:
        raise ErrorSesionInvalida("Sesión inválida o expirada.")

    with motor.connect() as conexion:
        usuario = obtener_usuario_por_id(
            conexion,
            id_usuario,
        )

    if usuario is None:
        gestor_sesiones.cerrar_sesion(token)

        raise ErrorSesionInvalida("Sesión inválida o expirada.")

    return usuario


def registrar_acceso_denegado(
    motor: Engine,
    permiso: Permiso,
    id_usuario: int | None = None,
    id_recurso: int | None = None,
    direccion_ip: str | None = None,
) -> None:
    """
    Registra un intento de acceso no autorizado.

    Args:
        motor: Motor de conexión con PostgreSQL.
        permiso: Operación solicitada.
        id_usuario: Identificador del usuario, si está disponible.
        id_recurso: Identificador del recurso solicitado.
        direccion_ip: Dirección IP de origen de la solicitud.

    Raises:
        ValueError: Si el permiso no está contemplado.
        ValidationError: Si el evento contiene datos inválidos.
        SQLAlchemyError: Si falla el registro en la bitácora.
    """
    if (
        not isinstance(permiso, Permiso)
        or permiso not in EVENTOS_POR_PERMISO
    ):
        raise ValueError("Permiso de auditoría desconocido.")

    accion, tipo_recurso = EVENTOS_POR_PERMISO[permiso]

    evento = EventoAuditoria(
        accion=accion,
        tipo_recurso=tipo_recurso,
        resultado=Resultado.ACCESO_DENEGADO,
        id_usuario=id_usuario,
        id_recurso=id_recurso,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:
        registrar_evento(conexion, evento)


def autorizar_operacion(
    motor: Engine,
    token: str | None,
    permiso: Permiso,
    *,
    id_recurso: int | None = None,
    id_propietario: int | None = None,
    direccion_ip: str | None = None,
) -> UsuarioSesion:
    """
    Comprueba la autorización para ejecutar una operación.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de sesión recibido del cliente.
        permiso: Permiso requerido por la operación.
        id_recurso: Identificador del recurso solicitado.
        id_propietario: Propietario obtenido de PostgreSQL.
        direccion_ip: Dirección IP de origen de la solicitud.

    Returns:
        Identidad del usuario autorizado.

    Raises:
        ErrorSesionInvalida: Si la sesión no está vigente.
        ErrorAccesoDenegado: Si el usuario carece de permisos
            o intenta acceder a una evaluación ajena.
        ValueError: Si el permiso no está contemplado.
        SQLAlchemyError: Si ocurre un error de persistencia.
    """
    if (
        not isinstance(permiso, Permiso)
        or permiso not in EVENTOS_POR_PERMISO
    ):
        raise ValueError("Permiso desconocido.")

    try:
        usuario = obtener_identidad(motor, token)

    except ErrorSesionInvalida:
        registrar_acceso_denegado(
            motor=motor,
            permiso=permiso,
            id_recurso=id_recurso,
            direccion_ip=direccion_ip,
        )
        raise

    autorizado = tiene_permiso(
        usuario.rol,
        permiso,
    )

    if (
        autorizado
        and permiso == Permiso.CONSULTAR_EVALUACIONES_PROPIAS
    ):
        autorizado = es_propietario(
            usuario.id_usuario,
            id_propietario,
        )

    if not autorizado:
        registrar_acceso_denegado(
            motor=motor,
            permiso=permiso,
            id_usuario=usuario.id_usuario,
            id_recurso=id_recurso,
            direccion_ip=direccion_ip,
        )

        raise ErrorAccesoDenegado(
            "No tiene autorización para realizar esta operación."
        )

    id_activo = gestor_sesiones.consultar_sesion(
        token,
        registrar_actividad=True,
    )

    if id_activo != usuario.id_usuario:
        registrar_acceso_denegado(
            motor=motor,
            permiso=permiso,
            id_usuario=usuario.id_usuario,
            id_recurso=id_recurso,
            direccion_ip=direccion_ip,
        )

        raise ErrorSesionInvalida("Sesión inválida o expirada.")

    return usuario
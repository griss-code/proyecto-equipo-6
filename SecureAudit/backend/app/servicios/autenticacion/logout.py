"""
Servicio de cierre de sesión de SecureAudit.

Coordina la revocación de las sesiones activas y el registro
de los eventos de cierre de sesión en la bitácora de auditoría.

La revocación se realiza antes del registro del evento para
garantizar que la sesión permanezca invalidada incluso cuando
ocurra un error durante el almacenamiento de la auditoría.

Los identificadores de sesión no se almacenan en la bitácora,
con el propósito de evitar su exposición.
"""

from ipaddress import IPv4Address, IPv6Address

from sqlalchemy.engine import Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.seguridad.sesiones import gestor_sesiones

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)


def cerrar_sesion(
    motor: Engine,
    token: str | None,
    direccion_ip: IPv4Address | IPv6Address | None,
) -> None:
    """
    Invalida una sesión activa y registra su cierre.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión que se desea cerrar.
        direccion_ip: Dirección IP de origen de la solicitud.

    Returns:
        None. Si la sesión ya expiró o no existe, finaliza
        sin generar un registro de cierre duplicado.

    Raises:
        SQLAlchemyError: Si ocurre un error durante el
            almacenamiento del evento de auditoría.
        ValidationError: Si los datos del evento no cumplen
            las restricciones establecidas.
    """
    id_usuario = gestor_sesiones.cerrar_sesion(token)

    if id_usuario is None:
        return

    evento = EventoAuditoria(
        accion=Accion.CIERRE_SESION,
        tipo_recurso=TipoRecurso.AUTENTICACION,
        resultado=Resultado.EXITOSO,
        id_usuario=id_usuario,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:
        registrar_evento(
            conexion,
            evento,
        )
"""
Registro de eventos de auditoría de SecureAudit.

Almacena los eventos previamente validados en la tabla
bitacora_eventos mediante consultas parametrizadas.

La cuenta de aplicación dispone únicamente de permisos de
inserción sobre esta tabla, lo que restringe la consulta,
modificación y eliminación de los registros de auditoría.

La administración de la transacción corresponde al proceso
que solicita el registro del evento.
"""

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.auditoria.eventos import EventoAuditoria


INSERTAR_EVENTO = text("""
    INSERT INTO public.bitacora_eventos (
        accion,
        tipo_recurso,
        id_recurso,
        fecha_hora,
        resultado,
        direccion_ip,
        id_usuario
    )
    VALUES (
        :accion,
        :tipo_recurso,
        :id_recurso,
        :fecha_hora,
        :resultado,
        CAST(:direccion_ip AS inet),
        :id_usuario
    )
""")


def registrar_evento(
    conexion: Connection,
    evento: EventoAuditoria,
) -> None:
    """
    Registra un evento de auditoría en PostgreSQL.

    Args:
        conexion: Conexión activa con la base de datos.
        evento: Evento de auditoría previamente validado.

    Raises:
        SQLAlchemyError: Si ocurre un error durante la inserción.
    """
    parametros = {
        "accion": evento.accion.value,
        "tipo_recurso": evento.tipo_recurso.value,
        "id_recurso": evento.id_recurso,
        "fecha_hora": evento.fecha_hora,
        "resultado": evento.resultado.value,
        "direccion_ip": (
            str(evento.direccion_ip)
            if evento.direccion_ip is not None
            else None
        ),
        "id_usuario": evento.id_usuario,
    }

    conexion.execute(INSERTAR_EVENTO, parametros)
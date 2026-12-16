"""
Servicio de envío de soluciones de SecureAudit.

Autoriza al analista, valida el archivo Python, comprueba
que el incidente exista y siga pendiente, almacena el script mediante
el repositorio seguro y registra sus metadatos junto con
el evento de auditoría.

Si la transacción de PostgreSQL no puede confirmarse después
del almacenamiento, solicita la eliminación compensatoria
del archivo para evitar recursos huérfanos.
"""

from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.engine import Connection, Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.seguridad.permisos import (
    Permiso,
)

from app.core.validaciones.archivos import (
    validar_script,
)

from app.infraestructura.almacenamiento.cliente import (
    ErrorRepositorio,
    eliminar_script,
    enviar_script,
)

from app.infraestructura.almacenamiento.repositorio import (
    Destino,
)

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.incidentes import (
    obtener_incidente_por_id,
)

from app.infraestructura.persistencia.soluciones import (
    listar_incidentes_solucionados,
    registrar_solucion,
)

from app.servicios.autenticacion.autorizacion import (
    autorizar_operacion,
)

from app.servicios.catalogo_stride.consultar_catalogo import (
    ErrorIncidenteInexistente,
)


class ErrorIncidenteSolucionado(Exception):
    """El analista ya cuenta con una solución aprobada."""


@dataclass(
    frozen=True,
    repr=False,
)
class ArchivoSolucion:
    """Representa el archivo recibido del analista."""

    nombre: str = field(
        repr=False,
    )

    contenido: bytes = field(
        repr=False,
    )

    def __repr__(self) -> str:
        """Oculta los datos proporcionados por el usuario."""

        return "ArchivoSolucion()"


def _comprobar_pendiente(
    conexion: Connection,
    id_incidente: int,
    id_analista: int,
) -> None:
    """
    Rechaza los envíos a incidentes ya solucionados.

    Raises:
        ErrorIncidenteSolucionado: Si el analista ya cuenta con
            una solución aprobada para el incidente.
    """

    if id_incidente in listar_incidentes_solucionados(
        conexion,
        id_analista,
    ):
        raise ErrorIncidenteSolucionado(
            "El incidente ya fue solucionado."
        )


def _compensar_archivo(
    identificador: UUID,
) -> None:
    """Retira una solución que no pudo persistirse."""

    try:
        eliminar_script(
            destino=Destino.SOLUCIONES,
            identificador=identificador,
        )

    except (TypeError, ValueError, ErrorRepositorio) as error:
        raise ErrorRepositorio(
            "No fue posible revertir el archivo de solución."
        ) from error


def enviar_solucion(
    motor: Engine,
    token: str | None,
    id_incidente: int,
    archivo: ArchivoSolucion,
    direccion_ip: str | None = None,
) -> int:
    """
    Registra una solución enviada por un analista.

    El registro y su auditoría comparten una transacción.
    Si esta falla después del almacenamiento físico, se
    elimina el archivo mediante el repositorio privilegiado.

    Returns:
        Identificador de la solución registrada.
    """

    if not isinstance(
        archivo,
        ArchivoSolucion,
    ):
        raise TypeError(
            "El archivo de solución es inválido."
        )

    script = validar_script(
        archivo.nombre,
        archivo.contenido,
    )

    usuario = autorizar_operacion(
        motor=motor,
        token=token,
        permiso=Permiso.ENVIAR_SOLUCION,
        direccion_ip=direccion_ip,
    )

    with motor.connect() as conexion:
        incidente = obtener_incidente_por_id(
            conexion,
            id_incidente,
        )

        if incidente is None:
            raise ErrorIncidenteInexistente(
                "El incidente solicitado no existe."
            )

        _comprobar_pendiente(
            conexion,
            id_incidente,
            usuario.id_usuario,
        )

    metadatos = enviar_script(
        destino=Destino.SOLUCIONES,
        nombre=archivo.nombre,
        contenido=script.contenido,
    )

    try:
        with motor.begin() as conexion:
            # Pudo aprobarse otra solución durante el envío.
            _comprobar_pendiente(
                conexion,
                id_incidente,
                usuario.id_usuario,
            )

            id_solucion = registrar_solucion(
                conexion=conexion,
                id_incidente=id_incidente,
                id_analista=usuario.id_usuario,
                metadatos=metadatos,
            )

            evento = EventoAuditoria(
                accion=Accion.ENVIO_SOLUCION,
                tipo_recurso=TipoRecurso.SOLUCION,
                resultado=Resultado.EXITOSO,
                id_usuario=usuario.id_usuario,
                id_recurso=id_solucion,
                direccion_ip=direccion_ip,
            )

            registrar_evento(
                conexion,
                evento,
            )

    except Exception as error:
        try:
            _compensar_archivo(
                metadatos.identificador
            )

        except ErrorRepositorio as compensacion:
            raise compensacion from error

        raise

    return id_solucion

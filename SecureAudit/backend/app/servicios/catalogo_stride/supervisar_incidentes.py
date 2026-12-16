"""
Servicio de supervisión de incidentes de SecureAudit.

Permite al auditor consultar los indicadores generales y conocer qué
analistas solucionaron cada incidente.

El estado de supervisión se calcula en cada consulta y no interviene
en los envíos: cada analista conserva su propio estado.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.engine import Connection, Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.seguridad.permisos import Permiso

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.incidentes import (
    listar_incidentes,
    obtener_incidente_por_id,
)

from app.infraestructura.persistencia.soluciones import (
    EstadisticasAuditoria,
    EvaluacionSolucion,
    listar_analistas_aprobados,
    listar_aprobaciones_incidente,
    obtener_estadisticas_auditoria,
)

from app.servicios.autenticacion.autorizacion import (
    autorizar_operacion,
)

from app.servicios.catalogo_stride.consultar_catalogo import (
    ErrorIncidenteInexistente,
)


@dataclass(frozen=True)
class IncidenteSupervisado:
    """Incidente con los analistas que lo solucionaron."""

    id_incidente: int
    nombre: str
    descripcion: str
    categoria: str
    fecha_creacion: datetime
    analistas: list[str]


@dataclass(frozen=True)
class AprobacionesIncidente:
    """
    Soluciones aprobadas de un incidente.

    Un analista con varias aprobaciones se cuenta una sola vez.
    """

    analistas_aprobados: int
    aprobaciones: tuple[EvaluacionSolucion, ...]


def _registrar_supervision(
    conexion: Connection,
    id_usuario: int,
    direccion_ip: str | None,
    id_incidente: int | None = None,
    resultado: Resultado = Resultado.EXITOSO,
) -> None:
    """Registra una consulta de supervisión en la bitácora."""
    registrar_evento(
        conexion,
        EventoAuditoria(
            accion=Accion.SUPERVISION_INCIDENTES,
            tipo_recurso=TipoRecurso.INCIDENTE,
            resultado=resultado,
            id_usuario=id_usuario,
            id_recurso=id_incidente,
            direccion_ip=direccion_ip,
        ),
    )


def supervisar_estadisticas(
    motor: Engine,
    token: str | None,
    direccion_ip: str | None = None,
) -> EstadisticasAuditoria:
    """
    Calcula los indicadores de todos los analistas.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario no es auditor.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """
    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.SUPERVISAR_INCIDENTES,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:
        estadisticas = obtener_estadisticas_auditoria(conexion)

        _registrar_supervision(
            conexion,
            usuario.id_usuario,
            direccion_ip,
        )

    return estadisticas


def supervisar_incidentes(
    motor: Engine,
    token: str | None,
    limite: int,
    desplazamiento: int,
    direccion_ip: str | None = None,
) -> list[IncidenteSupervisado]:
    """
    Recupera una página de incidentes con sus aprobaciones.

    Raises:
        Las mismas excepciones que supervisar_estadisticas.
    """
    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.SUPERVISAR_INCIDENTES,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:
        incidentes = listar_incidentes(
            conexion,
            limite=limite,
            desplazamiento=desplazamiento,
        )
        analistas = listar_analistas_aprobados(conexion)

        _registrar_supervision(
            conexion,
            usuario.id_usuario,
            direccion_ip,
        )

    return [
        IncidenteSupervisado(
            id_incidente=incidente.id_incidente,
            nombre=incidente.nombre,
            descripcion=incidente.descripcion,
            categoria=incidente.categoria,
            fecha_creacion=incidente.fecha_creacion,
            analistas=analistas.get(
                incidente.id_incidente,
                [],
            ),
        )
        for incidente in incidentes
    ]


def supervisar_aprobaciones(
    motor: Engine,
    token: str | None,
    id_incidente: int,
    direccion_ip: str | None = None,
) -> AprobacionesIncidente:
    """
    Recupera las soluciones aprobadas de un incidente.

    Raises:
        ErrorIncidenteInexistente: Si el incidente no existe.
        Las mismas excepciones que supervisar_estadisticas.
    """
    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.SUPERVISAR_INCIDENTES,
        id_recurso=id_incidente,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:
        existe = obtener_incidente_por_id(
            conexion,
            id_incidente,
        ) is not None
        aprobaciones = listar_aprobaciones_incidente(
            conexion,
            id_incidente,
        )

        _registrar_supervision(
            conexion,
            usuario.id_usuario,
            direccion_ip,
            id_incidente,
            Resultado.EXITOSO if existe else Resultado.FALLIDO,
        )

    # Se genera después de confirmar el evento de auditoría.
    if not existe:
        raise ErrorIncidenteInexistente(
            "El incidente solicitado no existe."
        )

    return AprobacionesIncidente(
        analistas_aprobados=len({
            aprobacion.id_analista for aprobacion in aprobaciones
        }),
        aprobaciones=tuple(aprobaciones),
    )

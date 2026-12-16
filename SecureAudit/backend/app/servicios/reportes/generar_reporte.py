"""
Servicio de generación de reportes de SecureAudit.

Permite al auditor resumir las evaluaciones que cumplen los criterios
seleccionados. El resumen se calcula sobre los mismos registros que se
entregan, por lo que los indicadores y el detalle siempre coinciden.

Los reportes solo se consultan en la plataforma y no se almacenan.
"""

from collections import Counter
from dataclasses import dataclass

from sqlalchemy.engine import Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.seguridad.permisos import Permiso

from app.core.validaciones.reportes import (
    CriteriosReporte,
    ResultadoFinal,
)

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.reportes import (
    EvaluacionReporte,
    OpcionReporte,
    listar_analistas_reporte,
    listar_evaluaciones_reporte,
    listar_incidentes_reporte,
)

from app.servicios.autenticacion.autorizacion import (
    autorizar_operacion,
)


@dataclass(frozen=True)
class OpcionesReporte:
    """Valores disponibles para los criterios."""

    incidentes: list[OpcionReporte]
    analistas: list[OpcionReporte]


@dataclass(frozen=True)
class ResumenReporte:
    """Cantidad de soluciones por resultado final."""

    recibidas: int
    aprobadas: int
    rechazadas: int
    pendientes: int
    errores: int


@dataclass(frozen=True)
class Reporte:
    """Resumen y detalle de los mismos registros."""

    resumen: ResumenReporte
    evaluaciones: list[EvaluacionReporte]


def _resumir(
    evaluaciones: list[EvaluacionReporte],
) -> ResumenReporte:
    """Cuenta las evaluaciones según su resultado final."""
    cantidades = Counter(x.resultado for x in evaluaciones)

    return ResumenReporte(
        recibidas=len(evaluaciones),
        aprobadas=cantidades[ResultadoFinal.APROBADA],
        rechazadas=cantidades[ResultadoFinal.RECHAZADA],
        pendientes=cantidades[ResultadoFinal.PENDIENTE],
        errores=cantidades[ResultadoFinal.ERROR],
    )


def consultar_opciones(
    motor: Engine,
    token: str | None,
    direccion_ip: str | None = None,
) -> OpcionesReporte:
    """
    Recupera los incidentes y analistas que pueden seleccionarse.

    No genera un reporte: solo se registran los accesos denegados.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario no es auditor.
        SQLAlchemyError: Si falla la consulta.
    """
    autorizar_operacion(
        motor,
        token,
        Permiso.GENERAR_REPORTE,
        direccion_ip=direccion_ip,
    )

    with motor.connect() as conexion:
        return OpcionesReporte(
            incidentes=listar_incidentes_reporte(conexion),
            analistas=listar_analistas_reporte(conexion),
        )


def generar_reporte(
    motor: Engine,
    token: str | None,
    criterios: CriteriosReporte,
    direccion_ip: str | None = None,
) -> Reporte:
    """
    Genera un reporte y lo registra en la bitácora.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario no es auditor.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """
    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.GENERAR_REPORTE,
        direccion_ip=direccion_ip,
    )

    # El reporte no se entrega si no puede registrarse.
    with motor.begin() as conexion:
        evaluaciones = listar_evaluaciones_reporte(
            conexion,
            criterios,
        )

        registrar_evento(
            conexion,
            EventoAuditoria(
                accion=Accion.GENERACION_REPORTE,
                tipo_recurso=TipoRecurso.REPORTE,
                resultado=Resultado.EXITOSO,
                id_usuario=usuario.id_usuario,
                direccion_ip=direccion_ip,
            ),
        )

    return Reporte(
        resumen=_resumir(evaluaciones),
        evaluaciones=evaluaciones,
    )

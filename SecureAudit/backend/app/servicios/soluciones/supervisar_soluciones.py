"""
Servicio de supervisión de soluciones de SecureAudit.

Permite al auditor consultar las soluciones de todos los analistas,
el estado de su evaluación, su código fuente y los resultados de su
análisis estático.

El código se solicita al repositorio y solo se entrega cuando
coincide con la huella registrada al recibir la solución.
"""

import logging

from dataclasses import dataclass, field
from enum import StrEnum

from pydantic import SecretStr

from sqlalchemy.engine import Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.seguridad.permisos import Permiso

from app.infraestructura.almacenamiento.cliente import (
    ErrorRepositorio,
    leer_solucion,
)

from app.infraestructura.almacenamiento.integridad import (
    interpretar_nombre_almacenamiento,
    verificar_integridad,
)

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.soluciones import (
    EvaluacionSolucion,
    SolucionRegistrada,
    listar_evaluaciones,
    obtener_evaluacion_solucion,
    obtener_solucion_por_id,
)

from app.infraestructura.sonarqube.consulta import (
    ResultadoSonarQube,
)

from app.servicios.autenticacion.autorizacion import (
    autorizar_operacion,
)

from app.servicios.evaluaciones.consultar_evaluaciones import (
    recuperar_resultado,
)


logger = logging.getLogger(__name__)


class ErrorSolucionInexistente(Exception):
    """La solución solicitada no existe."""


class EstadoCodigo(StrEnum):
    """Disponibilidad del código fuente de una solución."""

    DISPONIBLE = "DISPONIBLE"
    ALTERADO = "ALTERADO"
    NO_DISPONIBLE = "NO_DISPONIBLE"


@dataclass(frozen=True)
class DetalleSolucion:
    """Información de una solución disponible para el auditor."""

    evaluacion: EvaluacionSolucion
    sha256: str
    estado_codigo: EstadoCodigo
    codigo: str | None = field(repr=False)


def _registrar_supervision(
    motor: Engine,
    id_usuario: int,
    direccion_ip: str | None,
    id_solucion: int | None = None,
    resultado: Resultado = Resultado.EXITOSO,
) -> None:
    """Registra una consulta de supervisión en la bitácora."""
    with motor.begin() as conexion:
        registrar_evento(
            conexion,
            EventoAuditoria(
                accion=Accion.SUPERVISION_SOLUCIONES,
                tipo_recurso=TipoRecurso.SOLUCION,
                resultado=resultado,
                id_usuario=id_usuario,
                id_recurso=id_solucion,
                direccion_ip=direccion_ip,
            ),
        )


def _recuperar_codigo(
    solucion: SolucionRegistrada,
) -> tuple[EstadoCodigo, str | None]:
    """
    Recupera el código y comprueba su huella registrada.

    Un archivo alterado no se entrega: no corresponde a la
    solución que fue evaluada.
    """
    try:
        contenido = leer_solucion(
            interpretar_nombre_almacenamiento(solucion.ruta)
        )

        if not verificar_integridad(contenido, solucion.sha256):
            logger.error(
                "Integridad inválida en la solución %d.",
                solucion.id_solucion,
            )

            return EstadoCodigo.ALTERADO, None

        return EstadoCodigo.DISPONIBLE, contenido.decode("utf-8")

    except (ErrorRepositorio, ValueError) as error:
        logger.warning(
            "Código no disponible para la solución %d. "
            "Tipo de error: %s",
            solucion.id_solucion,
            type(error).__name__,
        )

        return EstadoCodigo.NO_DISPONIBLE, None


def supervisar_soluciones(
    motor: Engine,
    token: str | None,
    limite: int,
    desplazamiento: int,
    direccion_ip: str | None = None,
) -> list[EvaluacionSolucion]:
    """
    Recupera una página de las soluciones de todos los analistas.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """
    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.SUPERVISAR_SOLUCIONES,
        direccion_ip=direccion_ip,
    )

    with motor.connect() as conexion:
        soluciones = listar_evaluaciones(
            conexion,
            limite,
            desplazamiento,
        )

    _registrar_supervision(
        motor,
        usuario.id_usuario,
        direccion_ip,
    )

    return soluciones


def _supervisar(
    motor: Engine,
    token: str | None,
    id_solucion: int,
    direccion_ip: str | None,
) -> tuple[EvaluacionSolucion, SolucionRegistrada]:
    """
    Autoriza, recupera y audita la consulta de una solución.

    Raises:
        ErrorSolucionInexistente: Si la solución no existe.
        Las mismas excepciones que supervisar_soluciones.
    """
    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.SUPERVISAR_SOLUCIONES,
        id_recurso=id_solucion,
        direccion_ip=direccion_ip,
    )

    with motor.connect() as conexion:
        evaluacion = obtener_evaluacion_solucion(
            conexion,
            id_solucion,
        )
        solucion = obtener_solucion_por_id(
            conexion,
            id_solucion,
        )

    existe = evaluacion is not None and solucion is not None

    _registrar_supervision(
        motor,
        usuario.id_usuario,
        direccion_ip,
        id_solucion,
        Resultado.EXITOSO if existe else Resultado.FALLIDO,
    )

    if not existe:
        raise ErrorSolucionInexistente(
            "La solución solicitada no existe."
        )

    return evaluacion, solucion


def supervisar_solucion(
    motor: Engine,
    token: str | None,
    id_solucion: int,
    direccion_ip: str | None = None,
) -> DetalleSolucion:
    """
    Recupera el estado, la huella y el código de una solución.

    Raises:
        Las mismas excepciones que _supervisar.
    """
    evaluacion, solucion = _supervisar(
        motor,
        token,
        id_solucion,
        direccion_ip,
    )

    estado_codigo, codigo = _recuperar_codigo(solucion)

    return DetalleSolucion(
        evaluacion=evaluacion,
        sha256=solucion.sha256,
        estado_codigo=estado_codigo,
        codigo=codigo,
    )


def supervisar_analisis(
    motor: Engine,
    token: str | None,
    id_solucion: int,
    url_sonarqube: str,
    token_sonarqube: SecretStr | None,
    direccion_ip: str | None = None,
) -> ResultadoSonarQube | None:
    """
    Recupera los resultados de SonarQube de una solución.

    Returns:
        Resultados del análisis o None si no están disponibles.

    Raises:
        Las mismas excepciones que _supervisar.
    """
    evaluacion, _ = _supervisar(
        motor,
        token,
        id_solucion,
        direccion_ip,
    )

    return recuperar_resultado(
        evaluacion,
        url_sonarqube,
        token_sonarqube,
    )

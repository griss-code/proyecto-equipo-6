"""
Servicio de consulta de evaluaciones de SecureAudit.

Permite al analista consultar el estado de sus soluciones y los
resultados de su análisis estático.

El propietario se obtiene siempre de PostgreSQL. Una solución ajena
y una inexistente producen la misma denegación, para no revelar los
identificadores registrados.
"""

import logging

from sqlalchemy.engine import Engine

from pydantic import SecretStr

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.evaluaciones.analisis import EstadoAnalisis

from app.core.seguridad.permisos import Permiso

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.soluciones import (
    EstadisticasAnalista,
    EvaluacionSolucion,
    listar_evaluaciones_analista,
    obtener_estadisticas_analista,
    obtener_evaluacion_solucion,
)

from app.infraestructura.sonarqube.consulta import (
    ConsultaSonarQube,
    ResultadoSonarQube,
)

from app.infraestructura.sonarqube.errores import (
    ErrorSonarQube,
)

from app.servicios.autenticacion.autorizacion import (
    ErrorSesionInvalida,
    autorizar_operacion,
    obtener_identidad,
)


logger = logging.getLogger(__name__)


# Estados en los que SonarQube puede tener resultados concluyentes.
ESTADOS_CON_RESULTADOS = frozenset({
    EstadoAnalisis.APROBADO,
    EstadoAnalisis.RECHAZADO,
})


def _registrar_consulta(
    motor: Engine,
    id_usuario: int,
    direccion_ip: str | None,
    id_evaluacion: int | None = None,
) -> None:
    """Registra una consulta autorizada en la bitácora."""
    with motor.begin() as conexion:
        registrar_evento(
            conexion,
            EventoAuditoria(
                accion=Accion.CONSULTA_EVALUACIONES_PROPIAS,
                tipo_recurso=TipoRecurso.EVALUACION,
                resultado=Resultado.EXITOSO,
                id_usuario=id_usuario,
                id_recurso=id_evaluacion,
                direccion_ip=direccion_ip,
            ),
        )


def _autorizar_analista(
    motor: Engine,
    token: str | None,
    direccion_ip: str | None,
) -> int:
    """
    Autoriza la consulta de la información propia.

    Returns:
        Identificador del analista autenticado.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso.
    """
    try:
        id_propietario = obtener_identidad(
            motor,
            token,
        ).id_usuario

    except ErrorSesionInvalida:
        # La autorización registra y rechaza la sesión inválida.
        id_propietario = None

    return autorizar_operacion(
        motor,
        token,
        Permiso.CONSULTAR_EVALUACIONES_PROPIAS,
        id_propietario=id_propietario,
        direccion_ip=direccion_ip,
    ).id_usuario


def recuperar_resultado(
    evaluacion: EvaluacionSolucion,
    url_sonarqube: str,
    token_sonarqube: SecretStr | None,
) -> ResultadoSonarQube | None:
    """
    Solicita a SonarQube los resultados de una evaluación.

    No comprueba permisos: debe utilizarse después de autorizar
    la consulta de la solución.

    Returns:
        Resultados del análisis o None si no están disponibles.
    """
    if (
        token_sonarqube is None
        or evaluacion.analisis_estatico
        not in ESTADOS_CON_RESULTADOS
    ):
        return None

    cliente = ConsultaSonarQube(url_sonarqube, token_sonarqube)

    try:
        return cliente.consultar_resultado(
            evaluacion.id_solucion
        )

    except ErrorSonarQube as error:
        logger.warning(
            "Resultados no disponibles para la solución %d. "
            "Tipo de error: %s",
            evaluacion.id_solucion,
            type(error).__name__,
        )

        return None

    finally:
        cliente.cerrar()


def consultar_evaluaciones(
    motor: Engine,
    token: str | None,
    limite: int,
    desplazamiento: int,
    direccion_ip: str | None = None,
) -> list[EvaluacionSolucion]:
    """
    Recupera las evaluaciones del analista autenticado.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión.
        limite: Cantidad máxima de registros.
        desplazamiento: Cantidad de registros omitidos.
        direccion_ip: Dirección IP de origen.

    Returns:
        Evaluaciones propias, de la más reciente a la más antigua.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """
    id_analista = _autorizar_analista(
        motor,
        token,
        direccion_ip,
    )

    with motor.connect() as conexion:
        evaluaciones = listar_evaluaciones_analista(
            conexion,
            id_analista,
            limite,
            desplazamiento,
        )

    _registrar_consulta(
        motor,
        id_analista,
        direccion_ip,
    )

    return evaluaciones


def consultar_estadisticas(
    motor: Engine,
    token: str | None,
    direccion_ip: str | None = None,
) -> EstadisticasAnalista:
    """
    Calcula las estadísticas del analista autenticado.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión.
        direccion_ip: Dirección IP de origen.

    Returns:
        Incidentes disponibles, envíos y resultados propios.

    Raises:
        Las mismas excepciones que consultar_evaluaciones.
    """
    id_analista = _autorizar_analista(
        motor,
        token,
        direccion_ip,
    )

    with motor.connect() as conexion:
        estadisticas = obtener_estadisticas_analista(
            conexion,
            id_analista,
        )

    _registrar_consulta(
        motor,
        id_analista,
        direccion_ip,
    )

    return estadisticas


def consultar_evaluacion(
    motor: Engine,
    token: str | None,
    id_solucion: int,
    direccion_ip: str | None = None,
) -> EvaluacionSolucion:
    """
    Recupera el estado de la evaluación de una solución propia.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión.
        id_solucion: Identificador de la solución.
        direccion_ip: Dirección IP de origen.

    Returns:
        Estado vigente de la evaluación.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso o
            la solución no existe o pertenece a otro analista.
        ValueError: Si el identificador es inválido.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """
    with motor.connect() as conexion:
        evaluacion = obtener_evaluacion_solucion(
            conexion,
            id_solucion,
        )

    id_evaluacion = (
        evaluacion.id_evaluacion if evaluacion else None
    )

    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.CONSULTAR_EVALUACIONES_PROPIAS,
        id_recurso=id_evaluacion,
        id_propietario=(
            evaluacion.id_analista if evaluacion else None
        ),
        direccion_ip=direccion_ip,
    )

    _registrar_consulta(
        motor,
        usuario.id_usuario,
        direccion_ip,
        id_evaluacion,
    )

    return evaluacion


def consultar_analisis(
    motor: Engine,
    token: str | None,
    id_solucion: int,
    url_sonarqube: str,
    token_sonarqube: SecretStr | None,
    direccion_ip: str | None = None,
) -> ResultadoSonarQube | None:
    """
    Recupera los resultados de SonarQube de una solución propia.

    SonarQube solo se consulta después de autorizar al analista y
    sin mantener abierta una transacción de PostgreSQL.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión.
        id_solucion: Identificador de la solución.
        url_sonarqube: Dirección local de SonarQube.
        token_sonarqube: Token de la cuenta de consulta.
        direccion_ip: Dirección IP de origen.

    Returns:
        Resultados del análisis o None si no están disponibles.

    Raises:
        Las mismas excepciones que consultar_evaluacion.
    """
    evaluacion = consultar_evaluacion(
        motor,
        token,
        id_solucion,
        direccion_ip=direccion_ip,
    )

    return recuperar_resultado(
        evaluacion,
        url_sonarqube,
        token_sonarqube,
    )

"""
Servicio de análisis estático de soluciones de SecureAudit.

Coordina el reclamo de una solución, la comprobación de su
integridad, sintaxis y directivas, el análisis con SonarQube y el registro del
resultado junto con su evento de auditoría.

El análisis se realiza fuera de las transacciones de PostgreSQL.
Cualquier fallo produce el estado ERROR: la aprobación requiere
una respuesta afirmativa del Quality Gate. La excepción es una caída
confirmada de SonarQube, que repite el análisis de forma acotada.
"""

import logging
import shutil
import time

from dataclasses import dataclass
from pathlib import Path
from tempfile import mkdtemp

from sqlalchemy.engine import Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.configuracion_evaluador import (
    ConfiguracionEvaluador,
)

from app.core.evaluaciones.analisis import EstadoAnalisis

from app.core.validaciones.directivas import (
    ErrorDirectivaProhibida,
    validar_directivas,
)

from app.core.validaciones.sintaxis import (
    ErrorSintaxis,
    validar_sintaxis,
)

from app.infraestructura.almacenamiento.integridad import (
    interpretar_nombre_almacenamiento,
    verificar_integridad,
)

from app.infraestructura.almacenamiento.repositorio import (
    Destino,
    leer_script,
)

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.evaluaciones import (
    EvaluacionReclamada,
    reclamar_solucion,
    registrar_resultado,
)

from app.infraestructura.sonarqube.cliente import (
    ClienteSonarQube,
)

from app.infraestructura.sonarqube.errores import (
    ErrorRespuestaSonarQube,
    ErrorSonarQube,
    ErrorSonarQubeNoDisponible,
)

from app.infraestructura.sonarqube.escaner import (
    NOMBRE_FUENTE,
    ejecutar_escaner,
)

from app.infraestructura.sonarqube.identificadores import (
    generar_clave_proyecto,
)


MAXIMO_INTENTOS = 3
INTERVALO_RECUPERACION_SEGUNDOS = 5

# Un intento dura como máximo unos nueve minutos. Iniciado antes de
# este límite, termina antes de que el reclamo se considere
# abandonado (MINUTOS_RECLAMO_ABANDONADO).
LIMITE_REINTENTO_SEGUNDOS = 20 * 60

logger = logging.getLogger(__name__)


class ErrorIntegridad(Exception):
    """Indica que el archivo no coincide con su huella."""


class AnalisisAplazado(ErrorSonarQubeNoDisponible):
    """Indica que SonarQube no se recuperó a tiempo."""


@dataclass(frozen=True)
class AnalisisRegistrado:
    """Representa el resultado registrado de una solución."""

    id_solucion: int
    estado: EstadoAnalisis


def _recuperar_contenido(
    evaluacion: EvaluacionReclamada,
) -> bytes:
    """
    Lee la solución y comprueba su integridad.

    Raises:
        ValueError: Si la ruta registrada no es un UUID.
        OSError: Si el archivo no puede leerse.
        ErrorIntegridad: Si la huella no coincide.
    """
    contenido = leer_script(
        Destino.SOLUCIONES,
        interpretar_nombre_almacenamiento(evaluacion.ruta),
    )

    if not verificar_integridad(contenido, evaluacion.sha256):
        raise ErrorIntegridad(
            "La integridad de la solución no coincide."
        )

    return contenido


def _analizar_copia(
    contenido: bytes,
    evaluacion: EvaluacionReclamada,
    configuracion: ConfiguracionEvaluador,
    cliente: ClienteSonarQube,
) -> bool:
    """
    Analiza una copia privada y elimina siempre sus temporales.

    mkdtemp crea el directorio con permisos 0700. Un fallo de
    limpieza se propaga para no aprobar en silencio un análisis
    que dejó una copia de la solución en el sistema.

    Returns:
        True si el Quality Gate aprobó la solución.

    Raises:
        OSError: Si fallan las operaciones con los temporales.
        ErrorIntegridad: Si la copia no coincide con la huella.
        ErrorSonarQube: Si el análisis no es concluyente.
    """
    clave = generar_clave_proyecto(evaluacion.id_solucion)

    directorio = Path(mkdtemp(
        prefix="analisis-",
        dir=configuracion.EVALUADOR_DIRECTORIO_TEMPORAL,
    ))

    try:
        fuente = directorio / NOMBRE_FUENTE
        fuente.write_bytes(contenido)
        fuente.chmod(0o400)

        # Se analiza la copia: su huella debe ser la registrada.
        if not verificar_integridad(
            fuente.read_bytes(),
            evaluacion.sha256,
        ):
            raise ErrorIntegridad(
                "La integridad de la copia no coincide."
            )

        trabajo = directorio / "trabajo"
        trabajo.mkdir(mode=0o700)

        id_tarea = ejecutar_escaner(
            ejecutable=configuracion.SONAR_SCANNER_PATH,
            url=configuracion.SONAR_URL,
            token=configuracion.SONAR_TOKEN,
            fuente=fuente,
            trabajo=trabajo,
            clave_proyecto=clave,
        )

        id_analisis = cliente.esperar_analisis(id_tarea, clave)

        return cliente.consultar_quality_gate(
            id_analisis,
            clave,
        )

    finally:
        shutil.rmtree(directorio)


def _sonarqube_disponible(cliente: ClienteSonarQube) -> bool:
    """Indica si SonarQube está operativo en este momento."""
    try:
        cliente.comprobar_disponibilidad()

    except ErrorSonarQube:
        return False

    return True


def _analizar_con_reintentos(
    contenido: bytes,
    evaluacion: EvaluacionReclamada,
    configuracion: ConfiguracionEvaluador,
    cliente: ClienteSonarQube,
) -> bool:
    """
    Repite el análisis si lo interrumpió una caída de SonarQube.

    Un fallo se considera temporal solo si SonarQube deja de estar
    operativo. Con el servidor disponible, el mismo error es
    permanente: token rechazado, SonarScanner fallido o tiempo
    agotado. Una respuesta inválida nunca se repite.

    Returns:
        True si el Quality Gate aprobó la solución.

    Raises:
        AnalisisAplazado: Si SonarQube no se recuperó dentro del
            límite. No se registra ningún resultado.
        ErrorSonarQube: Si el fallo es permanente o se agotaron
            los intentos.
    """
    limite = time.monotonic() + LIMITE_REINTENTO_SEGUNDOS
    intento = 1

    while True:
        try:
            return _analizar_copia(
                contenido,
                evaluacion,
                configuracion,
                cliente,
            )

        except ErrorRespuestaSonarQube:
            raise

        except ErrorSonarQube:
            if (
                intento == MAXIMO_INTENTOS
                or _sonarqube_disponible(cliente)
            ):
                raise

        logger.warning(
            "SonarQube no disponible durante el análisis de la "
            "solución %d. Intento %d de %d.",
            evaluacion.id_solucion,
            intento,
            MAXIMO_INTENTOS,
        )

        while not _sonarqube_disponible(cliente):
            if time.monotonic() >= limite:
                raise AnalisisAplazado(
                    "SonarQube no se recuperó a tiempo."
                )

            time.sleep(INTERVALO_RECUPERACION_SEGUNDOS)

        if time.monotonic() >= limite:
            raise AnalisisAplazado(
                "SonarQube no se recuperó a tiempo."
            )

        intento += 1


def _determinar_desenlace(
    evaluacion: EvaluacionReclamada,
    configuracion: ConfiguracionEvaluador,
    cliente: ClienteSonarQube,
) -> tuple[EstadoAnalisis, Resultado]:
    """
    Obtiene el estado del análisis y el resultado de auditoría.

    Se captura cualquier excepción para que un fallo imprevisto se
    registre como ERROR. Solo se anota su tipo: el mensaje original
    podría contener rutas.

    Returns:
        Estado del análisis y resultado para la bitácora. Un rechazo
        es una evaluación exitosa con un veredicto desfavorable.

    Raises:
        AnalisisAplazado: Si SonarQube continúa fuera de servicio.
    """
    try:
        contenido = _recuperar_contenido(evaluacion)
        validar_sintaxis(contenido)
        validar_directivas(contenido)

        aprobado = _analizar_con_reintentos(
            contenido,
            evaluacion,
            configuracion,
            cliente,
        )

    except (ErrorSintaxis, ErrorDirectivaProhibida) as error:
        logger.info(
            "Solución %d rechazada antes del análisis. "
            "Motivo: %s",
            evaluacion.id_solucion,
            type(error).__name__,
        )

        return EstadoAnalisis.RECHAZADO, Resultado.EXITOSO

    except AnalisisAplazado:
        raise

    except ErrorIntegridad:
        logger.error(
            "Integridad inválida en la solución %d.",
            evaluacion.id_solucion,
        )

        return EstadoAnalisis.ERROR, Resultado.FALLIDO

    except Exception as error:
        logger.error(
            "No se pudo analizar la solución %d. "
            "Tipo de error: %s",
            evaluacion.id_solucion,
            type(error).__name__,
        )

        return EstadoAnalisis.ERROR, Resultado.ERROR_SERVICIO

    if aprobado:
        return EstadoAnalisis.APROBADO, Resultado.EXITOSO

    return EstadoAnalisis.RECHAZADO, Resultado.EXITOSO


def analizar_siguiente(
    motor: Engine,
    configuracion: ConfiguracionEvaluador,
    cliente: ClienteSonarQube,
) -> AnalisisRegistrado | None:
    """
    Analiza la siguiente solución pendiente.

    El reclamo se confirma antes del análisis para que sea visible
    a los demás trabajadores. El resultado y su evento comparten
    una transacción: no puede existir uno sin el otro.

    Args:
        motor: Motor con las credenciales del trabajador.
        configuracion: Configuración validada del trabajador.
        cliente: Cliente de la API de SonarQube.

    Returns:
        Resultado registrado o None si no hay soluciones.

    Raises:
        AnalisisAplazado: Si SonarQube continúa fuera de servicio.
            La evaluación permanece en análisis y se recupera como
            un reclamo abandonado.
        ErrorReclamoPerdido: Si otro trabajador recuperó la
            evaluación durante el análisis.
        SQLAlchemyError: Si falla PostgreSQL. La evaluación
            permanece en análisis hasta que pueda recuperarse.
    """
    with motor.begin() as conexion:
        evaluacion = reclamar_solucion(conexion)

    if evaluacion is None:
        return None

    estado, auditoria = _determinar_desenlace(
        evaluacion,
        configuracion,
        cliente,
    )

    with motor.begin() as conexion:
        registrar_resultado(conexion, evaluacion, estado)

        registrar_evento(
            conexion,
            EventoAuditoria(
                accion=Accion.EVALUACION_SOLUCION,
                tipo_recurso=TipoRecurso.EVALUACION,
                resultado=auditoria,
                id_recurso=evaluacion.id_evaluacion,
            ),
        )

    return AnalisisRegistrado(
        id_solucion=evaluacion.id_solucion,
        estado=estado,
    )

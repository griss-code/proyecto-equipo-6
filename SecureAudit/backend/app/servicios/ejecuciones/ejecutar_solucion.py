"""
Servicio de ejecución dinámica de soluciones de SecureAudit.

Coordina el reclamo de una solución aprobada por el análisis
estático, la recuperación íntegra de los scripts, la evaluación de
los casos y el registro del resultado con su evento de auditoría.
"""

import logging
import time

from dataclasses import dataclass

from sqlalchemy.engine import Connection, Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.configuracion_ejecutor import (
    ConfiguracionEjecutor,
)

from app.core.ejecuciones.modelos import (
    Escenario,
    Motivo,
    ResultadoEjecucion,
    Veredicto,
)

from app.core.validaciones.casos_prueba import (
    CasoPrueba,
    CasosPruebaIncidente,
)

from app.core.validaciones.parametros import (
    ParametroEntrada,
    ParametrosIncidente,
)

from app.infraestructura.almacenamiento.integridad import (
    interpretar_nombre_almacenamiento,
    verificar_integridad,
)

from app.infraestructura.almacenamiento.repositorio import (
    Destino,
    leer_script,
)

from app.infraestructura.contenedores.cliente import ClienteDocker

from app.infraestructura.persistencia.archivos_incidente import (
    ArchivoIncidente,
    TipoArchivoIncidente,
    listar_archivos_incidente,
)

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.casos_prueba import (
    CasoPruebaRegistrado,
    listar_casos_prueba,
)

from app.infraestructura.persistencia.ejecuciones import (
    EjecucionReclamada,
    reclamar_ejecucion,
    registrar_ejecucion,
)

from app.infraestructura.persistencia.parametros import (
    ParametroRegistrado,
    listar_parametros,
)

from app.servicios.ejecuciones.comprobar_contrato import (
    comprobar_contrato,
)

from app.servicios.ejecuciones.evaluar_casos import (
    evaluar_casos,
)

from app.servicios.ejecuciones.preparar_escenario import (
    construir_escenario,
)


REINTENTO_CONTRATO_SEGUNDOS = 600

logger = logging.getLogger(__name__)


class ErrorIntegridad(Exception):
    """Indica que un archivo no coincide con su huella."""


class ErrorIncidenteInvalido(Exception):
    """Indica que el contrato del incidente no puede ejecutarse."""

    def __init__(self, motivo: Motivo) -> None:
        """Conserva la causa."""
        super().__init__(motivo.value)
        self.motivo = motivo
        self.id_incidente = 0


@dataclass(frozen=True)
class EjecucionRegistrada:
    """Representa el resultado registrado de una solución."""

    id_solucion: int
    veredicto: Veredicto


@dataclass(frozen=True)
class _DatosIncidente:
    """Registros de un incidente recuperados de PostgreSQL."""

    parametros: list[ParametroRegistrado]
    archivos: list[ArchivoIncidente]
    casos: list[CasoPruebaRegistrado]


class ContratosIncidentes:
    """
    Conserva el resultado de la comprobación de cada contrato.

    Los scripts y casos de un incidente no cambian, por lo que basta
    con comprobarlos una vez por proceso. Los incompatibles se
    vuelven a comprobar periódicamente: sus soluciones continúan
    pendientes y no se rechazan.
    """

    def __init__(self) -> None:
        """Inicia sin contratos comprobados."""
        self._compatibles: set[tuple[int, Escenario]] = set()
        self._excluidos: dict[int, float] = {}

    def excluidos(self) -> list[int]:
        """Incidentes que todavía no deben reclamarse."""
        ahora = time.monotonic()
        self._excluidos = {
            incidente: limite
            for incidente, limite in self._excluidos.items()
            if limite > ahora
        }
        return list(self._excluidos)

    def excluir(self, id_incidente: int) -> None:
        """Aplaza las soluciones de un incidente."""
        self._excluidos[id_incidente] = (
            time.monotonic() + REINTENTO_CONTRATO_SEGUNDOS
        )

    def comprobar(
        self,
        id_incidente: int,
        escenario: Escenario,
        configuracion: ConfiguracionEjecutor,
        cliente: ClienteDocker,
    ) -> None:
        """
        Comprueba un contrato si aún no se conoce.

        Raises:
            ErrorIncidenteInvalido: Si es incompatible.
            ErrorContenedores: Si falla el entorno.
        """
        clave = (id_incidente, escenario)

        if clave in self._compatibles:
            return

        motivo = comprobar_contrato(
            cliente,
            configuracion.EJECUTOR_DIRECTORIO_TEMPORAL,
            escenario,
        )

        if motivo is not None:
            raise ErrorIncidenteInvalido(motivo)

        self._compatibles.add(clave)


def _recuperar_datos(
    conexion: Connection,
    id_incidente: int,
) -> _DatosIncidente:
    """Recupera los registros necesarios para la ejecución."""
    return _DatosIncidente(
        parametros=listar_parametros(conexion, id_incidente),
        archivos=listar_archivos_incidente(conexion, id_incidente),
        casos=listar_casos_prueba(conexion, id_incidente),
    )


def _leer_integro(
    destino: Destino,
    ruta: str,
    sha256: str,
) -> bytes:
    """
    Lee un script del repositorio y comprueba su huella.

    Raises:
        ErrorIntegridad: Si no existe o no coincide.
    """
    try:
        contenido = leer_script(
            destino,
            interpretar_nombre_almacenamiento(ruta),
        )

        if verificar_integridad(contenido, sha256):
            return contenido

    except (OSError, ValueError):
        pass

    raise ErrorIntegridad(
        "El archivo no coincide con su huella registrada."
    )


def _preparar_escenario(datos: _DatosIncidente) -> Escenario:
    """
    Comprueba los registros y recupera los scripts del incidente.

    Raises:
        ErrorIncidenteInvalido: Si el contrato es incompleto o un
            script no es íntegro.
    """
    archivos = {archivo.tipo: archivo for archivo in datos.archivos}

    def leer(tipo: TipoArchivoIncidente) -> bytes:
        return _leer_integro(
            Destino.INCIDENTES,
            archivos[tipo].ruta,
            archivos[tipo].sha256,
        )

    try:
        return construir_escenario(
            ParametrosIncidente(parametros=[
                ParametroEntrada(
                    nombre=parametro.nombre,
                    tipo_dato=parametro.tipo_dato,
                    valor_autorizado=parametro.valor_autorizado,
                    obligatorio=parametro.obligatorio,
                    posicion=parametro.posicion,
                )
                for parametro in datos.parametros
            ]),
            CasosPruebaIncidente(casos=[
                CasoPrueba(
                    argumentos=list(caso.argumentos),
                    comportamiento_esperado=(
                        caso.comportamiento_esperado
                    ),
                    salida_esperada=caso.salida_esperada,
                )
                for caso in datos.casos
            ]),
            leer(TipoArchivoIncidente.INICIALIZACION),
            leer(TipoArchivoIncidente.VERIFICACION_FINAL),
            leer(TipoArchivoIncidente.VERIFICACION_ENTRADA)
            if TipoArchivoIncidente.VERIFICACION_ENTRADA in archivos
            else None,
            [caso.id_caso for caso in datos.casos],
        )

    except ErrorIntegridad:
        raise ErrorIncidenteInvalido(Motivo.INTEGRIDAD) from None

    except (KeyError, ValueError):
        raise ErrorIncidenteInvalido(
            Motivo.INCIDENTE_INVALIDO
        ) from None


def _determinar_veredicto(
    ejecucion: EjecucionReclamada,
    escenario: Escenario,
    configuracion: ConfiguracionEjecutor,
    cliente: ClienteDocker,
) -> Veredicto:
    """
    Evalúa la solución y convierte los fallos propios en ERROR.

    Solo se registra el tipo de los errores: sus mensajes podrían
    contener rutas.
    """
    try:
        solucion = _leer_integro(
            Destino.SOLUCIONES,
            ejecucion.ruta,
            ejecucion.sha256,
        )

        return evaluar_casos(
            cliente,
            configuracion.EJECUTOR_DIRECTORIO_TEMPORAL,
            escenario,
            solucion,
        )

    except ErrorIntegridad:
        motivo = Motivo.INTEGRIDAD

    except Exception as error:
        logger.error(
            "No se pudo ejecutar la solución %d. "
            "Tipo de error: %s",
            ejecucion.id_solucion,
            type(error).__name__,
        )
        motivo = Motivo.INFRAESTRUCTURA

    return Veredicto(ResultadoEjecucion.ERROR, motivo)


def _resultado_auditoria(veredicto: Veredicto) -> Resultado:
    """
    Obtiene el resultado para la bitácora.

    Un rechazo es una evaluación exitosa con un veredicto
    desfavorable.
    """
    if veredicto.resultado is not ResultadoEjecucion.ERROR:
        return Resultado.EXITOSO

    if veredicto.motivo is Motivo.INTEGRIDAD:
        return Resultado.FALLIDO

    return Resultado.ERROR_SERVICIO


def ejecutar_siguiente(
    motor: Engine,
    configuracion: ConfiguracionEjecutor,
    cliente: ClienteDocker,
    contratos: ContratosIncidentes,
) -> EjecucionRegistrada | None:
    """
    Ejecuta la siguiente solución pendiente de cualquier incidente.

    Una sola transacción abarca el reclamo, el resultado y su
    evento. Si el trabajador se interrumpe, se revierte y la
    solución continúa pendiente.

    También continúa pendiente si el contrato del incidente no puede
    ejecutarse: es un defecto del laboratorio y no de la solución.

    Args:
        motor: Motor con las credenciales del trabajador.
        configuracion: Configuración validada del trabajador.
        cliente: Cliente del daemon rootless.
        contratos: Contratos comprobados por el proceso.

    Returns:
        Resultado registrado o None si no hay soluciones.

    Raises:
        ErrorEjecucionPerdida: Si la evaluación cambió.
        ErrorContenedores: Si no pudo comprobarse el contrato.
        SQLAlchemyError: Si falla PostgreSQL.
    """
    while True:
        try:
            return _ejecutar_reclamada(
                motor,
                configuracion,
                cliente,
                contratos,
            )

        except ErrorIncidenteInvalido as error:
            # La transacción se revirtió: continúa pendiente.
            logger.error(
                "Incidente %d no ejecutable. Motivo: %s",
                error.id_incidente,
                error.motivo.value,
            )


def _ejecutar_reclamada(
    motor: Engine,
    configuracion: ConfiguracionEjecutor,
    cliente: ClienteDocker,
    contratos: ContratosIncidentes,
) -> EjecucionRegistrada | None:
    """
    Reclama, evalúa y registra una solución.

    Raises:
        ErrorIncidenteInvalido: Si el contrato no es ejecutable.
    """
    with motor.begin() as conexion:
        ejecucion = reclamar_ejecucion(
            conexion,
            contratos.excluidos(),
        )

        if ejecucion is None:
            return None

        try:
            escenario = _preparar_escenario(
                _recuperar_datos(conexion, ejecucion.id_incidente)
            )
            contratos.comprobar(
                ejecucion.id_incidente,
                escenario,
                configuracion,
                cliente,
            )

        except ErrorIncidenteInvalido as error:
            error.id_incidente = ejecucion.id_incidente
            contratos.excluir(ejecucion.id_incidente)
            raise

        veredicto = _determinar_veredicto(
            ejecucion,
            escenario,
            configuracion,
            cliente,
        )

        registrar_ejecucion(
            conexion,
            ejecucion,
            veredicto.resultado,
        )
        registrar_evento(
            conexion,
            EventoAuditoria(
                accion=Accion.EJECUCION_SOLUCION,
                tipo_recurso=TipoRecurso.EVALUACION,
                resultado=_resultado_auditoria(veredicto),
                id_recurso=ejecucion.id_evaluacion,
            ),
        )

    return EjecucionRegistrada(
        id_solucion=ejecucion.id_solucion,
        veredicto=veredicto,
    )

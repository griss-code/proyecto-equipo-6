"""
Servicio de creación de incidentes del catálogo STRIDE.

Coordina la autorización del auditor, la validación de los
datos del incidente, el almacenamiento de scripts y el
registro de información en PostgreSQL.

Las operaciones de persistencia y el registro del evento
de creación se realizan dentro de una misma transacción.

El almacenamiento físico se realiza mediante el servicio
independiente del repositorio utilizando un socket UNIX.
"""

import logging

from dataclasses import dataclass, field

from sqlalchemy.engine import Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)

from app.core.seguridad.permisos import (
    Permiso,
)

from app.core.ejecuciones.modelos import Motivo

from app.core.validaciones.archivos import (
    validar_script,
)

from app.core.validaciones.incidentes import (
    SolicitudCreacionIncidente,
)

from app.core.validaciones.parametros import (
    ParametrosIncidente,
)

from app.core.validaciones.casos_prueba import (
    CasosPruebaIncidente,
    validar_casos_contrato,
)

from app.infraestructura.almacenamiento.cliente import (
    enviar_script,
)

from app.infraestructura.almacenamiento.repositorio import (
    Destino,
)

from app.infraestructura.persistencia.archivos_incidente import (
    TipoArchivoIncidente,
    registrar_archivo_incidente,
)

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.categorias import (
    obtener_categoria_por_id,
)

from app.infraestructura.persistencia.incidentes import (
    registrar_incidente,
)

from app.infraestructura.persistencia.parametros import (
    registrar_parametros,
)

from app.infraestructura.persistencia.casos_prueba import (
    registrar_casos_prueba,
)

from app.infraestructura.validacion.cliente import (
    solicitar_validacion,
)

from app.servicios.autenticacion.autorizacion import (
    autorizar_operacion,
)


logger = logging.getLogger(__name__)


class ErrorCategoriaInexistente(Exception):
    """La categoría STRIDE solicitada no existe."""


class ErrorScriptsIncidente(Exception):
    """Los scripts incumplen los requisitos del incidente."""


class ErrorContratoIncompatible(Exception):
    """El contrato no puede ejecutarse en el entorno aislado."""

    def __init__(self, motivo: Motivo) -> None:
        """Conserva la causa."""
        super().__init__(motivo.value)
        self.motivo = motivo


@dataclass(frozen=True)
class ArchivoRecibido:
    """
    Representa un archivo recibido desde la capa de API.

    Se excluyen el nombre y el contenido de la representación
    textual para reducir su exposición accidental.
    """

    nombre: str = field(repr=False)
    contenido: bytes = field(repr=False)


@dataclass(frozen=True)
class ScriptsIncidente:
    """Agrupa los scripts necesarios para crear un incidente."""

    inicializacion: ArchivoRecibido
    verificacion_final: ArchivoRecibido
    verificacion_entrada: ArchivoRecibido | None = None


@dataclass(frozen=True)
class IncidenteCreado:
    """Representa el resultado de una creación exitosa."""

    id_incidente: int


def validar_scripts_incidente(
    modo_verificacion: str,
    scripts: ScriptsIncidente,
) -> dict[TipoArchivoIncidente, ArchivoRecibido]:
    """
    Comprueba los scripts requeridos por el incidente.

    Args:
        modo_verificacion: Modo de verificación de entrada.
        scripts: Archivos proporcionados por el auditor.

    Returns:
        Archivos validados asociados a su tipo autorizado.

    Raises:
        ErrorScriptsIncidente: Si faltan archivos, existen
            archivos incompatibles o su contenido es inválido.
    """

    if not isinstance(scripts, ScriptsIncidente):
        raise ErrorScriptsIncidente(
            "La estructura de scripts es inválida."
        )

    if modo_verificacion not in (
        "AUTOMATICO",
        "PERSONALIZADO",
    ):
        raise ErrorScriptsIncidente(
            "El modo de verificación es inválido."
        )

    if not isinstance(
        scripts.inicializacion,
        ArchivoRecibido,
    ):
        raise ErrorScriptsIncidente(
            "El script de inicialización es obligatorio."
        )

    if not isinstance(
        scripts.verificacion_final,
        ArchivoRecibido,
    ):
        raise ErrorScriptsIncidente(
            "El script de verificación final es obligatorio."
        )

    archivos = {
        TipoArchivoIncidente.INICIALIZACION:
            scripts.inicializacion,

        TipoArchivoIncidente.VERIFICACION_FINAL:
            scripts.verificacion_final,
    }

    if modo_verificacion == "PERSONALIZADO":

        if not isinstance(
            scripts.verificacion_entrada,
            ArchivoRecibido,
        ):
            raise ErrorScriptsIncidente(
                "El verificador de entrada es obligatorio "
                "en el modo personalizado."
            )

        archivos[
            TipoArchivoIncidente.VERIFICACION_ENTRADA
        ] = scripts.verificacion_entrada

    elif scripts.verificacion_entrada is not None:

        raise ErrorScriptsIncidente(
            "El modo automático no admite un "
            "verificador de entrada personalizado."
        )

    # Todos los archivos se validan antes de iniciar
    # cualquier operación de almacenamiento.
    for tipo, archivo in archivos.items():

        try:
            validar_script(
                archivo.nombre,
                archivo.contenido,
            )

        except (TypeError, ValueError) as error:
            raise ErrorScriptsIncidente(
                f"Archivo inválido para {tipo.value}."
            ) from error

    return archivos


def crear_incidente(
    motor: Engine,
    token: str | None,
    solicitud: SolicitudCreacionIncidente,
    contrato: ParametrosIncidente,
    pruebas: CasosPruebaIncidente,
    scripts: ScriptsIncidente,
    direccion_ip: str | None = None,
) -> IncidenteCreado:
    """
    Registra un incidente completo en el catálogo STRIDE.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión del usuario.
        solicitud: Información general del incidente.
        contrato: Parámetros de entrada autorizados.
        pruebas: Casos de prueba asociados al incidente.
        scripts: Archivos proporcionados por el auditor.
        direccion_ip: Dirección IP de origen de la solicitud.

    Returns:
        Identificador del incidente registrado.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso.
        ErrorCategoriaInexistente: Si la categoría no existe.
        ErrorScriptsIncidente: Si los archivos son inválidos.
        ErrorContratoIncompatible: Si no puede ejecutarse.
        ErrorValidador: Si no fue posible comprobarlo.
        ErrorRepositorio: Si falla el almacenamiento.
        ValueError: Si los datos incumplen las validaciones.
        SQLAlchemyError: Si falla una operación de persistencia.
    """

    # 1. Comprobar la identidad y los permisos del auditor.
    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.CREAR_INCIDENTE,
        direccion_ip=direccion_ip,
    )

    # 2. Comprobar los modelos recibidos.
    if not isinstance(
        solicitud,
        SolicitudCreacionIncidente,
    ):
        raise ValueError(
            "La solicitud de creación es inválida."
        )

    if not isinstance(contrato, ParametrosIncidente):
        raise ValueError(
            "El contrato de entrada es inválido."
        )

    if not isinstance(pruebas, CasosPruebaIncidente):
        raise ValueError(
            "Los casos de prueba son inválidos."
        )

    # 3. Revalidar los datos antes de persistirlos.
    solicitud = SolicitudCreacionIncidente.model_validate(
        solicitud.model_dump()
    )

    contrato = ParametrosIncidente.model_validate(
        contrato.model_dump()
    )

    pruebas = CasosPruebaIncidente.model_validate(
        pruebas.model_dump()
    )

    # 4. Comprobar la correspondencia entre los casos
    # de prueba y el contrato de parámetros.
    validar_casos_contrato(
        contrato,
        pruebas,
        solicitud.modo_verificacion_entrada,
    )

    if not any(
        caso.comportamiento_esperado == "ACEPTAR"
        and caso.salida_esperada == solicitud.salida_esperada
        for caso in pruebas.casos
    ):
        raise ValueError(
            "La salida esperada del incidente no corresponde "
            "a ningún caso de aceptación."
        )

    # 5. Comprobar todos los scripts antes de almacenarlos.
    archivos = validar_scripts_incidente(
        solicitud.modo_verificacion_entrada,
        scripts,
    )

    # 6. Ejecutar los scripts en el entorno aislado del motor,
    # para no publicar un incidente que no pueda evaluarse.
    motivo = solicitar_validacion(
        contrato,
        pruebas,
        scripts.inicializacion.contenido,
        scripts.verificacion_final.contenido,
        None
        if scripts.verificacion_entrada is None
        else scripts.verificacion_entrada.contenido,
    )

    if motivo is not None:
        raise ErrorContratoIncompatible(motivo)

    # Identificadores de archivos confirmados por el
    # repositorio durante esta operación.
    archivos_almacenados: list[str] = []

    try:

        # 7. Iniciar la transacción de PostgreSQL.
        with motor.begin() as conexion:

            # Comprobar la existencia de la categoría STRIDE.
            categoria = obtener_categoria_por_id(
                conexion,
                solicitud.id_categoria,
            )

            if categoria is None:
                raise ErrorCategoriaInexistente(
                    "La categoría STRIDE no existe."
                )

            # 8. Registrar el incidente utilizando la identidad
            # obtenida desde la sesión autenticada.
            id_incidente = registrar_incidente(
                conexion,
                solicitud,
                usuario.id_usuario,
            )

            # 9. Registrar los parámetros de entrada.
            registrar_parametros(
                conexion,
                id_incidente,
                contrato,
            )

            # 10. Registrar los casos de prueba.
            registrar_casos_prueba(
                conexion,
                id_incidente,
                pruebas,
                solicitud.modo_verificacion_entrada,
            )

            # 11. Almacenar los scripts y registrar sus metadatos.
            for tipo, archivo in archivos.items():

                metadatos = enviar_script(
                    Destino.INCIDENTES,
                    archivo.nombre,
                    archivo.contenido,
                )

                archivos_almacenados.append(
                    metadatos.nombre_almacenamiento
                )

                registrar_archivo_incidente(
                    conexion,
                    id_incidente,
                    tipo,
                    metadatos,
                )

            # 12. Registrar el evento de creación.
            evento = EventoAuditoria(
                accion=Accion.CREACION_INCIDENTE,
                tipo_recurso=TipoRecurso.INCIDENTE,
                resultado=Resultado.EXITOSO,
                id_usuario=usuario.id_usuario,
                id_recurso=id_incidente,
                direccion_ip=direccion_ip,
            )

            registrar_evento(
                conexion,
                evento,
            )

        # La transacción se confirma al finalizar correctamente
        # el bloque motor.begin().

    except Exception:

        # PostgreSQL revierte la transacción ante errores.
        # El repositorio físico mantiene un ciclo independiente.
        if archivos_almacenados:

            logger.warning(
                "Creación de incidente interrumpida. "
                "Archivos pendientes de conciliación: %s",
                ", ".join(archivos_almacenados),
            )

        raise

    # 13. Devolver únicamente la información necesaria.
    return IncidenteCreado(
        id_incidente=id_incidente,
    )
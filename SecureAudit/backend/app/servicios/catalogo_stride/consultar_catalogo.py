"""
Servicio de consulta del catálogo de incidentes STRIDE.

Permite consultar las categorías disponibles, recuperar un
listado paginado de incidentes y obtener la información
necesaria para comprender un incidente determinado.

Las operaciones requieren una sesión válida y el permiso
correspondiente de consulta del catálogo.

Se aplica minimización de datos mediante modelos inmutables
que excluyen información interna del proceso de evaluación.

Las consultas autorizadas se registran en la bitácora
de auditoría de SecureAudit.
"""

from dataclasses import dataclass, replace
from datetime import datetime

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

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.categorias import (
    CategoriaStride,
    listar_categorias,
)

from app.infraestructura.persistencia.incidentes import (
    ID_MAXIMO_BIGINT,
    LIMITE_MAXIMO,
    LIMITE_PREDETERMINADO,
    ResumenIncidente,
    listar_incidentes,
    obtener_incidente_por_id,
)

from app.infraestructura.persistencia.parametros import (
    listar_parametros,
)

from app.infraestructura.persistencia.soluciones import (
    listar_incidentes_solucionados,
)

from app.servicios.autenticacion.autorizacion import (
    autorizar_operacion,
)


class ErrorIncidenteInexistente(Exception):
    """El incidente solicitado no existe en el catálogo."""


@dataclass(frozen=True)
class ParametroVisible:
    """
    Información de un parámetro disponible para el usuario.

    Excluye los identificadores internos de persistencia
    y conserva únicamente los atributos necesarios para
    comprender el contrato de entrada del incidente.
    """

    nombre: str
    tipo_dato: str
    valor_autorizado: str
    obligatorio: bool
    posicion: int


@dataclass(frozen=True)
class DetalleIncidente:
    """
    Información de un incidente disponible para consulta.

    Incluye los parámetros de entrada autorizados y excluye
    la identidad del auditor, las rutas físicas, los scripts
    de verificación y los casos internos de evaluación.
    """

    id_incidente: int
    nombre: str
    descripcion: str
    objetivo_remediacion: str
    salida_esperada: str
    categoria: str
    fecha_creacion: datetime
    parametros: tuple[ParametroVisible, ...]
    solucionado: bool = False


def _validar_paginacion(
    limite: int,
    desplazamiento: int,
) -> None:
    """
    Comprueba los límites de recuperación del catálogo.

    Args:
        limite: Cantidad máxima de registros solicitados.
        desplazamiento: Cantidad de registros que se omitirán.

    Raises:
        ValueError: Si los valores de paginación son inválidos.
    """

    if (
        type(limite) is not int
        or not 1 <= limite <= LIMITE_MAXIMO
    ):
        raise ValueError(
            "El límite de registros es inválido."
        )

    if (
        type(desplazamiento) is not int
        or not 0 <= desplazamiento <= ID_MAXIMO_BIGINT
    ):
        raise ValueError(
            "El desplazamiento es inválido."
        )


def _validar_id_incidente(
    id_incidente: int,
) -> None:
    """
    Comprueba el identificador de un incidente.

    Args:
        id_incidente: Identificador solicitado.

    Raises:
        ValueError: Si el identificador no es un entero
            positivo compatible con BIGINT.
    """

    if (
        type(id_incidente) is not int
        or not 1 <= id_incidente <= ID_MAXIMO_BIGINT
    ):
        raise ValueError(
            "El identificador del incidente es inválido."
        )


def _obtener_parametros_visibles(
    conexion: Connection,
    id_incidente: int,
) -> tuple[ParametroVisible, ...]:
    """
    Recupera los parámetros autorizados para su presentación.

    Conserva el orden de los argumentos establecido por el
    auditor y excluye los identificadores internos.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente consultado.

    Returns:
        Tupla inmutable de parámetros visibles.

    Raises:
        ValueError: Si el identificador es inválido.
        SQLAlchemyError: Si falla la consulta.
    """

    registros = listar_parametros(
        conexion,
        id_incidente,
    )

    return tuple(
        ParametroVisible(
            nombre=registro.nombre,
            tipo_dato=registro.tipo_dato,
            valor_autorizado=registro.valor_autorizado,
            obligatorio=registro.obligatorio,
            posicion=registro.posicion,
        )
        for registro in registros
    )


def _registrar_consulta(
    conexion: Connection,
    id_usuario: int,
    resultado: Resultado,
    direccion_ip: str | None,
    id_incidente: int | None = None,
) -> None:
    """
    Registra una consulta del catálogo en la bitácora.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_usuario: Identificador del usuario autenticado.
        resultado: Resultado de la consulta.
        direccion_ip: Dirección IP de origen.
        id_incidente: Identificador del incidente consultado.

    Raises:
        SQLAlchemyError: Si falla el registro del evento.
        ValidationError: Si el evento contiene datos inválidos.
    """

    evento = EventoAuditoria(
        accion=Accion.CONSULTA_CATALOGO,
        tipo_recurso=TipoRecurso.INCIDENTE,
        resultado=resultado,
        id_usuario=id_usuario,
        id_recurso=id_incidente,
        direccion_ip=direccion_ip,
    )

    registrar_evento(
        conexion,
        evento,
    )


def consultar_categorias(
    motor: Engine,
    token: str | None,
    direccion_ip: str | None = None,
) -> list[CategoriaStride]:
    """
    Recupera las categorías STRIDE disponibles.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión.
        direccion_ip: Dirección IP de origen.

    Returns:
        Lista de categorías STRIDE registradas.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """

    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.CONSULTAR_CATALOGO,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:

        categorias = listar_categorias(
            conexion,
        )

        _registrar_consulta(
            conexion=conexion,
            id_usuario=usuario.id_usuario,
            resultado=Resultado.EXITOSO,
            direccion_ip=direccion_ip,
        )

    return categorias


def consultar_catalogo(
    motor: Engine,
    token: str | None,
    limite: int = LIMITE_PREDETERMINADO,
    desplazamiento: int = 0,
    direccion_ip: str | None = None,
) -> list[ResumenIncidente]:
    """
    Recupera una página del catálogo de incidentes STRIDE.

    Cada incidente indica si el usuario autenticado ya lo
    solucionó.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión.
        limite: Cantidad máxima de incidentes solicitados.
        desplazamiento: Cantidad de registros que se omitirán.
        direccion_ip: Dirección IP de origen.

    Returns:
        Lista de incidentes resumidos o una lista vacía.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso.
        ValueError: Si la paginación es inválida.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """

    _validar_paginacion(
        limite,
        desplazamiento,
    )

    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.CONSULTAR_CATALOGO,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:

        incidentes = listar_incidentes(
            conexion,
            limite=limite,
            desplazamiento=desplazamiento,
        )

        solucionados = listar_incidentes_solucionados(
            conexion,
            usuario.id_usuario,
        )

        _registrar_consulta(
            conexion=conexion,
            id_usuario=usuario.id_usuario,
            resultado=Resultado.EXITOSO,
            direccion_ip=direccion_ip,
        )

    return [
        replace(
            incidente,
            solucionado=incidente.id_incidente in solucionados,
        )
        for incidente in incidentes
    ]


def consultar_incidente(
    motor: Engine,
    token: str | None,
    id_incidente: int,
    direccion_ip: str | None = None,
) -> DetalleIncidente:
    """
    Recupera el detalle de un incidente y sus parámetros.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión.
        id_incidente: Identificador del incidente solicitado.
        direccion_ip: Dirección IP de origen.

    Returns:
        Información autorizada del incidente y sus parámetros.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario carece del permiso.
        ErrorIncidenteInexistente: Si el incidente no existe.
        ValueError: Si el identificador es inválido.
        SQLAlchemyError: Si falla la consulta o la auditoría.
    """

    _validar_id_incidente(
        id_incidente,
    )

    usuario = autorizar_operacion(
        motor,
        token,
        Permiso.CONSULTAR_CATALOGO,
        id_recurso=id_incidente,
        direccion_ip=direccion_ip,
    )

    with motor.begin() as conexion:

        incidente = obtener_incidente_por_id(
            conexion,
            id_incidente,
        )

        detalle = None

        if incidente is not None:

            parametros = _obtener_parametros_visibles(
                conexion,
                id_incidente,
            )

            detalle = DetalleIncidente(
                id_incidente=incidente.id_incidente,
                nombre=incidente.nombre,
                descripcion=incidente.descripcion,
                objetivo_remediacion=(
                    incidente.objetivo_remediacion
                ),
                salida_esperada=incidente.salida_esperada,
                categoria=incidente.categoria,
                fecha_creacion=incidente.fecha_creacion,
                parametros=parametros,
                solucionado=(
                    id_incidente
                    in listar_incidentes_solucionados(
                        conexion,
                        usuario.id_usuario,
                    )
                ),
            )

        resultado = (
            Resultado.EXITOSO
            if detalle is not None
            else Resultado.FALLIDO
        )

        _registrar_consulta(
            conexion=conexion,
            id_usuario=usuario.id_usuario,
            resultado=resultado,
            direccion_ip=direccion_ip,
            id_incidente=id_incidente,
        )

    # La excepción se genera después de finalizar la
    # transacción para conservar el evento de auditoría.
    if detalle is None:
        raise ErrorIncidenteInexistente(
            "El incidente solicitado no existe."
        )

    return detalle
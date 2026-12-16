"""
Módulo de persistencia de incidentes STRIDE de SecureAudit.

Permite registrar y consultar incidentes de seguridad mediante
consultas parametrizadas con SQLAlchemy.

La información recuperada se representa mediante objetos
inmutables para evitar modificaciones accidentales durante
su procesamiento.

El control de las transacciones corresponde a la capa de
servicios, permitiendo coordinar el registro del incidente
con sus parámetros, archivos, casos de prueba y auditoría.

Este componente no proporciona operaciones de modificación
ni eliminación de incidentes, de acuerdo con los privilegios
establecidos para la cuenta de aplicación en PostgreSQL.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.validaciones.incidentes import (
    SolicitudCreacionIncidente,
)


# Valor máximo positivo del tipo BIGINT de PostgreSQL.
ID_MAXIMO_BIGINT = 9223372036854775807

# Límites para la consulta paginada del catálogo.
LIMITE_PREDETERMINADO = 50
LIMITE_MAXIMO = 100


@dataclass(frozen=True)
class Incidente:
    """
    Representa la información de un incidente STRIDE registrado.

    Incluye los datos descriptivos del incidente, su categoría,
    el modo de verificación y la identidad del auditor responsable.
    """

    id_incidente: int
    nombre: str
    descripcion: str
    objetivo_remediacion: str
    salida_esperada: str
    modo_verificacion_entrada: str
    fecha_creacion: datetime
    id_auditor: int
    id_categoria: int
    categoria: str


@dataclass(frozen=True)
class ResumenIncidente:
    """
    Representa la información resumida de un incidente.

    Contiene los datos necesarios para presentar el catálogo
    sin recuperar información adicional de evaluación.
    """

    id_incidente: int
    nombre: str
    descripcion: str
    categoria: str
    fecha_creacion: datetime

    # Depende del usuario que consulta: lo establece el servicio.
    solucionado: bool = False


def _validar_identificador(identificador: int) -> None:
    """
    Comprueba que un identificador sea un entero positivo
    compatible con el tipo BIGINT de PostgreSQL.

    Args:
        identificador: Identificador que se desea comprobar.

    Raises:
        ValueError: Si el identificador es inválido.
    """
    if (
        type(identificador) is not int
        or not 1 <= identificador <= ID_MAXIMO_BIGINT
    ):
        raise ValueError(
            "El identificador proporcionado es inválido."
        )


def registrar_incidente(
    conexion: Connection,
    solicitud: SolicitudCreacionIncidente,
    id_auditor: int,
) -> int:
    """
    Registra un incidente dentro del catálogo STRIDE.

    El identificador del auditor debe obtenerse de la identidad
    autenticada y autorizada por la capa de servicios.

    La fecha de creación se genera mediante PostgreSQL
    para impedir que sea determinada por el solicitante.

    Args:
        conexion: Conexión activa con PostgreSQL.
        solicitud: Datos previamente validados del incidente.
        id_auditor: Identificador del auditor autorizado.

    Returns:
        Identificador del incidente registrado.

    Raises:
        ValueError: Si el identificador del auditor es inválido.
        TypeError: Si la solicitud no corresponde al modelo esperado.
        SQLAlchemyError: Si ocurre un error durante la inserción.
    """
    _validar_identificador(id_auditor)

    if not isinstance(
        solicitud,
        SolicitudCreacionIncidente,
    ):
        raise TypeError(
            "La solicitud de creación de incidente es inválida."
        )

    consulta = text("""
        INSERT INTO public.incidente (
            nombre,
            descripcion,
            objetivo_remediacion,
            salida_esperada,
            modo_verificacion_entrada,
            fecha_creacion,
            id_auditor,
            id_categoria
        )
        VALUES (
            :nombre,
            :descripcion,
            :objetivo_remediacion,
            :salida_esperada,
            :modo_verificacion_entrada,
            CURRENT_TIMESTAMP,
            :id_auditor,
            :id_categoria
        )
        RETURNING id_incidente
    """)

    parametros = {
        "nombre": solicitud.nombre,
        "descripcion": solicitud.descripcion,
        "objetivo_remediacion": (
            solicitud.objetivo_remediacion
        ),
        "salida_esperada": solicitud.salida_esperada,
        "modo_verificacion_entrada": (
            solicitud.modo_verificacion_entrada
        ),
        "id_auditor": id_auditor,
        "id_categoria": solicitud.id_categoria,
    }

    resultado = conexion.execute(
        consulta,
        parametros,
    )

    return resultado.scalar_one()


def obtener_incidente_por_id(
    conexion: Connection,
    id_incidente: int,
) -> Incidente | None:
    """
    Recupera la información de un incidente y su categoría.

    Args:
        conexion: Conexión activa con PostgreSQL.
        id_incidente: Identificador del incidente solicitado.

    Returns:
        Información del incidente encontrado o None cuando
        el registro no existe.

    Raises:
        ValueError: Si el identificador es inválido.
        SQLAlchemyError: Si ocurre un error durante la consulta.
    """
    _validar_identificador(id_incidente)

    consulta = text("""
        SELECT
            i.id_incidente,
            i.nombre,
            i.descripcion,
            i.objetivo_remediacion,
            i.salida_esperada,
            i.modo_verificacion_entrada,
            i.fecha_creacion,
            i.id_auditor,
            i.id_categoria,
            c.nombre AS categoria
        FROM public.incidente AS i
        INNER JOIN public.categoria_stride AS c
            ON i.id_categoria = c.id_categoria
        WHERE i.id_incidente = :id_incidente
    """)

    resultado = conexion.execute(
        consulta,
        {"id_incidente": id_incidente},
    )

    registro = resultado.mappings().one_or_none()

    if registro is None:
        return None

    return Incidente(**registro)


def listar_incidentes(
    conexion: Connection,
    limite: int = LIMITE_PREDETERMINADO,
    desplazamiento: int = 0,
) -> list[ResumenIncidente]:
    """
    Recupera una página del catálogo de incidentes STRIDE.

    Los resultados se ordenan por fecha de creación descendente
    y por identificador para mantener un orden determinista.

    Se limita la cantidad de registros recuperados en cada
    consulta para controlar el consumo de recursos.

    Args:
        conexion: Conexión activa con PostgreSQL.
        limite: Cantidad máxima de registros que se recuperarán.
        desplazamiento: Cantidad de registros que se omitirán.

    Returns:
        Lista de incidentes resumidos o una lista vacía
        cuando no existen registros disponibles.

    Raises:
        ValueError: Si los parámetros de paginación son inválidos.
        SQLAlchemyError: Si ocurre un error durante la consulta.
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

    consulta = text("""
        SELECT
            i.id_incidente,
            i.nombre,
            i.descripcion,
            c.nombre AS categoria,
            i.fecha_creacion
        FROM public.incidente AS i
        INNER JOIN public.categoria_stride AS c
            ON i.id_categoria = c.id_categoria
        ORDER BY
            i.fecha_creacion DESC,
            i.id_incidente DESC
        LIMIT :limite
        OFFSET :desplazamiento
    """)

    resultado = conexion.execute(
        consulta,
        {
            "limite": limite,
            "desplazamiento": desplazamiento,
        },
    )

    registros = resultado.mappings().all()

    return [
        ResumenIncidente(**registro)
        for registro in registros
    ]
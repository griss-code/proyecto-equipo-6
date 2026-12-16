"""
Autorización anticipada de operaciones de SecureAudit.

Comprueba la identidad y los permisos antes de recibir
formularios multipart, archivos o solicitudes que puedan
consumir recursos adicionales.

La preautorización no renueva directamente el plazo de
actividad de la sesión. La autorización definitiva permanece
en cada servicio de negocio.
"""

from sqlalchemy.engine import Engine

from app.core.seguridad.permisos import (
    Permiso,
    tiene_permiso,
)

from app.servicios.autenticacion.autorizacion import (
    ErrorSesionInvalida,
    ErrorAccesoDenegado,
    obtener_identidad,
    registrar_acceso_denegado,
)


def _preautorizar(
    motor: Engine,
    token: str | None,
    permiso: Permiso,
    direccion_ip: str | None = None,
) -> None:
    """
    Ejecuta la comprobación anticipada de un permiso.

    Args:
        motor: Motor de conexión con PostgreSQL.
        token: Identificador de la sesión recibida.
        permiso: Operación que se desea ejecutar.
        direccion_ip: Dirección IP de origen.

    Raises:
        TypeError: Si el permiso es inválido.
        ErrorSesionInvalida: Si la sesión no está vigente.
        ErrorAccesoDenegado: Si el rol carece del permiso.
        SQLAlchemyError: Si falla PostgreSQL.
    """

    if not isinstance(permiso, Permiso):
        raise TypeError(
            "El permiso de preautorización es inválido."
        )

    try:
        usuario = obtener_identidad(
            motor,
            token,
        )

    except ErrorSesionInvalida:
        registrar_acceso_denegado(
            motor=motor,
            permiso=permiso,
            direccion_ip=direccion_ip,
        )

        raise

    if not tiene_permiso(
        usuario.rol,
        permiso,
    ):
        registrar_acceso_denegado(
            motor=motor,
            permiso=permiso,
            id_usuario=usuario.id_usuario,
            direccion_ip=direccion_ip,
        )

        raise ErrorAccesoDenegado(
            "No tiene autorización para realizar esta operación."
        )


def preautorizar_creacion_incidente(
    motor: Engine,
    token: str | None,
    direccion_ip: str | None = None,
) -> None:
    """
    Comprueba el permiso de creación de incidentes antes
    de recibir los campos y archivos multipart.
    """

    _preautorizar(
        motor=motor,
        token=token,
        permiso=Permiso.CREAR_INCIDENTE,
        direccion_ip=direccion_ip,
    )


def preautorizar_envio_solucion(
    motor: Engine,
    token: str | None,
    direccion_ip: str | None = None,
) -> None:
    """
    Comprueba el permiso de envío de soluciones antes
    de recibir el archivo proporcionado por el analista.
    """

    _preautorizar(
        motor=motor,
        token=token,
        permiso=Permiso.ENVIAR_SOLUCION,
        direccion_ip=direccion_ip,
    )
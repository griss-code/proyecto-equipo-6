"""
Servicio de autenticación de usuarios de SecureAudit.

Coordina los bloqueos temporales, la verificación del CAPTCHA, la
comprobación de las credenciales y el registro de los intentos de inicio de sesión.

Se utiliza un hash auxiliar para reducir las diferencias de
tiempo que podrían facilitar la enumeración de usuarios.

Los intentos de autenticación se registran mediante transacciones
independientes para conservar evidencia de los accesos exitosos
y fallidos sin almacenar contraseñas ni tokens CAPTCHA.
"""

from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address
from secrets import token_urlsafe

from pydantic import SecretStr
from sqlalchemy.engine import Connection, Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
)
from app.core.seguridad.contrasenas import (
    generar_hash,
    verificar_contrasena,
)
from app.core.validaciones.autenticacion import (
    SolicitudAutenticacion,
)
from app.infraestructura.captcha.cloudflare import (
    ErrorServicioCaptcha,
    verificar_captcha,
)
from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)
from app.infraestructura.persistencia.usuarios import (
    obtener_usuario_por_nombre,
)
from app.servicios.autenticacion.proteccion import (
    ErrorAccesoBloqueado,
    Origen,
    cancelar_intento,
    comprobar_bloqueos,
    confirmar_acceso,
    confirmar_fallo,
    contar_fallo_captcha,
    reservar_intento,
)


class ErrorCaptchaInvalido(Exception):
    """Indica que Cloudflare rechazó el token del CAPTCHA."""


_HASH_AUXILIAR = generar_hash(token_urlsafe(32))


@dataclass(frozen=True)
class UsuarioAutenticado:
    """
    Representa la identidad de un usuario autenticado.

    Contiene únicamente los datos necesarios para identificar
    al usuario y determinar su rol dentro del sistema.
    """

    id_usuario: int
    nombre: str
    nombre_usuario: str
    rol: str


def verificar_credenciales(
    motor: Engine,
    nombre_usuario: str,
    contrasena: SecretStr,
) -> UsuarioAutenticado | None:
    """
    Comprueba las credenciales de un usuario registrado.

    Args:
        motor: Motor de conexión con PostgreSQL.
        nombre_usuario: Nombre de usuario previamente validado.
        contrasena: Contraseña proporcionada por el usuario.

    Returns:
        Identidad del usuario si las credenciales son correctas.
        None si el usuario no existe o la contraseña es incorrecta.

    Raises:
        SQLAlchemyError: Si ocurre un error de acceso a los datos.
    """
    with motor.connect() as conexion:
        usuario = obtener_usuario_por_nombre(
            conexion,
            nombre_usuario,
        )

    hash_guardado = (
        usuario.hash_contrasena
        if usuario is not None
        else _HASH_AUXILIAR
    )

    contrasena_valida = verificar_contrasena(
        contrasena.get_secret_value(),
        hash_guardado,
    )

    if usuario is None or not contrasena_valida:
        return None

    return UsuarioAutenticado(
        id_usuario=usuario.id_usuario,
        nombre=usuario.nombre,
        nombre_usuario=usuario.nombre_usuario,
        rol=usuario.rol,
    )


def registrar_intento(
    conexion: Connection,
    resultado: Resultado,
    direccion_ip: IPv4Address | IPv6Address | None,
    id_usuario: int | None = None,
) -> None:
    """
    Registra el resultado de un intento de inicio de sesión.

    Args:
        conexion: Conexión con una transacción activa.
        resultado: Resultado del intento de autenticación.
        direccion_ip: Dirección IP de origen de la solicitud.
        id_usuario: Identificador del usuario autenticado,
            cuando corresponda.

    Raises:
        SQLAlchemyError: Si ocurre un error al almacenar el evento.
        ValidationError: Si los datos del evento son inválidos.
    """
    registrar_evento(conexion, EventoAuditoria(
        accion=Accion.INICIO_SESION,
        tipo_recurso=TipoRecurso.AUTENTICACION,
        resultado=resultado,
        direccion_ip=direccion_ip,
        id_usuario=id_usuario,
    ))


def _comprobar_captcha(
    motor: Engine,
    solicitud: SolicitudAutenticacion,
    origen: Origen,
) -> None:
    """
    Verifica el CAPTCHA y limita los rechazos por dirección.

    Un fallo del servicio de Cloudflare no cuenta como intento.

    Raises:
        ErrorCaptchaInvalido: Si el token fue rechazado.
        ErrorAccesoBloqueado: Si el rechazo activó un bloqueo.
        ErrorServicioCaptcha: Si falla el servicio de verificación.
    """
    try:
        valido = verificar_captcha(
            solicitud.token_captcha.get_secret_value()
        )

    except ErrorServicioCaptcha:
        with motor.begin() as conexion:
            registrar_intento(
                conexion,
                Resultado.ERROR_SERVICIO,
                origen.direccion_ip,
            )
        raise

    if valido:
        return

    reserva = contar_fallo_captcha(motor, origen)

    with motor.begin() as conexion:
        registrar_intento(
            conexion,
            Resultado.CAPTCHA_INVALIDO,
            origen.direccion_ip,
        )
        confirmar_fallo(conexion, origen, reserva)

    if reserva.segundos:
        raise ErrorAccesoBloqueado(reserva.segundos)

    raise ErrorCaptchaInvalido("El CAPTCHA fue rechazado.")


def autenticar_usuario(
    motor: Engine,
    solicitud: SolicitudAutenticacion,
    direccion_ip: IPv4Address | IPv6Address | None,
) -> UsuarioAutenticado | None:
    """
    Coordina el proceso de autenticación de un usuario.

    Args:
        motor: Motor de conexión con PostgreSQL.
        solicitud: Datos de autenticación previamente validados.
        direccion_ip: Dirección IP de origen de la solicitud.

    Returns:
        Identidad del usuario si la autenticación es exitosa.
        None si las credenciales son incorrectas.

    Raises:
        ErrorAccesoBloqueado: Si existe un bloqueo o este intento
            lo activó.
        ErrorCaptchaInvalido: Si el CAPTCHA fue rechazado.
        ErrorServicioCaptcha: Si falla el servicio de verificación.
        SQLAlchemyError: Si falla el acceso a la base de datos
            o el registro del evento de auditoría.
    """
    origen = Origen(solicitud.nombre_usuario, direccion_ip)

    comprobar_bloqueos(motor, origen)
    _comprobar_captcha(motor, solicitud, origen)

    reserva = reservar_intento(motor, origen)

    try:
        usuario = verificar_credenciales(
            motor,
            solicitud.nombre_usuario,
            solicitud.contrasena,
        )

    except Exception:
        cancelar_intento(motor, origen, reserva)
        raise

    with motor.begin() as conexion:
        if usuario is None:
            registrar_intento(
                conexion,
                Resultado.CREDENCIALES_INVALIDAS,
                direccion_ip,
            )
            confirmar_fallo(conexion, origen, reserva)

        else:
            confirmar_acceso(conexion, origen, reserva)
            registrar_intento(
                conexion,
                Resultado.EXITOSO,
                direccion_ip,
                usuario.id_usuario,
            )

    if usuario is None and reserva.segundos:
        raise ErrorAccesoBloqueado(reserva.segundos)

    return usuario

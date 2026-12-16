"""
Protección del inicio de sesión contra ataques de fuerza bruta.

Cada intento se cuenta como fallido antes de comprobar la contraseña
y se descuenta si resulta correcto. De este modo, las solicitudes
simultáneas no pueden superar el límite mientras se verifican.

Las cuentas inexistentes se tratan igual que las registradas para no
revelar cuáles existen.
"""

from dataclasses import dataclass
from datetime import datetime
from ipaddress import IPv4Address, IPv6Address

from sqlalchemy.engine import Connection, Engine

from app.core.auditoria.eventos import (
    Accion,
    EventoAuditoria,
    Resultado,
    TipoRecurso,
    obtener_fecha_actual,
)

from app.core.seguridad.bloqueos import (
    Ambito,
    calcular_clave,
    normalizar_direccion,
)

from app.infraestructura.persistencia.bitacora import (
    registrar_evento,
)

from app.infraestructura.persistencia.control_acceso import (
    bloquear_contador,
    consultar_contador,
    descontar_fallo,
    eliminar_contador,
    eliminar_expirados,
    guardar_contador,
    marcar_rechazo,
)


class ErrorAccesoBloqueado(Exception):
    """
    Indica que el inicio de sesión está bloqueado temporalmente.

    No identifica si el bloqueo corresponde a la cuenta o a la
    dirección IP.
    """

    def __init__(self, segundos: int) -> None:
        """Conserva la espera pendiente en segundos."""
        super().__init__("Inicio de sesión bloqueado temporalmente.")
        self.segundos = segundos


@dataclass(frozen=True)
class Origen:
    """Cuenta y dirección que participan en un intento."""

    nombre_usuario: str
    direccion_ip: IPv4Address | IPv6Address | None

    def clave(self, ambito: Ambito) -> str:
        """Obtiene la huella de un contador."""
        return calcular_clave(
            ambito,
            self.nombre_usuario
            if ambito is Ambito.CUENTA
            else normalizar_direccion(self.direccion_ip),
        )


@dataclass(frozen=True)
class Reserva:
    """Bloqueos activados por un intento todavía sin resolver."""

    bloqueos: dict[Ambito, datetime | None]
    segundos: int


def _auditar(
    conexion: Connection,
    origen: Origen,
    resultado: Resultado,
) -> None:
    """Registra un evento sin el nombre de usuario recibido."""
    registrar_evento(conexion, EventoAuditoria(
        accion=Accion.INICIO_SESION,
        tipo_recurso=TipoRecurso.AUTENTICACION,
        resultado=resultado,
        direccion_ip=origen.direccion_ip,
    ))


def _rechazar_si_bloqueado(
    motor: Engine,
    origen: Origen,
    ambitos: tuple[Ambito, ...],
) -> None:
    """
    Rechaza la solicitud si existe un bloqueo vigente.

    No modifica los fallos ni la duración del bloqueo.

    Raises:
        ErrorAccesoBloqueado: Si algún contador está bloqueado.
    """
    ahora = obtener_fecha_actual()
    segundos = 0

    with motor.begin() as conexion:
        for ambito in ambitos:
            clave = origen.clave(ambito)
            contador = consultar_contador(conexion, ambito, clave)
            restante = (
                contador.segundos_restantes(ahora) if contador else 0
            )

            if restante:
                segundos = max(segundos, restante)

                if marcar_rechazo(conexion, ambito, clave, ahora):
                    _auditar(
                        conexion,
                        origen,
                        Resultado.INTENTO_BLOQUEADO,
                    )

    if segundos:
        raise ErrorAccesoBloqueado(segundos)


def comprobar_bloqueos(motor: Engine, origen: Origen) -> None:
    """
    Comprueba los bloqueos antes de verificar el CAPTCHA.

    Raises:
        ErrorAccesoBloqueado: Si la cuenta o la dirección están
            bloqueadas.
        SQLAlchemyError: Si falla PostgreSQL.
    """
    _rechazar_si_bloqueado(motor, origen, tuple(Ambito))


def _contar(
    motor: Engine,
    origen: Origen,
    ambitos: tuple[Ambito, ...],
) -> Reserva:
    """
    Suma un fallo a cada contador en una sola transacción.

    Raises:
        ErrorAccesoBloqueado: Si otro intento activó un bloqueo
            entretanto. En ese caso no se suma ningún fallo.
    """
    ahora = obtener_fecha_actual()
    bloqueos: dict[Ambito, datetime | None] = {}
    segundos = 0

    # Por separado: no retiene filas mientras espera a otro intento.
    with motor.begin() as conexion:
        eliminar_expirados(conexion, ahora)

    with motor.begin() as conexion:
        contadores = {
            ambito: bloquear_contador(
                conexion,
                ambito,
                origen.clave(ambito),
                ahora,
            )
            for ambito in ambitos
        }
        espera = max(
            contador.segundos_restantes(ahora)
            for contador in contadores.values()
        )

        if espera:
            # La excepción revierte la transacción completa.
            raise ErrorAccesoBloqueado(espera)

        for ambito, contador in contadores.items():
            nuevo = contador.sumar_fallo(ambito, ahora)
            guardar_contador(
                conexion,
                ambito,
                origen.clave(ambito),
                nuevo,
            )
            bloqueos[ambito] = nuevo.bloqueado_hasta
            segundos = max(segundos, nuevo.segundos_restantes(ahora))

    return Reserva(bloqueos, segundos)


def reservar_intento(motor: Engine, origen: Origen) -> Reserva:
    """
    Cuenta el intento antes de comprobar las credenciales.

    Raises:
        ErrorAccesoBloqueado: Si ya no se admiten intentos.
        SQLAlchemyError: Si falla PostgreSQL.
    """
    return _contar(motor, origen, (Ambito.CUENTA, Ambito.IP))


def confirmar_fallo(
    conexion: Connection,
    origen: Origen,
    reserva: Reserva,
) -> None:
    """Registra en la bitácora los bloqueos que activó un fallo."""
    for bloqueo in reserva.bloqueos.values():
        if bloqueo is not None:
            _auditar(conexion, origen, Resultado.BLOQUEO_ACTIVADO)


def confirmar_acceso(
    conexion: Connection,
    origen: Origen,
    reserva: Reserva,
) -> None:
    """
    Reinicia la cuenta después de una autenticación exitosa.

    En la dirección solo se descuenta este intento: de otro modo,
    quien tuviera una cuenta válida podría reiniciar su límite y
    seguir probando contraseñas ajenas.
    """
    eliminar_contador(
        conexion,
        Ambito.CUENTA,
        origen.clave(Ambito.CUENTA),
    )
    descontar_fallo(
        conexion,
        Ambito.IP,
        origen.clave(Ambito.IP),
        reserva.bloqueos[Ambito.IP],
    )


def cancelar_intento(
    motor: Engine,
    origen: Origen,
    reserva: Reserva,
) -> None:
    """Descuenta un intento que no pudo comprobarse."""
    with motor.begin() as conexion:
        for ambito, bloqueo in reserva.bloqueos.items():
            descontar_fallo(
                conexion,
                ambito,
                origen.clave(ambito),
                bloqueo,
            )


def contar_fallo_captcha(motor: Engine, origen: Origen) -> Reserva:
    """
    Limita los CAPTCHA rechazados por dirección.

    No afecta a la cuenta: de lo contrario, cualquiera podría
    bloquearla sin resolver la verificación.
    """
    return _contar(motor, origen, (Ambito.CAPTCHA,))

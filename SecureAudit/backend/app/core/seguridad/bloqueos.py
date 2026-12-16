"""
Política de bloqueo progresivo del inicio de sesión.

Define los límites de intentos fallidos por cuenta y por dirección
IP. No accede a PostgreSQL ni consulta el reloj: recibe la hora para
que los tiempos puedan comprobarse sin esperas.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256
from ipaddress import IPv4Address, IPv6Address, IPv6Network
from math import ceil


# Duración del primer bloqueo y de los siguientes. La última se
# repite: ningún bloqueo es permanente.
DURACIONES = tuple(
    timedelta(minutes=minutos) for minutos in (1, 5, 15, 30, 60)
)

INACTIVIDAD = timedelta(hours=24)

# Un cliente IPv6 suele disponer de un bloque /64 completo.
PREFIJO_IPV6 = 64


class Ambito(StrEnum):
    """Elementos cuyos intentos se cuentan por separado."""

    CUENTA = "CUENTA"
    IP = "IP"
    CAPTCHA = "CAPTCHA"


# Fallos que componen cada grupo. Los límites por dirección son
# mayores porque varias personas pueden compartir una misma IP.
FALLOS_POR_GRUPO = {
    Ambito.CUENTA: 3,
    Ambito.IP: 15,
    Ambito.CAPTCHA: 10,
}


@dataclass(frozen=True)
class Contador:
    """Intentos fallidos acumulados por una cuenta o dirección."""

    fallos: int
    ultimo_fallo: datetime
    bloqueado_hasta: datetime | None = None

    def segundos_restantes(self, ahora: datetime) -> int:
        """Calcula la espera pendiente, redondeada hacia arriba."""
        if self.bloqueado_hasta is None:
            return 0

        restante = (self.bloqueado_hasta - ahora).total_seconds()

        return max(0, ceil(restante))

    def sumar_fallo(self, ambito: Ambito, ahora: datetime) -> "Contador":
        """
        Agrega un fallo y activa el bloqueo al completar un grupo.

        El contador vuelve a empezar después de 24 horas sin fallos
        ni bloqueos activos. El fin de un bloqueo no lo reinicia.
        """
        actividad = max(
            self.ultimo_fallo,
            self.bloqueado_hasta or self.ultimo_fallo,
        )
        previos = 0 if ahora - actividad >= INACTIVIDAD else self.fallos
        fallos = previos + 1
        grupos, sobrantes = divmod(fallos, FALLOS_POR_GRUPO[ambito])

        if sobrantes:
            return Contador(fallos, ahora)

        duracion = DURACIONES[min(grupos, len(DURACIONES)) - 1]

        return Contador(fallos, ahora, ahora + duracion)


def calcular_clave(ambito: Ambito, valor: str) -> str:
    """
    Calcula la huella que identifica a una cuenta o dirección.

    Evita conservar los nombres escritos en el formulario, que
    podrían contener por error una contraseña.
    """
    return sha256(f"{ambito.value}:{valor}".encode("utf-8")).hexdigest()


def normalizar_direccion(
    direccion: IPv4Address | IPv6Address | None,
) -> str:
    """
    Obtiene la dirección o la red que se utiliza para el límite.

    Las solicitudes sin dirección comparten un mismo contador para
    que no queden exentas.
    """
    if direccion is None:
        return "desconocida"

    if isinstance(direccion, IPv6Address):
        if direccion.ipv4_mapped is not None:
            return str(direccion.ipv4_mapped)

        return str(IPv6Network(
            (int(direccion), PREFIJO_IPV6),
            strict=False,
        ))

    return str(direccion)

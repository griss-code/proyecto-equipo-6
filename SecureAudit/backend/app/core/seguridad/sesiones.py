"""
Gestión de sesiones de los usuarios de SecureAudit.

Administra la creación, consulta, expiración y revocación
de las sesiones en la memoria del servidor.

Se generan identificadores aleatorios mediante secrets y se
almacena únicamente su huella SHA-256. Se utiliza un reloj
monotónico para controlar la duración de las sesiones y un
mecanismo de bloqueo para evitar conflictos entre solicitudes
concurrentes.
"""

from dataclasses import dataclass
from hashlib import sha256
from secrets import token_urlsafe
from threading import Lock
from time import monotonic


LONGITUD_TOKEN_BYTES = 32
INACTIVIDAD_SEGUNDOS = 15 * 60
DURACION_MAXIMA_SEGUNDOS = 2 * 60 * 60


@dataclass(frozen=True)
class Sesion:
    """Información necesaria para controlar una sesión activa."""

    id_usuario: int
    inicio: float
    ultima_actividad: float

    def esta_vencida(self, ahora: float) -> bool:
        """
        Comprueba si se alcanzó algún límite de tiempo.

        Args:
            ahora: Tiempo actual del reloj monotónico.

        Returns:
            True si la sesión ha expirado.
            False si continúa vigente.
        """
        inactividad = ahora - self.ultima_actividad
        duracion = ahora - self.inicio

        return (
            inactividad >= INACTIVIDAD_SEGUNDOS
            or duracion >= DURACION_MAXIMA_SEGUNDOS
        )


def _calcular_huella(token: str) -> str:
    """Calcula la huella SHA-256 del identificador de sesión."""
    return sha256(token.encode("utf-8")).hexdigest()


class GestorSesiones:
    """Administra las sesiones activas dentro del servidor."""

    def __init__(self) -> None:
        """Inicializa el almacenamiento y el bloqueo de concurrencia."""
        self._sesiones: dict[str, Sesion] = {}
        self._bloqueo = Lock()

    def crear_sesion(
        self,
        id_usuario: int,
        token_anterior: str | None = None,
    ) -> str:
        """
        Crea una sesión para un usuario autenticado.

        Args:
            id_usuario: Identificador del usuario autenticado.
            token_anterior: Identificador de la sesión anterior,
                cuando exista.

        Returns:
            Identificador aleatorio de la nueva sesión.

        Raises:
            ValueError: Si el identificador del usuario es inválido.
        """
        if type(id_usuario) is not int or id_usuario <= 0:
            raise ValueError(
                "El identificador del usuario debe ser un entero positivo."
            )

        token = token_urlsafe(LONGITUD_TOKEN_BYTES)
        huella = _calcular_huella(token)

        with self._bloqueo:
            ahora = monotonic()

            self._eliminar_vencidas(ahora)

            if token_anterior:
                huella_anterior = _calcular_huella(token_anterior)
                self._sesiones.pop(huella_anterior, None)

            self._sesiones[huella] = Sesion(
                id_usuario=id_usuario,
                inicio=ahora,
                ultima_actividad=ahora,
            )

        return token

    def consultar_sesion(
        self,
        token: str | None,
        *,
        registrar_actividad: bool = False,
    ) -> int | None:
        """
        Comprueba la vigencia de una sesión.

        Args:
            token: Identificador de sesión recibido.
            registrar_actividad: Indica si debe actualizarse
                el tiempo de la última actividad del usuario.

        Returns:
            Identificador del usuario si la sesión es válida.
            None si la sesión no existe o ha expirado.
        """
        if not token or not isinstance(token, str):
            return None

        huella = _calcular_huella(token)

        with self._bloqueo:
            sesion = self._sesiones.get(huella)

            if sesion is None:
                return None

            ahora = monotonic()

            if sesion.esta_vencida(ahora):
                del self._sesiones[huella]
                return None

            if registrar_actividad:
                self._sesiones[huella] = Sesion(
                    id_usuario=sesion.id_usuario,
                    inicio=sesion.inicio,
                    ultima_actividad=ahora,
                )

            return sesion.id_usuario

    def cerrar_sesion(
        self,
        token: str | None,
    ) -> int | None:
        """
        Invalida una sesión en el servidor.

        Args:
            token: Identificador de la sesión que se desea cerrar.

        Returns:
            Identificador del usuario para registrar el cierre
            en la bitácora o None si la sesión no estaba vigente.
        """
        if not token or not isinstance(token, str):
            return None

        huella = _calcular_huella(token)

        with self._bloqueo:
            sesion = self._sesiones.pop(huella, None)

            if sesion is None or sesion.esta_vencida(monotonic()):
                return None

            return sesion.id_usuario

    def _eliminar_vencidas(self, ahora: float) -> None:
        """Elimina las sesiones expiradas del almacenamiento."""
        vencidas = [
            huella
            for huella, sesion in self._sesiones.items()
            if sesion.esta_vencida(ahora)
        ]

        for huella in vencidas:
            del self._sesiones[huella]


gestor_sesiones = GestorSesiones()
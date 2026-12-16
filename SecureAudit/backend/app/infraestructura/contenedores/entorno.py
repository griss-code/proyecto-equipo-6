"""
Entorno aislado y desechable de un caso de prueba.

El escenario reside en un volumen tmpfs de tamaño limitado. Cada
etapa utiliza su propio contenedor, que solo recibe el script que
debe ejecutar: la solución no puede ver los verificadores.

Un contenedor de soporte, con el escenario en solo lectura, conserva
el volumen entre etapas y obtiene su estado sin depender de lo que
informe la solución.
"""

import json

from importlib import resources
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from app.core.ejecuciones.modelos import (
    Instantanea,
    Objeto,
    Proceso,
    TipoObjeto,
)

from app.infraestructura.contenedores import guiones

from app.infraestructura.contenedores.cliente import ClienteDocker

from app.infraestructura.contenedores.errores import (
    ErrorContenedores,
    ErrorLimpieza,
)


ETIQUETA = "secureaudit.ejecucion"

# Cuenta sin privilegios, común a todas las etapas.
USUARIO = 65532

CPU = "0.5"
MEMORIA_MIB = 128
MAXIMO_PROCESOS = 32
MAXIMO_SALIDA_BYTES = 64 * 1024
TIEMPO_SEGUNDOS = 10

ESCENARIO = "/escenario"
ESCENARIO_MIB = 8
ESCENARIO_OBJETOS = 64
TEMPORAL_MIB = 8

DIRECTORIO_SCRIPT = "/evaluacion"

OPCIONES_AISLAMIENTO = (
    "--pull", "never",
    "--user", f"{USUARIO}:{USUARIO}",
    "--cpus", CPU,
    "--memory", f"{MEMORIA_MIB}m",
    # Igual a la memoria: sin espacio de intercambio.
    "--memory-swap", f"{MEMORIA_MIB}m",
    "--pids-limit", str(MAXIMO_PROCESOS),
    "--network", "none",
    "--ipc", "none",
    "--read-only",
    "--tmpfs", (
        f"/tmp:rw,nosuid,nodev,noexec,size={TEMPORAL_MIB}m,"
        "nr_inodes=256,mode=1777"
    ),
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
    "--ulimit", "core=0",
    "--ulimit", "nofile=256",
    "--log-driver", "none",
    "--hostname", "escenario",
    "--workdir", ESCENARIO,
    "--env", "HOME=/tmp",
    "--env", "LANG=C.UTF-8",
)


def leer_guion(nombre: str) -> bytes:
    """Lee un script propio del motor."""
    return resources.files(guiones).joinpath(nombre).read_bytes()


def eliminar_recursos(
    cliente: ClienteDocker,
    ejecucion: str | None = None,
) -> None:
    """
    Elimina contenedores y volúmenes del motor.

    Sin identificador elimina los restos de cualquier ejecución
    anterior interrumpida.

    Raises:
        ErrorLimpieza: Si queda algún recurso.
    """
    filtro = "label=" + ETIQUETA

    if ejecucion is not None:
        filtro += f"={ejecucion}"

    ordenes = (
        (
            ("ps", "--all", "--quiet", "--filter", filtro),
            ("rm", "--force", "--volumes"),
        ),
        (
            ("volume", "ls", "--quiet", "--filter", filtro),
            ("volume", "rm", "--force"),
        ),
    )

    try:
        for listar, eliminar in ordenes:
            recursos = cliente.ejecutar(*listar).decode().split()

            if recursos:
                cliente.ejecutar(*eliminar, *recursos)

            if cliente.ejecutar(*listar).strip():
                raise ErrorLimpieza(
                    "Quedaron recursos sin eliminar."
                )

    except ErrorLimpieza:
        raise

    except ErrorContenedores:
        raise ErrorLimpieza(
            "No fue posible eliminar los recursos."
        ) from None


class EntornoAislado:
    """
    Administra los recursos de un único caso.

    Debe utilizarse con la sentencia with, que elimina los recursos
    también ante errores y señales de terminación.
    """

    def __init__(
        self,
        cliente: ClienteDocker,
        directorio_temporal: Path,
    ) -> None:
        """Prepara un identificador exclusivo."""
        self._cliente = cliente
        self._ejecucion = uuid4().hex
        self._nombre = f"secureaudit-{self._ejecucion}"
        self._soporte = f"{self._nombre}-soporte"
        self._archivos = TemporaryDirectory(
            prefix="ejecucion-",
            dir=directorio_temporal,
        )

    def __enter__(self) -> "EntornoAislado":
        """Crea el volumen y el contenedor de soporte."""
        try:
            self._cliente.ejecutar(
                "volume", "create",
                "--label", f"{ETIQUETA}={self._ejecucion}",
                "--driver", "local",
                "--opt", "type=tmpfs",
                "--opt", "device=tmpfs",
                "--opt", (
                    f"o=size={ESCENARIO_MIB}m,"
                    f"nr_inodes={ESCENARIO_OBJETOS},"
                    f"uid={USUARIO},gid={USUARIO},mode=0700,"
                    "nosuid,nodev,noexec"
                ),
                self._nombre,
            )
            self._crear(
                self._soporte, True, (), ("sleep", "infinity"),
            )
            self._cliente.ejecutar("start", self._soporte)

        except BaseException:
            self._limpiar()
            raise

        return self

    def __exit__(self, *_: object) -> None:
        """Elimina todos los recursos del caso."""
        self._limpiar()

    def _limpiar(self) -> None:
        """Elimina los scripts y los recursos de Docker."""
        try:
            eliminar_recursos(self._cliente, self._ejecucion)

        finally:
            self._archivos.cleanup()

    def _crear(
        self,
        nombre: str,
        solo_lectura: bool,
        opciones: tuple[str, ...],
        orden: tuple[str, ...],
    ) -> None:
        """Crea un contenedor con todas las restricciones."""
        montaje = (
            f"type=volume,source={self._nombre},"
            f"target={ESCENARIO},volume-nocopy"
        )

        if solo_lectura:
            montaje += ",readonly"

        self._cliente.ejecutar(
            "create",
            "--name", nombre,
            "--label", f"{ETIQUETA}={self._ejecucion}",
            *OPCIONES_AISLAMIENTO,
            "--mount", montaje,
            *opciones,
            self._cliente.imagen,
            *orden,
        )

    def ejecutar_script(
        self,
        nombre: str,
        contenido: bytes,
        argumentos: tuple[str, ...] = (),
        solo_lectura: bool = False,
    ) -> Proceso:
        """
        Ejecuta un script en un contenedor propio.

        El contenedor solo contiene este script y está detenido al
        regresar.

        Args:
            nombre: Nombre de la etapa, sin extensión.
            contenido: Contenido íntegro del script.
            argumentos: Argumentos del script.
            solo_lectura: Impide modificar el escenario.

        Returns:
            Resultado observado del proceso.

        Raises:
            ErrorContenedores: Si falla el entorno.
        """
        contenedor = f"{self._nombre}-{nombre}"
        origen = Path(self._archivos.name) / f"{nombre}.py"
        destino = f"{DIRECTORIO_SCRIPT}/{nombre}.py"

        try:
            origen.write_bytes(contenido)
            # Legible para la cuenta del contenedor. El directorio
            # que lo contiene es privado.
            origen.chmod(0o444)

        except OSError:
            raise ErrorContenedores(
                "No fue posible preparar el script."
            ) from None

        self._crear(
            contenedor,
            solo_lectura,
            (
                "--mount",
                f"type=bind,source={origen},"
                f"target={destino},readonly",
            ),
            ("python3", "-B", destino, *argumentos),
        )

        return self._cliente.iniciar(
            contenedor,
            TIEMPO_SEGUNDOS,
            MAXIMO_SALIDA_BYTES,
        )

    def obtener_instantanea(self) -> Instantanea:
        """
        Obtiene el estado del escenario desde el soporte.

        Raises:
            ErrorContenedores: Si el estado no puede obtenerse.
        """
        datos = self._cliente.consultar(
            "exec", "--interactive", self._soporte,
            "python3", "-I", "-B", "-", ESCENARIO,
            entrada=leer_guion("inspector.py"),
        )

        try:
            return {
                ruta: Objeto(
                    **{**objeto, "tipo": TipoObjeto(objeto["tipo"])}
                )
                for ruta, objeto in datos.items()
            }

        except (KeyError, TypeError, ValueError):
            raise ErrorContenedores(
                "El estado del escenario es inválido."
            ) from None

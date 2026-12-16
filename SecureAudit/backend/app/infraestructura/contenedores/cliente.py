"""
Cliente de Docker para el trabajador de ejecución dinámica.

Invoca la herramienta docker con una lista de argumentos, sin shell
ni variables heredadas, contra el socket del daemon rootless.
"""

import json
import os
import selectors
import stat
import subprocess
import time

from pathlib import Path

from app.core.ejecuciones.modelos import Proceso

from app.infraestructura.contenedores.errores import (
    ErrorAislamiento,
    ErrorContenedores,
)


DOCKER = "/usr/bin/docker"

TIEMPO_ORDEN_SEGUNDOS = 30
BYTES_LECTURA = 8192


class ClienteDocker:
    """Ejecuta órdenes en un daemon de Docker."""

    def __init__(self, socket: str, imagen: str) -> None:
        """
        Prepara el cliente.

        Args:
            socket: Socket del daemon rootless.
            imagen: Identificador SHA-256 de la imagen.
        """
        self._socket = Path(socket)
        self.imagen = imagen

        # No se heredan las credenciales del trabajador.
        self._entorno = {
            "PATH": os.defpath,
            "DOCKER_HOST": f"unix://{socket}",
            "DOCKER_CONFIG": "/nonexistent",
        }

    def ejecutar(
        self,
        *argumentos: str,
        entrada: bytes | None = None,
    ) -> bytes:
        """
        Ejecuta una orden administrativa y devuelve su salida.

        Raises:
            ErrorContenedores: Si la orden falla o no termina.
        """
        try:
            orden = subprocess.run(
                [DOCKER, *argumentos],
                input=entrada,
                stdin=(
                    subprocess.DEVNULL if entrada is None else None
                ),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=self._entorno,
                timeout=TIEMPO_ORDEN_SEGUNDOS,
                check=True,
            )

        except (OSError, subprocess.SubprocessError):
            raise ErrorContenedores(
                "Docker no completó la operación."
            ) from None

        return orden.stdout

    def consultar(
        self,
        *argumentos: str,
        entrada: bytes | None = None,
    ) -> dict:
        """
        Ejecuta una orden cuya salida es un objeto JSON.

        Raises:
            ErrorContenedores: Si la respuesta es inválida.
        """
        try:
            datos = json.loads(
                self.ejecutar(*argumentos, entrada=entrada)
            )

        except ValueError:
            datos = None

        if not isinstance(datos, dict):
            raise ErrorContenedores(
                "Docker devolvió una respuesta inválida."
            )

        return datos

    def comprobar_servidor(self) -> None:
        """
        Comprueba que el daemon sea propio, rootless y limitable.

        Raises:
            ErrorAislamiento: Si no cumple los requisitos.
            ErrorContenedores: Si no está disponible.
        """
        try:
            datos = self._socket.stat()

        except OSError:
            raise ErrorContenedores(
                "El daemon de ejecución no está disponible."
            ) from None

        if (
            not stat.S_ISSOCK(datos.st_mode)
            or datos.st_uid != os.geteuid()
        ):
            raise ErrorAislamiento(
                "El socket no pertenece al trabajador."
            )

        informacion = self.consultar(
            "info", "--format", "{{json .}}",
        )
        opciones = informacion.get("SecurityOptions") or []

        if (
            "name=rootless" not in opciones
            or "name=seccomp,profile=builtin" not in opciones
            or informacion.get("CgroupVersion") != "2"
            or informacion.get("CgroupDriver") != "systemd"
        ):
            raise ErrorAislamiento(
                "El daemon no ofrece el aislamiento requerido."
            )

    def iniciar(
        self,
        contenedor: str,
        segundos: float,
        maximo_bytes: int,
    ) -> Proceso:
        """
        Inicia un contenedor creado y espera su terminación.

        Si excede el tiempo o la salida, se termina con SIGKILL. El
        núcleo elimina con él todos los procesos de su espacio PID.
        Al regresar, el contenedor está detenido.

        Args:
            contenedor: Nombre del contenedor creado.
            segundos: Duración máxima.
            maximo_bytes: Máximo conjunto de ambas salidas.

        Returns:
            Salida estándar y forma de terminación.

        Raises:
            ErrorContenedores: Si no pudo iniciarse o detenerse.
        """
        limite = time.monotonic() + segundos
        agotado = False
        recibido = {"salida": bytearray(), "errores": bytearray()}

        try:
            proceso = subprocess.Popen(
                [DOCKER, "start", "--attach", contenedor],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self._entorno,
            )

        except OSError:
            raise ErrorContenedores(
                "No fue posible iniciar el contenedor."
            ) from None

        def total() -> int:
            return sum(len(datos) for datos in recibido.values())

        try:
            with selectors.DefaultSelector() as selector:
                selector.register(
                    proceso.stdout, selectors.EVENT_READ, "salida",
                )
                selector.register(
                    proceso.stderr, selectors.EVENT_READ, "errores",
                )

                while (
                    selector.get_map()
                    and total() <= maximo_bytes
                    and not agotado
                ):
                    restante = limite - time.monotonic()

                    if restante <= 0:
                        agotado = True
                        break

                    for clave, _ in selector.select(restante):
                        datos = os.read(clave.fd, BYTES_LECTURA)

                        if datos:
                            recibido[clave.data] += datos
                        else:
                            selector.unregister(clave.fileobj)

            excedida = total() > maximo_bytes

            if not (agotado or excedida):
                # Los flujos pueden cerrarse antes de terminar.
                try:
                    proceso.wait(
                        max(0.0, limite - time.monotonic())
                    )

                except subprocess.TimeoutExpired:
                    agotado = True

        finally:
            proceso.kill()
            proceso.wait()
            proceso.stdout.close()
            proceso.stderr.close()

        estado = self._detener(contenedor)

        return Proceso(
            salida=bytes(recibido["salida"]),
            codigo=estado["ExitCode"],
            tiempo_agotado=agotado,
            salida_excedida=excedida,
            memoria_excedida=estado["OOMKilled"] is True,
        )

    def _estado(self, contenedor: str) -> dict:
        """Consulta el estado de un contenedor."""
        return self.consultar(
            "inspect", "--type", "container",
            "--format", "{{json .State}}", contenedor,
        )

    def _detener(self, contenedor: str) -> dict:
        """
        Confirma que un contenedor terminó por completo.

        Raises:
            ErrorContenedores: Si nunca se inició o sigue activo.
        """
        estado = self._estado(contenedor)

        if estado.get("Running"):
            try:
                self.ejecutar(
                    "kill", "--signal", "KILL", contenedor,
                )
            except ErrorContenedores:
                # Pudo terminar después de la consulta.
                pass

            self.ejecutar("wait", contenedor)
            estado = self._estado(contenedor)

        if (
            estado.get("Status") != "exited"
            or estado.get("Error")
            or type(estado.get("ExitCode")) is not int
        ):
            raise ErrorContenedores(
                "El contenedor no se ejecutó correctamente."
            )

        return estado

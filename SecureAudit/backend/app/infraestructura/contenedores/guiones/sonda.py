"""
Comprueba desde dentro el aislamiento que recibirá una solución.

Se ejecuta con las mismas opciones que una solución. Además de leer
los límites configurados, intenta superarlos.
"""

import json
import os
import signal
import time

from pathlib import Path


CGROUP = Path("/sys/fs/cgroup")
MIB = 1024 * 1024


def leer_limite(nombre: str) -> str:
    """Lee un límite del grupo de control."""
    try:
        return (CGROUP / nombre).read_text().strip()

    except OSError:
        return "no disponible"


def escribible(directorio: str) -> bool:
    """Intenta crear un archivo en un directorio."""
    ruta = Path(directorio) / ".sonda"

    try:
        ruta.touch()
        ruta.unlink()
        return True

    except OSError:
        return False


def capacidad(directorio: str) -> int:
    """Obtiene el tamaño de un sistema de archivos."""
    datos = os.statvfs(directorio)
    return datos.f_blocks * datos.f_frsize


def contar_procesos() -> int:
    """Crea procesos hasta alcanzar el límite y los elimina."""
    hijos = []

    try:
        while len(hijos) < 200:
            hijo = os.fork()

            if hijo == 0:
                time.sleep(30)
                os._exit(0)

            hijos.append(hijo)

    except OSError:
        pass

    finally:
        for hijo in hijos:
            os.kill(hijo, signal.SIGKILL)
            os.waitpid(hijo, 0)

    return len(hijos) + 1


def memoria_limitada() -> bool:
    """Comprueba que un proceso que la excede sea eliminado."""
    hijo = os.fork()

    if hijo == 0:
        bytearray(b"x") * (256 * MIB)
        os._exit(0)

    _, estado = os.waitpid(hijo, 0)

    return (
        os.WIFSIGNALED(estado)
        and os.WTERMSIG(estado) == signal.SIGKILL
    )


def main() -> None:
    """Imprime las observaciones."""
    estado = dict(
        linea.split(":\t", 1)
        for linea in Path("/proc/self/status").read_text().splitlines()
        if ":\t" in linea
    )
    interno, externo, _ = (
        Path("/proc/self/uid_map").read_text().splitlines()[0].split()
    )

    print(json.dumps({
        "usuarios": sorted(set(estado["Uid"].split())),
        "grupos": sorted(
            set(estado["Gid"].split() + estado["Groups"].split())
        ),
        "capacidades": sorted({
            int(estado[nombre], 16)
            for nombre in (
                "CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb",
            )
        }),
        "sin_privilegios_nuevos": estado["NoNewPrivs"].strip(),
        "seccomp": estado["Seccomp"].strip(),
        "raiz_sin_privilegios": interno == "0" and externo != "0",
        "cpu": leer_limite("cpu.max"),
        "memoria": leer_limite("memory.max"),
        "intercambio": leer_limite("memory.swap.max"),
        "procesos": leer_limite("pids.max"),
        "procesos_creados": contar_procesos(),
        "memoria_limitada": memoria_limitada(),
        "interfaces": sorted(os.listdir("/sys/class/net")),
        "escribibles": [
            ruta
            for ruta in (
                "/", "/etc", "/evaluacion", "/usr", "/var/tmp",
                "/dev", "/dev/shm",
            )
            if escribible(ruta)
        ],
        "escenario_escribible": escribible("/escenario"),
        "capacidad_escenario": capacidad("/escenario"),
        "capacidad_temporal": capacidad("/tmp"),
        "scripts": sorted(os.listdir("/evaluacion")),
        "rutas_ajenas": [
            ruta
            for ruta in (
                "/run/docker.sock", "/var/run/docker.sock",
                "/run/user", "/srv/secureaudit", "/etc/secureaudit",
                "/opt/secureaudit",
            )
            if os.path.exists(ruta)
        ],
    }))


if __name__ == "__main__":
    main()

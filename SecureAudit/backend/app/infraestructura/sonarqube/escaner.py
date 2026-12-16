"""
Ejecución de la instalación nativa de SonarScanner.

El ejecutable se invoca mediante una ruta absoluta configurada por
el administrador, con la cuenta del trabajador y sin privilegios
adicionales.

SonarScanner analiza el archivo como texto: la solución nunca se
importa ni se ejecuta.
"""

import os
import signal
import subprocess

from pathlib import Path

from pydantic import SecretStr

from app.infraestructura.sonarqube.errores import (
    ErrorSonarScanner,
    ErrorTiempoAnalisis,
)

from app.infraestructura.sonarqube.identificadores import (
    validar_identificador,
)


NOMBRE_FUENTE = "solucion.py"
NOMBRE_INFORME = "report-task.txt"

TIEMPO_ESCANER_SEGUNDOS = 180
TIEMPO_LIMPIEZA_SEGUNDOS = 20
MAXIMO_BYTES_INFORME = 8192

MEMORIA_JAVA = "-Xmx512m"


def comprobar_escaner(ejecutable: Path) -> None:
    """
    Comprueba que SonarScanner esté instalado.

    Args:
        ejecutable: Ruta absoluta configurada.

    Raises:
        ErrorSonarScanner: Si no es un archivo ejecutable. El
            mensaje no incluye la ruta.
    """
    if not (
        ejecutable.is_file()
        and os.access(ejecutable, os.X_OK)
    ):
        raise ErrorSonarScanner(
            "SonarScanner no está disponible."
        )


def _construir_argumentos(
    ejecutable: Path,
    trabajo: Path,
    clave_proyecto: str,
) -> list[str]:
    """
    Construye los argumentos de SonarScanner.

    El token no se incluye, ya que los argumentos son visibles en
    la lista de procesos.

    Returns:
        Lista de argumentos que no requiere un intérprete.
    """
    return [
        str(ejecutable),
        f"-Dsonar.projectKey={clave_proyecto}",
        f"-Dsonar.sources={NOMBRE_FUENTE}",
        "-Dsonar.sourceEncoding=UTF-8",
        "-Dsonar.scm.disabled=true",
        # SonarScanner vacía este directorio: debe estar separado
        # de la caché y del informe.
        f"-Dsonar.working.directory={trabajo / 'analisis'}",
        (
            "-Dsonar.scanner.metadataFilePath="
            f"{trabajo / NOMBRE_INFORME}"
        ),
        "-Dsonar.qualitygate.wait=false",
    ]


def _construir_entorno(
    url: str,
    token: SecretStr,
    trabajo: Path,
) -> dict[str, str]:
    """
    Construye el entorno mínimo de SonarScanner.

    No se heredan las variables del trabajador, que contienen las
    credenciales de PostgreSQL. La caché y los temporales de Java
    se dirigen al directorio privado para eliminarlos con él.

    Returns:
        Variables de entorno del proceso.
    """
    opciones_java = (
        f"{MEMORIA_JAVA} -Djava.io.tmpdir={trabajo}"
    )

    return {
        "PATH": os.defpath,
        "SONAR_TOKEN": token.get_secret_value(),
        "SONAR_HOST_URL": url,
        "SONAR_USER_HOME": str(trabajo / "cache"),
        # La primera afecta al cliente y la segunda al motor.
        "SONAR_SCANNER_OPTS": opciones_java,
        "SONAR_SCANNER_JAVA_OPTS": opciones_java,
    }


def _terminar_grupo(proceso: subprocess.Popen) -> None:
    """
    Termina SonarScanner y los procesos que haya iniciado.

    SonarScanner ejecuta su motor en otro proceso, que conservaría
    el token si solo se detuviera el principal.

    Raises:
        ErrorSonarScanner: Si no se confirma la terminación.
    """
    try:
        os.killpg(proceso.pid, signal.SIGKILL)

    except ProcessLookupError:
        # El grupo ya terminó por sí mismo.
        pass

    except PermissionError:
        raise ErrorSonarScanner(
            "No fue posible detener SonarScanner."
        ) from None

    try:
        proceso.wait(timeout=TIEMPO_LIMPIEZA_SEGUNDOS)

    except subprocess.TimeoutExpired:
        raise ErrorSonarScanner(
            "No fue posible detener SonarScanner."
        ) from None


def _leer_tarea(informe: Path, clave_proyecto: str) -> str:
    """
    Obtiene la tarea registrada en el informe de SonarScanner.

    Las direcciones incluidas en el informe se ignoran para no
    enviar el token a un destino distinto del configurado.

    Raises:
        ErrorSonarScanner: Si el informe es inválido.
        ErrorRespuestaSonarQube: Si la tarea es inválida.
    """
    try:
        with informe.open("rb") as archivo:
            contenido = archivo.read(MAXIMO_BYTES_INFORME + 1)

        texto = contenido.decode("utf-8")

    except (OSError, UnicodeDecodeError):
        raise ErrorSonarScanner(
            "SonarScanner no generó un informe válido."
        ) from None

    datos = dict(
        linea.split("=", 1)
        for linea in texto.splitlines()
        if "=" in linea
    )

    if (
        len(contenido) > MAXIMO_BYTES_INFORME
        or datos.get("projectKey") != clave_proyecto
    ):
        raise ErrorSonarScanner(
            "SonarScanner no generó un informe válido."
        )

    return validar_identificador(datos.get("ceTaskId"))


def ejecutar_escaner(
    ejecutable: Path,
    url: str,
    token: SecretStr,
    fuente: Path,
    trabajo: Path,
    clave_proyecto: str,
) -> str:
    """
    Analiza una copia privada de la solución.

    La salida del proceso se descarta por completo porque puede
    incluir rutas y fragmentos del código.

    Args:
        ejecutable: Ruta absoluta de SonarScanner.
        url: Dirección local de SonarQube.
        token: Token de la cuenta de análisis.
        fuente: Copia temporal de la solución.
        trabajo: Directorio temporal para caché e informe.
        clave_proyecto: Clave derivada del ID de la solución.

    Returns:
        Identificador de la tarea creada en SonarQube.

    Raises:
        ErrorTiempoAnalisis: Si se agota el tiempo máximo.
        ErrorSonarQube: Si el análisis o su limpieza fallan.
    """
    try:
        proceso = subprocess.Popen(
            _construir_argumentos(
                ejecutable,
                trabajo,
                clave_proyecto,
            ),
            cwd=fuente.parent,
            env=_construir_entorno(url, token, trabajo),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
            # Un grupo propio permite terminar a todos los hijos.
            start_new_session=True,
        )

    except OSError:
        raise ErrorSonarScanner(
            "No fue posible iniciar SonarScanner."
        ) from None

    try:
        codigo = proceso.wait(timeout=TIEMPO_ESCANER_SEGUNDOS)

    except subprocess.TimeoutExpired:
        raise ErrorTiempoAnalisis(
            "Se agotó el tiempo máximo de SonarScanner."
        ) from None

    finally:
        _terminar_grupo(proceso)

    if codigo != 0:
        raise ErrorSonarScanner(
            "SonarScanner no completó el análisis."
        )

    return _leer_tarea(
        trabajo / NOMBRE_INFORME,
        clave_proyecto,
    )

"""
Cliente de la API local de SonarQube.

Comprueba la disponibilidad del servidor, espera el procesamiento
de un análisis y consulta su Quality Gate.

Cualquier respuesta que no pueda interpretarse produce una
excepción. Solo el estado exacto OK se considera aprobado.
"""

import json
import time

import httpx

from pydantic import SecretStr

from app.infraestructura.sonarqube.errores import (
    ErrorRespuestaSonarQube,
    ErrorSonarQubeNoDisponible,
    ErrorTiempoAnalisis,
)

from app.infraestructura.sonarqube.identificadores import (
    validar_identificador,
)


QUALITY_GATE = "Laboratorio - calidad completa"

TIEMPO_SOLICITUD_SEGUNDOS = 5.0
TIEMPO_ANALISIS_SEGUNDOS = 300.0
INTERVALO_CONSULTA_SEGUNDOS = 2.0

MAXIMO_BYTES_RESPUESTA = 1024 * 1024

ESTADOS_EN_PROCESO = frozenset({"PENDING", "IN_PROGRESS"})


class ClienteSonarQube:
    """
    Realiza consultas autenticadas a SonarQube.

    No sigue redirecciones ni utiliza los proxies del entorno, para
    que el token se envíe únicamente al servidor configurado.
    """

    def __init__(
        self,
        url: str,
        token: SecretStr,
        transporte: httpx.BaseTransport | None = None,
    ) -> None:
        """
        Prepara el cliente HTTP.

        Args:
            url: Dirección local del servidor.
            token: Token de la cuenta de análisis.
            transporte: Transporte alternativo para las pruebas.
        """
        self._http = httpx.Client(
            base_url=url,
            headers={
                "Authorization": (
                    f"Bearer {token.get_secret_value()}"
                ),
            },
            timeout=TIEMPO_SOLICITUD_SEGUNDOS,
            follow_redirects=False,
            trust_env=False,
            transport=transporte,
        )

    def __repr__(self) -> str:
        """Oculta la dirección y las credenciales."""
        return "ClienteSonarQube()"

    def cerrar(self) -> None:
        """Libera las conexiones HTTP."""
        self._http.close()

    def _consultar(
        self,
        ruta: str,
        parametros: dict[str, str] | None = None,
    ) -> dict:
        """
        Realiza una consulta y valida que la respuesta sea JSON.

        La respuesta se lee por fragmentos para no conservar más
        bytes de los permitidos. Las excepciones originales se
        descartan porque contienen la solicitud.

        Raises:
            ErrorTiempoAnalisis: Si se agota el tiempo de espera.
            ErrorSonarQubeNoDisponible: Si falla la comunicación.
            ErrorRespuestaSonarQube: Si la respuesta es inválida.
        """
        cuerpo = bytearray()

        try:
            with self._http.stream(
                "GET",
                ruta,
                params=parametros,
            ) as respuesta:
                if respuesta.status_code != httpx.codes.OK:
                    raise ErrorSonarQubeNoDisponible(
                        "SonarQube rechazó la consulta."
                    )

                for fragmento in respuesta.iter_bytes():
                    cuerpo += fragmento

                    if len(cuerpo) > MAXIMO_BYTES_RESPUESTA:
                        raise ErrorRespuestaSonarQube(
                            "La respuesta de SonarQube "
                            "es demasiado larga."
                        )

            datos = json.loads(cuerpo)

        except httpx.TimeoutException:
            raise ErrorTiempoAnalisis(
                "SonarQube no respondió a tiempo."
            ) from None

        except httpx.HTTPError:
            raise ErrorSonarQubeNoDisponible(
                "No fue posible comunicarse con SonarQube."
            ) from None

        except (ValueError, RecursionError):
            raise ErrorRespuestaSonarQube(
                "SonarQube devolvió una respuesta inválida."
            ) from None

        if not isinstance(datos, dict):
            raise ErrorRespuestaSonarQube(
                "SonarQube devolvió una respuesta inválida."
            )

        return datos

    def _consultar_objeto(
        self,
        ruta: str,
        parametros: dict[str, str],
        campo: str,
    ) -> dict:
        """
        Recupera un objeto contenido en una respuesta.

        Raises:
            ErrorSonarQube: Si la consulta falla o falta el objeto.
        """
        objeto = self._consultar(ruta, parametros).get(campo)

        if not isinstance(objeto, dict):
            raise ErrorRespuestaSonarQube(
                "La respuesta de SonarQube está incompleta."
            )

        return objeto

    def comprobar_disponibilidad(self) -> None:
        """
        Comprueba que SonarQube esté listo para analizar.

        Raises:
            ErrorSonarQube: Si no responde o no está operativo.
        """
        estado = self._consultar("/api/system/status")

        if estado.get("status") != "UP":
            raise ErrorSonarQubeNoDisponible(
                "SonarQube no está operativo."
            )

    def esperar_analisis(
        self,
        id_tarea: str,
        clave_proyecto: str,
    ) -> str:
        """
        Espera a que SonarQube procese un análisis.

        Args:
            id_tarea: Tarea informada por SonarScanner.
            clave_proyecto: Proyecto al que debe pertenecer.

        Returns:
            Identificador del análisis terminado.

        Raises:
            ErrorTiempoAnalisis: Si se agota el tiempo máximo.
            ErrorSonarQube: Si la tarea falla, pertenece a otro
                proyecto o no puede consultarse.
        """
        limite = time.monotonic() + TIEMPO_ANALISIS_SEGUNDOS

        while time.monotonic() < limite:
            tarea = self._consultar_objeto(
                "/api/ce/task",
                {"id": id_tarea},
                "task",
            )

            if (
                tarea.get("id") != id_tarea
                or tarea.get("componentKey") != clave_proyecto
            ):
                raise ErrorRespuestaSonarQube(
                    "La tarea no corresponde a la solución."
                )

            estado = tarea.get("status")

            if estado == "SUCCESS":
                return validar_identificador(
                    tarea.get("analysisId")
                )

            if estado not in ESTADOS_EN_PROCESO:
                raise ErrorRespuestaSonarQube(
                    "SonarQube no pudo procesar el análisis."
                )

            time.sleep(INTERVALO_CONSULTA_SEGUNDOS)

        raise ErrorTiempoAnalisis(
            "Se agotó el tiempo máximo del análisis."
        )

    def consultar_quality_gate(
        self,
        id_analisis: str,
        clave_proyecto: str,
    ) -> bool:
        """
        Consulta el Quality Gate de un análisis concreto.

        La consulta por análisis evita reutilizar el resultado de
        uno anterior. También se comprueba el nombre del Quality
        Gate, porque un cambio del predeterminado en SonarQube
        podría aprobar soluciones con reglas menos estrictas.

        Args:
            id_analisis: Identificador del análisis terminado.
            clave_proyecto: Clave del proyecto analizado.

        Returns:
            True si fue aprobado o False si fue rechazado.

        Raises:
            ErrorSonarQube: Si el resultado no es concluyente.
        """
        asignado = self._consultar_objeto(
            "/api/qualitygates/get_by_project",
            {"project": clave_proyecto},
            "qualityGate",
        )

        if asignado.get("name") != QUALITY_GATE:
            raise ErrorRespuestaSonarQube(
                "El proyecto no utiliza el Quality Gate esperado."
            )

        estado = self._consultar_objeto(
            "/api/qualitygates/project_status",
            {"analysisId": id_analisis},
            "projectStatus",
        ).get("status")

        if estado == "OK":
            return True

        if estado == "ERROR":
            return False

        raise ErrorRespuestaSonarQube(
            "El Quality Gate no produjo un resultado válido."
        )

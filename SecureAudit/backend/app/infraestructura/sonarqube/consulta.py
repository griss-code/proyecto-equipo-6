"""
Consulta de los resultados de un análisis en SonarQube.

Recupera el estado del Quality Gate, las métricas y los hallazgos
del proyecto de una solución. Utiliza una cuenta de solo lectura,
distinta de la que realiza los análisis.

Los textos recibidos se consideran datos no confiables: se validan,
se limita su longitud y la interfaz los muestra como texto.
"""

import re

from dataclasses import dataclass

from app.infraestructura.sonarqube.cliente import (
    ClienteSonarQube,
)

from app.infraestructura.sonarqube.errores import (
    ErrorRespuestaSonarQube,
)

from app.infraestructura.sonarqube.identificadores import (
    generar_clave_proyecto,
)


METRICAS = (
    "bugs",
    "vulnerabilities",
    "code_smells",
    "security_hotspots",
    "ncloc",
    "complexity",
    "duplicated_lines_density",
)

ESTADOS_QUALITY_GATE = frozenset({"OK", "ERROR"})

MAXIMO_HALLAZGOS = 100
MAXIMO_CARACTERES_MENSAJE = 500

PATRON_CODIGO = re.compile(r"[A-Za-z0-9_:.-]{1,100}")
PATRON_NUMERO = re.compile(r"[0-9]{1,12}(\.[0-9]{1,6})?")


@dataclass(frozen=True)
class CondicionIncumplida:
    """Condición del Quality Gate que no se cumplió."""

    metrica: str
    valor: str
    umbral: str


@dataclass(frozen=True)
class Hallazgo:
    """Problema detectado en el código de una solución."""

    regla: str
    tipo: str
    severidad: str
    linea: int | None
    mensaje: str


@dataclass(frozen=True)
class ResultadoSonarQube:
    """Resultados registrados por SonarQube para una solución."""

    quality_gate: str
    condiciones: tuple[CondicionIncumplida, ...]
    metricas: dict[str, str]
    hallazgos: tuple[Hallazgo, ...]
    total_hallazgos: int


def _validar(valor: object, patron: re.Pattern[str]) -> str:
    """
    Comprueba un texto recibido de SonarQube.

    Raises:
        ErrorRespuestaSonarQube: Si el formato es inesperado.
    """
    if not isinstance(valor, str) or not patron.fullmatch(valor):
        raise ErrorRespuestaSonarQube(
            "SonarQube devolvió un dato inválido."
        )

    return valor


def _validar_lista(valor: object) -> list[dict]:
    """
    Comprueba una lista de objetos recibida de SonarQube.

    Raises:
        ErrorRespuestaSonarQube: Si el formato es inesperado.
    """
    if not isinstance(valor, list) or not all(
        isinstance(elemento, dict) for elemento in valor
    ):
        raise ErrorRespuestaSonarQube(
            "SonarQube devolvió una lista inválida."
        )

    return valor


def _validar_entero(valor: object) -> int:
    """
    Comprueba un entero no negativo recibido de SonarQube.

    Raises:
        ErrorRespuestaSonarQube: Si el formato es inesperado.
    """
    if type(valor) is not int or valor < 0:
        raise ErrorRespuestaSonarQube(
            "SonarQube devolvió un número inválido."
        )

    return valor


def _crear_hallazgo(datos: dict) -> Hallazgo:
    """Construye un hallazgo con los datos que se mostrarán."""
    linea = datos.get("line")
    mensaje = datos.get("message")

    if not isinstance(mensaje, str):
        raise ErrorRespuestaSonarQube(
            "SonarQube devolvió un hallazgo inválido."
        )

    return Hallazgo(
        regla=_validar(datos.get("rule"), PATRON_CODIGO),
        tipo=_validar(datos.get("type"), PATRON_CODIGO),
        severidad=_validar(
            datos.get("severity"),
            PATRON_CODIGO,
        ),
        linea=None if linea is None else _validar_entero(linea),
        mensaje=mensaje[:MAXIMO_CARACTERES_MENSAJE],
    )


class ConsultaSonarQube(ClienteSonarQube):
    """Consulta los resultados de los análisis terminados."""

    def consultar_resultado(
        self,
        id_solucion: int,
    ) -> ResultadoSonarQube:
        """
        Recupera los resultados del análisis de una solución.

        Args:
            id_solucion: Identificador de la solución.

        Returns:
            Quality Gate, métricas y hallazgos del proyecto.

        Raises:
            ErrorSonarQube: Si no hay resultados o no pueden
                consultarse o interpretarse.
            ValueError: Si el identificador es inválido.
        """
        clave = generar_clave_proyecto(id_solucion)

        estado = self._consultar_objeto(
            "/api/qualitygates/project_status",
            {"projectKey": clave},
            "projectStatus",
        )

        if estado.get("status") not in ESTADOS_QUALITY_GATE:
            raise ErrorRespuestaSonarQube(
                "El Quality Gate no produjo un resultado válido."
            )

        componente = self._consultar_objeto(
            "/api/measures/component",
            {
                "component": clave,
                "metricKeys": ",".join(METRICAS),
            },
            "component",
        )

        hallazgos = self._consultar(
            "/api/issues/search",
            {
                "components": clave,
                "resolved": "false",
                "s": "SEVERITY",
                "asc": "false",
                "ps": str(MAXIMO_HALLAZGOS),
            },
        )

        paginacion = hallazgos.get("paging")

        if not isinstance(paginacion, dict):
            raise ErrorRespuestaSonarQube(
                "La respuesta de SonarQube está incompleta."
            )

        return ResultadoSonarQube(
            quality_gate=estado["status"],
            condiciones=tuple(
                CondicionIncumplida(
                    metrica=_validar(
                        condicion.get("metricKey"),
                        PATRON_CODIGO,
                    ),
                    valor=_validar(
                        condicion.get("actualValue"),
                        PATRON_NUMERO,
                    ),
                    umbral=_validar(
                        condicion.get("errorThreshold"),
                        PATRON_NUMERO,
                    ),
                )
                for condicion
                in _validar_lista(estado.get("conditions"))
                if condicion.get("status") == "ERROR"
            ),
            metricas={
                medida["metric"]: _validar(
                    medida.get("value"),
                    PATRON_NUMERO,
                )
                for medida
                in _validar_lista(componente.get("measures"))
                if medida.get("metric") in METRICAS
            },
            hallazgos=tuple(
                _crear_hallazgo(datos)
                for datos
                in _validar_lista(hallazgos.get("issues"))
            ),
            total_hallazgos=_validar_entero(
                paginacion.get("total")
            ),
        )

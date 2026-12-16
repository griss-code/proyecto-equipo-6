"""
Modelos de la ejecución dinámica de soluciones.

Son independientes de Docker, de PostgreSQL y de los incidentes.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Mapping


class ResultadoEjecucion(StrEnum):
    """Resultados finales de la ejecución de una solución."""

    APROBADA = "APROBADA"
    RECHAZADA = "RECHAZADA"
    ERROR = "ERROR"


class Comportamiento(StrEnum):
    """Comportamientos esperados en un caso de prueba."""

    ACEPTAR = "ACEPTAR"
    RECHAZAR = "RECHAZAR"


class Motivo(StrEnum):
    """Causas de un resultado. No incluyen datos de la solución."""

    CASOS_SATISFACTORIOS = "CASOS_SATISFACTORIOS"

    # Atribuibles a la solución.
    TIEMPO_AGOTADO = "TIEMPO_AGOTADO"
    SALIDA_EXCEDIDA = "SALIDA_EXCEDIDA"
    MEMORIA_EXCEDIDA = "MEMORIA_EXCEDIDA"
    TERMINACION_INCORRECTA = "TERMINACION_INCORRECTA"
    SALIDA_INCORRECTA = "SALIDA_INCORRECTA"
    OBJETO_SUSTITUIDO = "OBJETO_SUSTITUIDO"
    CONTENIDO_MODIFICADO = "CONTENIDO_MODIFICADO"
    ESTADO_INCORRECTO = "ESTADO_INCORRECTO"
    ESCENARIO_MODIFICADO = "ESCENARIO_MODIFICADO"

    # Atribuibles a SecureAudit.
    INTEGRIDAD = "INTEGRIDAD"
    INCIDENTE_INVALIDO = "INCIDENTE_INVALIDO"
    INICIALIZADOR = "INICIALIZADOR"
    ESTADO_INICIAL = "ESTADO_INICIAL"
    VERIFICADOR = "VERIFICADOR"
    VERIFICADOR_ENTRADA = "VERIFICADOR_ENTRADA"
    INFRAESTRUCTURA = "INFRAESTRUCTURA"


class TipoObjeto(StrEnum):
    """Tipos de objetos de un escenario."""

    ARCHIVO = "ARCHIVO"
    DIRECTORIO = "DIRECTORIO"
    ENLACE = "ENLACE"
    OTRO = "OTRO"


@dataclass(frozen=True)
class Objeto:
    """
    Estado de un objeto del escenario.

    La huella de un enlace corresponde a su destino. Es None en los
    demás objetos y en los archivos que no pudieron leerse.
    """

    tipo: TipoObjeto
    permisos: int
    propietario: int
    grupo: int
    enlaces: int
    inodo: int
    sha256: str | None


# Objetos por ruta relativa. "." es el directorio del escenario.
Instantanea = Mapping[str, Objeto]


@dataclass(frozen=True)
class Caso:
    """Caso de prueba registrado para un incidente."""

    id_caso: int
    argumentos: tuple[str | None, ...]
    comportamiento: Comportamiento
    salida_esperada: str

    @property
    def argumentos_presentes(self) -> tuple[str, ...]:
        """Argumentos de la solución, sin los ausentes."""
        return tuple(
            argumento
            for argumento in self.argumentos
            if argumento is not None
        )


@dataclass(frozen=True)
class Escenario:
    """Scripts íntegros y casos de un incidente."""

    inicializador: bytes = field(repr=False)
    verificador: bytes = field(repr=False)
    casos: tuple[Caso, ...]

    # Solo existe en el modo PERSONALIZADO.
    verificador_entrada: bytes | None = field(
        default=None,
        repr=False,
    )


@dataclass(frozen=True)
class Proceso:
    """Resultado observado de un proceso terminado."""

    salida: bytes = field(repr=False)
    codigo: int
    tiempo_agotado: bool = False
    salida_excedida: bool = False
    memoria_excedida: bool = False


@dataclass(frozen=True)
class Veredicto:
    """Resultado de una ejecución y su causa."""

    resultado: ResultadoEjecucion
    motivo: Motivo
    id_caso: int | None = None

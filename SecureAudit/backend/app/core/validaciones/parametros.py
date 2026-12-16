"""
Validación de parámetros de entrada de los incidentes STRIDE
de SecureAudit.

Define las restricciones que deben cumplir los argumentos
establecidos por el auditor durante la creación de incidentes.

Comprueba los tipos de datos permitidos, la correspondencia
entre el tipo declarado y el valor autorizado, la unicidad
de los nombres y el orden de los parámetros.

Se utiliza validación estricta mediante Pydantic para evitar
conversiones automáticas y rechazar atributos adicionales.
"""

import re

from typing import Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


LONGITUD_MAXIMA_NOMBRE = 100
LONGITUD_MAXIMA_VALOR = 1024
MAXIMO_PARAMETROS = 32

# Identificadores formados por letras, números y guiones bajos.
PATRON_NOMBRE = r"^[a-zA-Z_][a-zA-Z0-9_]*$"

# Representación textual de números enteros.
PATRON_ENTERO = r"-?[0-9]+"

# Representación decimal sin notación científica.
PATRON_DECIMAL = r"-?[0-9]+(?:\.[0-9]+)?"


def valor_compatible(tipo_dato: str, valor: str) -> bool:
    """Comprueba que un valor corresponda a un tipo de dato."""
    if tipo_dato == "Entero":
        return re.fullmatch(PATRON_ENTERO, valor) is not None

    if tipo_dato == "Decimal":
        return re.fullmatch(PATRON_DECIMAL, valor) is not None

    if tipo_dato == "Booleano":
        return valor in ("true", "false")

    return True


class ParametroEntrada(BaseModel):
    """
    Representa un parámetro de entrada definido por el auditor.

    El valor autorizado se conserva como texto para mantener
    compatibilidad con el almacenamiento en PostgreSQL y con
    el contrato de argumentos de las soluciones.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    nombre: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_NOMBRE,
        pattern=PATRON_NOMBRE,
    )

    tipo_dato: Literal[
        "Cadena",
        "Entero",
        "Decimal",
        "Booleano",
    ]

    valor_autorizado: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_VALOR,
    )

    obligatorio: bool

    posicion: int = Field(
        ge=1,
        le=MAXIMO_PARAMETROS,
    )

    @field_validator("nombre", mode="before")
    @classmethod
    def normalizar_nombre(cls, valor: object) -> str:
        """
        Elimina los espacios exteriores del nombre.

        Args:
            valor: Nombre del parámetro recibido.

        Returns:
            Nombre sin espacios exteriores.

        Raises:
            ValueError: Si el nombre no es texto.
        """
        if not isinstance(valor, str):
            raise ValueError(
                "El nombre del parámetro debe ser texto."
            )

        return valor.strip()

    @field_validator("valor_autorizado")
    @classmethod
    def validar_valor_autorizado(cls, valor: str) -> str:
        """
        Comprueba que el valor autorizado contenga información
        y se encuentre libre de caracteres de control.

        Conserva los espacios que forman parte del contenido
        original del argumento.

        Args:
            valor: Valor autorizado por el auditor.

        Returns:
            Valor que cumple las restricciones establecidas.

        Raises:
            ValueError: Si el contenido está vacío o contiene
                caracteres de control.
        """
        if not valor.strip():
            raise ValueError(
                "El valor autorizado es obligatorio."
            )

        for caracter in valor:
            codigo = ord(caracter)

            if codigo < 32 or 127 <= codigo <= 159:
                raise ValueError(
                    "El valor autorizado contiene caracteres "
                    "de control no permitidos."
                )

        return valor

    @model_validator(mode="after")
    def validar_correspondencia_tipo(self) -> Self:
        """
        Comprueba que el valor autorizado corresponda al tipo
        de dato seleccionado por el auditor.

        Returns:
            Parámetro validado.

        Raises:
            ValueError: Si el valor autorizado es incompatible
                con el tipo de dato declarado.
        """
        if not valor_compatible(
            self.tipo_dato,
            self.valor_autorizado,
        ):
            raise ValueError(
                "El valor autorizado no corresponde al tipo."
            )

        return self


class ParametrosIncidente(BaseModel):
    """
    Representa el conjunto de parámetros de un incidente.

    Comprueba que los nombres sean únicos y que las posiciones
    correspondan al orden consecutivo de los argumentos.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    parametros: list[ParametroEntrada] = Field(
        min_length=1,
        max_length=MAXIMO_PARAMETROS,
    )

    @model_validator(mode="after")
    def validar_parametros(self) -> Self:
        """
        Comprueba la unicidad de nombres y el orden de los
        parámetros definidos para el incidente.

        Los nombres se comparan sin distinguir entre letras
        mayúsculas y minúsculas.

        Returns:
            Conjunto de parámetros validado.

        Raises:
            ValueError: Si existen nombres duplicados o las
                posiciones no son consecutivas.
        """
        nombres: set[str] = set()

        for posicion, parametro in enumerate(
            self.parametros,
            start=1,
        ):
            nombre = parametro.nombre.lower()

            if nombre in nombres:
                raise ValueError(
                    "Los nombres de los parámetros "
                    "deben ser únicos."
                )

            nombres.add(nombre)

            if parametro.posicion != posicion:
                raise ValueError(
                    "Las posiciones deben ser consecutivas "
                    "y comenzar en uno."
                )

        return self
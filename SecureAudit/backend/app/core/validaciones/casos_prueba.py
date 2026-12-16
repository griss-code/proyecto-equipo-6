"""
Validación de los casos de prueba de los incidentes STRIDE
de SecureAudit.

Permite definir los argumentos, el comportamiento esperado
y la salida que deberá producir una solución durante su
evaluación.

Se admiten argumentos ausentes mediante el valor None para
representar escenarios en los que se desea comprobar el
tratamiento de entradas omitidas.

La validación distingue entre las restricciones estructurales
de un caso de prueba y la validez de los argumentos que se
pretenden evaluar.

Se utiliza Pydantic con validación estricta y rechazo de
atributos adicionales.
"""

from typing import Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.validaciones.incidentes import (
    LONGITUD_MAXIMA_SALIDA,
)

from app.core.validaciones.parametros import (
    LONGITUD_MAXIMA_VALOR,
    MAXIMO_PARAMETROS,
    ParametrosIncidente,
    valor_compatible,
)


MAXIMO_CASOS_PRUEBA = 50


class CasoPrueba(BaseModel):
    """
    Representa un caso de prueba definido por el auditor.

    Los argumentos se almacenan en el orden correspondiente
    al contrato de entrada del incidente.

    El valor None representa la ausencia de un argumento.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    argumentos: list[str | None] = Field(
        min_length=1,
        max_length=MAXIMO_PARAMETROS,
    )

    comportamiento_esperado: Literal[
        "ACEPTAR",
        "RECHAZAR",
    ]

    salida_esperada: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_SALIDA,
    )

    @field_validator("argumentos")
    @classmethod
    def validar_argumentos(
        cls,
        argumentos: list[str | None],
    ) -> list[str | None]:
        """
        Comprueba la longitud y los caracteres permitidos
        en los argumentos de un caso de prueba.

        Los argumentos ausentes se conservan mediante None
        para mantener la posición definida en el contrato.

        No se comprueba aquí la correspondencia con el tipo
        declarado, ya que algunos casos requieren proporcionar
        valores deliberadamente incorrectos.

        Args:
            argumentos: Valores definidos por el auditor.

        Returns:
            Lista de argumentos con el orden original.

        Raises:
            ValueError: Si un argumento supera la longitud
                permitida, está vacío o contiene caracteres
                de control.
        """
        for argumento in argumentos:

            if argumento is None:
                continue

            if argumento == "":
                raise ValueError(
                    "Los argumentos ausentes deben "
                    "representarse mediante None."
                )

            if len(argumento) > LONGITUD_MAXIMA_VALOR:
                raise ValueError(
                    "El argumento supera la longitud permitida."
                )

            for caracter in argumento:
                codigo = ord(caracter)

                if codigo < 32 or 127 <= codigo <= 159:
                    raise ValueError(
                        "El argumento contiene caracteres "
                        "de control no permitidos."
                    )

        return argumentos

    @field_validator("salida_esperada")
    @classmethod
    def validar_salida_esperada(cls, valor: str) -> str:
        """
        Comprueba que la salida esperada contenga información
        y se encuentre libre de caracteres de control
        no permitidos.

        Conserva los espacios, saltos de línea y tabulaciones
        necesarios para realizar comparaciones posteriores.

        Args:
            valor: Salida esperada del programa.

        Returns:
            Contenido original de la salida esperada.

        Raises:
            ValueError: Si la salida está vacía o contiene
                caracteres de control no permitidos.
        """
        if not valor.strip():
            raise ValueError(
                "La salida esperada es obligatoria."
            )

        for caracter in valor:
            codigo = ord(caracter)

            if (
                codigo < 32
                and caracter not in ("\n", "\r", "\t")
            ) or 127 <= codigo <= 159:
                raise ValueError(
                    "La salida esperada contiene caracteres "
                    "de control no permitidos."
                )

        return valor


class CasosPruebaIncidente(BaseModel):
    """
    Representa el conjunto de casos de prueba de un incidente.

    Comprueba los límites de cantidad e impide registrar
    escenarios duplicados o contradictorios con los mismos
    argumentos.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    casos: list[CasoPrueba] = Field(
        min_length=1,
        max_length=MAXIMO_CASOS_PRUEBA,
    )

    @model_validator(mode="after")
    def validar_duplicados(self) -> Self:
        """
        Comprueba que cada conjunto de argumentos sea único.

        Evita que una misma entrada tenga resultados esperados
        diferentes dentro del mismo incidente.

        Returns:
            Conjunto de casos de prueba validado.

        Raises:
            ValueError: Si se repite un conjunto de argumentos.
        """
        registrados: set[tuple[str | None, ...]] = set()

        for caso in self.casos:
            argumentos = tuple(caso.argumentos)

            if argumentos in registrados:
                raise ValueError(
                    "Existen casos de prueba con "
                    "argumentos duplicados."
                )

            registrados.add(argumentos)

        return self


def _cumple_contrato(
    contrato: ParametrosIncidente,
    caso: CasoPrueba,
) -> bool:
    """Indica si todos los argumentos son los autorizados."""
    return all(
        not parametro.obligatorio
        if argumento is None
        else argumento == parametro.valor_autorizado
        for parametro, argumento in zip(
            contrato.parametros,
            caso.argumentos,
            strict=True,
        )
    )


def _admite_argumentos(
    contrato: ParametrosIncidente,
    caso: CasoPrueba,
) -> bool:
    """Indica si los argumentos son obligatorios y del tipo."""
    return all(
        not parametro.obligatorio
        if argumento is None
        else valor_compatible(parametro.tipo_dato, argumento)
        for parametro, argumento in zip(
            contrato.parametros,
            caso.argumentos,
            strict=True,
        )
    )


def validar_casos_contrato(
    contrato: ParametrosIncidente,
    pruebas: CasosPruebaIncidente,
    modo_verificacion: str = "AUTOMATICO",
) -> None:
    """
    Comprueba la correspondencia entre los casos de prueba y el
    contrato de entrada del incidente.

    Se requiere al menos un caso de aceptación y uno de rechazo, con
    una posición por cada parámetro.

    En el modo AUTOMATICO, los parámetros determinan qué entradas son
    válidas: solo se aceptan los valores autorizados. En el modo
    PERSONALIZADO lo determina el verificador de entradas, por lo que
    se aceptan otros valores del tipo declarado.

    Un caso de rechazo nunca puede contener exactamente los valores
    autorizados.

    Args:
        contrato: Parámetros definidos para el incidente.
        pruebas: Casos de prueba definidos por el auditor.
        modo_verificacion: Modo de verificación de entradas.

    Raises:
        TypeError: Si los objetos recibidos no corresponden
            a los modelos esperados.
        ValueError: Si los casos son incompatibles con el
            contrato de entrada.
    """
    if not isinstance(contrato, ParametrosIncidente):
        raise TypeError(
            "El contrato de parámetros es inválido."
        )

    if not isinstance(pruebas, CasosPruebaIncidente):
        raise TypeError(
            "El conjunto de casos de prueba es inválido."
        )

    contrato = ParametrosIncidente.model_validate(
        contrato.model_dump()
    )
    pruebas = CasosPruebaIncidente.model_validate(
        pruebas.model_dump()
    )

    es_aceptable = (
        _cumple_contrato
        if modo_verificacion == "AUTOMATICO"
        else _admite_argumentos
    )

    for numero, caso in enumerate(pruebas.casos, start=1):
        if len(caso.argumentos) != len(contrato.parametros):
            raise ValueError(
                f"El caso {numero} no coincide con la "
                "cantidad de parámetros del incidente."
            )

        if caso.comportamiento_esperado == "ACEPTAR":
            if not es_aceptable(contrato, caso):
                raise ValueError(
                    f"El caso {numero} acepta valores "
                    "distintos de los autorizados."
                )

        elif _cumple_contrato(contrato, caso):
            raise ValueError(
                f"El caso {numero} rechaza los valores "
                "autorizados."
            )

    if {
        caso.comportamiento_esperado for caso in pruebas.casos
    } != {"ACEPTAR", "RECHAZAR"}:
        raise ValueError(
            "Se requiere un caso de aceptación y uno de rechazo."
        )

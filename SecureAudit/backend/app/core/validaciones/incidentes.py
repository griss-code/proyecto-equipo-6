"""
Validación de los datos de incidentes STRIDE de SecureAudit.

Utiliza un modelo de Pydantic para comprobar los tipos de datos,
las longitudes y los valores permitidos antes de procesar
una solicitud de creación de incidentes.

Se aplica validación estricta para evitar conversiones automáticas
de tipos y se rechazan los campos adicionales.

La identidad del auditor y la fecha de creación se determinan
desde el backend para impedir que el solicitante manipule
estos datos mediante el envío de campos adicionales.
"""

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


LONGITUD_MAXIMA_NOMBRE = 150
LONGITUD_MAXIMA_DESCRIPCION = 5000
LONGITUD_MAXIMA_OBJETIVO = 3000
LONGITUD_MAXIMA_SALIDA = 4096

# Valor máximo positivo del tipo SMALLINT de PostgreSQL.
ID_MAXIMO_CATEGORIA = 32767


class SolicitudCreacionIncidente(BaseModel):
    """
    Define los datos requeridos para registrar un incidente
    de seguridad dentro del catálogo STRIDE.

    La autorización del auditor y la existencia de la categoría
    se comprueban posteriormente en los componentes encargados
    de la lógica de negocio y la persistencia.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    nombre: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_NOMBRE,
    )

    descripcion: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_DESCRIPCION,
    )

    objetivo_remediacion: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_OBJETIVO,
    )

    salida_esperada: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_SALIDA,
    )

    modo_verificacion_entrada: Literal[
        "AUTOMATICO",
        "PERSONALIZADO",
    ]

    id_categoria: int = Field(
        gt=0,
        le=ID_MAXIMO_CATEGORIA,
    )

    @field_validator(
        "nombre",
        "descripcion",
        "objetivo_remediacion",
        mode="before",
    )
    @classmethod
    def normalizar_texto(cls, valor: object) -> str:
        """
        Elimina los espacios exteriores de los campos descriptivos
        antes de aplicar las restricciones de longitud.

        Args:
            valor: Contenido recibido desde el formulario.

        Returns:
            Texto sin espacios exteriores.

        Raises:
            ValueError: Si el valor recibido no es texto.
        """
        if not isinstance(valor, str):
            raise ValueError(
                "El valor proporcionado debe ser texto."
            )

        return valor.strip()

    @field_validator(
        "nombre",
        "descripcion",
        "objetivo_remediacion",
        "salida_esperada",
    )
    @classmethod
    def validar_caracteres_control(cls, valor: str) -> str:
        """
        Rechaza caracteres de control que podrían interferir
        con el procesamiento o almacenamiento de los datos.

        Se permiten los saltos de línea, retornos de carro
        y tabulaciones necesarios para representar contenido
        técnico en varias líneas.

        Args:
            valor: Texto que se desea comprobar.

        Returns:
            Texto que cumple las restricciones establecidas.

        Raises:
            ValueError: Si contiene caracteres de control
                no permitidos.
        """
        for caracter in valor:
            codigo = ord(caracter)

            if (
                codigo < 32
                and caracter not in ("\n", "\r", "\t")
            ) or 127 <= codigo <= 159:
                raise ValueError(
                    "El texto contiene caracteres de control "
                    "no permitidos."
                )

        return valor

    @field_validator("nombre")
    @classmethod
    def validar_nombre(cls, valor: str) -> str:
        """
        Comprueba que el nombre del incidente se encuentre
        contenido en una sola línea.

        Args:
            valor: Nombre del incidente.

        Returns:
            Nombre que cumple las restricciones establecidas.

        Raises:
            ValueError: Si contiene saltos de línea
                o tabulaciones.
        """
        if len(valor.splitlines()) > 1 or "\t" in valor:
            raise ValueError(
                "El nombre del incidente debe ocupar "
                "una sola línea."
            )

        return valor

    @field_validator("salida_esperada")
    @classmethod
    def validar_salida_esperada(cls, valor: str) -> str:
        """
        Comprueba que la salida esperada contenga al menos
        un carácter distinto de un espacio en blanco.

        Conserva los espacios y saltos de línea originales
        para permitir comparaciones posteriores con los
        resultados obtenidos durante la evaluación.

        Args:
            valor: Salida esperada definida por el auditor.

        Returns:
            Salida esperada sin modificar su contenido.

        Raises:
            ValueError: Si contiene únicamente espacios
                o caracteres de separación.
        """
        if not valor.strip():
            raise ValueError(
                "La salida esperada es obligatoria."
            )

        return valor
"""
Validación de los datos de inicio de sesión de SecureAudit.

Utiliza un modelo de Pydantic para comprobar los tipos de datos,
las longitudes y los caracteres permitidos antes de procesar
una solicitud de autenticación.

Se aplica validación estricta para evitar conversiones automáticas
de tipos y se rechazan los campos adicionales. Las contraseñas
y los tokens CAPTCHA se representan mediante SecretStr para
reducir su exposición accidental.
"""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
)


LONGITUD_MAXIMA_USUARIO = 50
LONGITUD_MAXIMA_CAPTCHA = 2048

# Letras minúsculas, números, puntos, guiones y guiones bajos.
PATRON_USUARIO = r"^[a-z0-9._-]+$"


class SolicitudAutenticacion(BaseModel):
    """
    Define los datos requeridos para iniciar sesión y establece
    las restricciones que debe cumplir cada campo.
    """

    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )

    nombre_usuario: str = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_USUARIO,
        pattern=PATRON_USUARIO,
    )

    contrasena: SecretStr = Field(
        min_length=1,
    )

    token_captcha: SecretStr = Field(
        min_length=1,
        max_length=LONGITUD_MAXIMA_CAPTCHA,
    )

    @field_validator("nombre_usuario", mode="before")
    @classmethod
    def normalizar_nombre_usuario(cls, valor: object) -> str:
        """
        Elimina los espacios exteriores del nombre de usuario
        antes de aplicar las restricciones del campo.

        Args:
            valor: Nombre de usuario recibido.

        Returns:
            Nombre de usuario sin espacios exteriores.

        Raises:
            ValueError: Si el valor recibido no es texto.
        """
        if not isinstance(valor, str):
            raise ValueError(
                "El nombre de usuario debe ser texto."
            )

        return valor.strip()

    @field_validator("token_captcha")
    @classmethod
    def validar_token_captcha(cls, token: SecretStr) -> SecretStr:
        """
        Comprueba que el token CAPTCHA contenga al menos
        un carácter distinto de un espacio en blanco.

        Args:
            token: Token recibido desde el formulario.

        Returns:
            Token que cumple las restricciones del campo.

        Raises:
            ValueError: Si el token contiene únicamente espacios.
        """
        if not token.get_secret_value().strip():
            raise ValueError("El token CAPTCHA es obligatorio.")

        return token
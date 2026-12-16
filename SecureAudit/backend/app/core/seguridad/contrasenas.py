"""
Protección y verificación de contraseñas de SecureAudit.

Utiliza el algoritmo Argon2id mediante la biblioteca pwdlib
para generar y verificar los hashes de las contraseñas.

Cada hash incorpora una sal aleatoria que permite obtener
resultados diferentes incluso cuando dos usuarios utilizan
la misma contraseña.
"""

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher


_codificador = PasswordHash((Argon2Hasher(),))


def generar_hash(contrasena: str) -> str:
    """
    Genera el hash de una contraseña mediante Argon2id.

    Args:
        contrasena: Contraseña proporcionada por el usuario.

    Returns:
        Hash que incluye el algoritmo, sus parámetros y la sal.

    Raises:
        ValueError: Si la contraseña está vacía o contiene
            únicamente espacios en blanco.
    """
    if not contrasena or contrasena.isspace():
        raise ValueError("La contraseña no puede estar vacía.")

    return _codificador.hash(contrasena)


def verificar_contrasena(contrasena: str, hash_guardado: str) -> bool:
    """
    Verifica una contraseña mediante el hash almacenado.

    Args:
        contrasena: Contraseña proporcionada por el usuario.
        hash_guardado: Hash recuperado de la base de datos.

    Returns:
        True si la contraseña coincide.
        False si la contraseña es incorrecta.
    """
    return _codificador.verify(contrasena, hash_guardado)
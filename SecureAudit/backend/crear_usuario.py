"""
Alta administrativa de usuarios de SecureAudit.

Permite crear una cuenta individual con rol Analista
o Auditor mediante una terminal interactiva.

La contraseña nunca se recibe como argumento, no se muestra
en pantalla y solo se almacena mediante su hash seguro.

Debe ejecutarse exclusivamente desde el servidor por una
persona autorizada para utilizar secureaudit_propietario.
"""

import argparse
import re
import sys
import warnings

from getpass import (
    GetPassWarning,
    getpass,
)

import psycopg

from app.core.seguridad.contrasenas import (
    generar_hash,
    verificar_contrasena,
)


LONGITUD_MINIMA_CONTRASENA = 15

LONGITUD_MAXIMA_USUARIO = 50

LONGITUD_MAXIMA_NOMBRE = 100

ROLES_PERMITIDOS = (
    "Analista",
    "Auditor",
)

PATRON_USUARIO = re.compile(
    r"[a-z0-9._-]{1,50}"
)


class AltaCancelada(Exception):
    """Representa una operación cancelada de forma segura."""


def validar_usuario(
    valor: str,
) -> str:
    """
    Valida el nombre de usuario.

    Args:
        valor: Nombre recibido.

    Returns:
        Nombre sin espacios exteriores.

    Raises:
        ValueError: Si incumple el contrato.
    """

    if not isinstance(valor, str):
        raise ValueError(
            "El nombre de usuario es inválido."
        )

    usuario = valor.strip()

    if not PATRON_USUARIO.fullmatch(usuario):
        raise ValueError(
            "El usuario debe contener entre 1 y 50 "
            "caracteres en minúsculas. Solo se permiten "
            "letras, números, punto, guion y guion bajo."
        )

    return usuario


def validar_nombre(
    valor: str,
) -> str:
    """
    Valida el nombre de la persona.

    Args:
        valor: Nombre completo recibido.

    Returns:
        Nombre sin espacios exteriores.

    Raises:
        ValueError: Si el nombre es inválido.
    """

    if not isinstance(valor, str):
        raise ValueError(
            "El nombre de la persona es inválido."
        )

    nombre = valor.strip()

    if (
        not nombre
        or len(nombre) > LONGITUD_MAXIMA_NOMBRE
        or not nombre.isprintable()
    ):
        raise ValueError(
            "El nombre debe contener entre 1 y 100 "
            "caracteres imprimibles."
        )

    return nombre


def seleccionar_rol(
    valor: str | None,
) -> str:
    """
    Recupera uno de los dos roles autorizados.

    Args:
        valor: Rol proporcionado mediante argumentos
            o None para solicitarlo interactivamente.

    Returns:
        Nombre exacto del rol.

    Raises:
        ValueError: Si la selección es inválida.
    """

    if valor is not None:
        if valor not in ROLES_PERMITIDOS:
            raise ValueError(
                "El rol debe ser Analista o Auditor."
            )

        return valor

    print("\nROLES DISPONIBLES")
    print("1. Analista")
    print("2. Auditor")

    seleccion = input(
        "\nSelecciona el rol [1-2]: "
    ).strip()

    correspondencia = {
        "1": "Analista",
        "2": "Auditor",
    }

    if seleccion not in correspondencia:
        raise ValueError(
            "La selección del rol es inválida."
        )

    return correspondencia[seleccion]


def pedir_contrasena(
    usuario: str,
    nombre: str,
) -> str:
    """
    Solicita, confirma y protege la contraseña.

    Args:
        usuario: Nombre de la cuenta.
        nombre: Nombre de la persona.

    Returns:
        Hash verificado de la contraseña.

    Raises:
        AltaCancelada: Si el hash no puede comprobarse.
    """

    while True:
        contrasena = getpass(
            f"Nueva contraseña para {usuario}: "
        )

        if (
            len(contrasena)
            < LONGITUD_MINIMA_CONTRASENA
            or contrasena.isspace()
        ):
            print(
                "Utiliza al menos "
                f"{LONGITUD_MINIMA_CONTRASENA} "
                "caracteres y evita contraseñas vacías."
            )

            continue

        if contrasena.casefold() in {
            usuario.casefold(),
            nombre.casefold(),
        }:
            print(
                "La contraseña no puede ser igual "
                "al usuario o al nombre."
            )

            continue

        confirmacion = getpass(
            "Confirma la contraseña: "
        )

        if contrasena != confirmacion:
            print(
                "Las contraseñas no coinciden."
            )

            continue

        hash_contrasena = generar_hash(
            contrasena
        )

        if not verificar_contrasena(
            contrasena,
            hash_contrasena,
        ):
            raise AltaCancelada(
                "No fue posible verificar "
                "la contraseña generada."
            )

        return hash_contrasena


def obtener_rol(
    conexion: psycopg.Connection,
    rol: str,
) -> int:
    """
    Recupera el identificador real del rol.

    Args:
        conexion: Conexión administrativa.
        rol: Rol seleccionado.

    Returns:
        Identificador de PostgreSQL.

    Raises:
        AltaCancelada: Si el rol no existe.
    """

    fila = conexion.execute(
        """
        SELECT id_rol
        FROM public.rol
        WHERE nombre = %s
        """,
        (rol,),
    ).fetchone()

    if fila is None:
        raise AltaCancelada(
            "El rol seleccionado no existe "
            "en PostgreSQL."
        )

    return fila[0]


def comprobar_disponibilidad(
    conexion: psycopg.Connection,
    usuario: str,
) -> None:
    """
    Comprueba que el usuario no esté registrado.

    Args:
        conexion: Conexión administrativa.
        usuario: Nombre que se desea registrar.

    Raises:
        AltaCancelada: Si la cuenta ya existe.
    """

    fila = conexion.execute(
        """
        SELECT id_usuario
        FROM public.usuario
        WHERE nombre_usuario = %s
        """,
        (usuario,),
    ).fetchone()

    if fila is not None:
        raise AltaCancelada(
            "El nombre de usuario ya está registrado."
        )


def registrar_usuario(
    conexion: psycopg.Connection,
    usuario: str,
    nombre: str,
    rol: str,
    id_rol: int,
    hash_contrasena: str,
) -> int:
    """
    Registra y verifica una cuenta transaccionalmente.

    Args:
        conexion: Conexión administrativa.
        usuario: Nombre de acceso.
        nombre: Nombre de la persona.
        rol: Nombre del rol.
        id_rol: Identificador del rol.
        hash_contrasena: Hash previamente verificado.

    Returns:
        Identificador generado por PostgreSQL.

    Raises:
        AltaCancelada: Si la verificación posterior falla.
        psycopg.Error: Si PostgreSQL rechaza la operación.
    """

    with conexion.transaction():
        conexion.execute(
            "SET LOCAL lock_timeout = '5s'"
        )

        fila = conexion.execute(
            """
            INSERT INTO public.usuario (
                nombre_usuario,
                nombre,
                id_rol,
                hash_contrasena
            )
            VALUES (%s, %s, %s, %s)
            RETURNING id_usuario
            """,
            (
                usuario,
                nombre,
                id_rol,
                hash_contrasena,
            ),
        ).fetchone()

        if fila is None:
            raise AltaCancelada(
                "PostgreSQL no devolvió "
                "el identificador de la cuenta."
            )

        id_usuario = fila[0]

        verificacion = conexion.execute(
            """
            SELECT
                u.nombre_usuario,
                u.nombre,
                r.nombre
            FROM public.usuario AS u
            JOIN public.rol AS r
              ON r.id_rol = u.id_rol
            WHERE u.id_usuario = %s
            """,
            (id_usuario,),
        ).fetchone()

        esperado = (
            usuario,
            nombre,
            rol,
        )

        if verificacion != esperado:
            raise AltaCancelada(
                "La cuenta registrada no coincide "
                "con la identidad solicitada."
            )

    return id_usuario


def obtener_argumentos() -> argparse.Namespace:
    """
    Procesa las opciones de ejecución.

    Returns:
        Argumentos autorizados.
    """

    analizador = argparse.ArgumentParser(
        description=__doc__,
    )

    analizador.add_argument(
        "--usuario",
        help=(
            "Nombre de acceso en minúsculas. "
            "Si se omite, se solicitará."
        ),
    )

    analizador.add_argument(
        "--nombre",
        help=(
            "Nombre completo. "
            "Si se omite, se solicitará."
        ),
    )

    analizador.add_argument(
        "--rol",
        choices=ROLES_PERMITIDOS,
        help=(
            "Rol autorizado. "
            "Si se omite, se mostrará un menú."
        ),
    )

    return analizador.parse_args()


def main() -> None:
    """
    Coordina el alta administrativa de una cuenta.
    """

    if not sys.stdin.isatty():
        raise AltaCancelada(
            "Ejecuta el programa desde "
            "una terminal interactiva."
        )

    warnings.simplefilter(
        "error",
        GetPassWarning,
    )

    argumentos = obtener_argumentos()

    usuario = validar_usuario(
        argumentos.usuario
        if argumentos.usuario is not None
        else input("Nombre de usuario: ")
    )

    nombre = validar_nombre(
        argumentos.nombre
        if argumentos.nombre is not None
        else input("Nombre completo: ")
    )

    rol = seleccionar_rol(
        argumentos.rol
    )

    print("\nCUENTA SOLICITADA")
    print(f"Usuario: {usuario}")
    print(f"Nombre:  {nombre}")
    print(f"Rol:     {rol}")

    confirmacion = input(
        "\nEscribe CREAR para continuar: "
    ).strip()

    if confirmacion != "CREAR":
        raise AltaCancelada(
            "Operación cancelada sin cambios."
        )

    contrasena_postgresql = getpass(
        "Contraseña PostgreSQL "
        "de secureaudit_propietario: "
    )

    with psycopg.connect(
        host="127.0.0.1",
        port=5432,
        dbname="secureaudit",
        user="secureaudit_propietario",
        password=contrasena_postgresql,
        sslmode="require",
        connect_timeout=5,
        autocommit=True,
    ) as conexion:
        id_rol = obtener_rol(
            conexion,
            rol,
        )

        comprobar_disponibilidad(
            conexion,
            usuario,
        )

        hash_contrasena = pedir_contrasena(
            usuario,
            nombre,
        )

        id_usuario = registrar_usuario(
            conexion=conexion,
            usuario=usuario,
            nombre=nombre,
            rol=rol,
            id_rol=id_rol,
            hash_contrasena=hash_contrasena,
        )

    print("\nCUENTA CREADA CORRECTAMENTE")
    print(f"ID:      {id_usuario}")
    print(f"Usuario: {usuario}")
    print(f"Nombre:  {nombre}")
    print(f"Rol:     {rol}")


if __name__ == "__main__":
    try:
        main()

    except AltaCancelada as error:
        sys.exit(str(error))

    except ValueError as error:
        sys.exit(str(error))

    except (
        EOFError,
        KeyboardInterrupt,
        GetPassWarning,
    ):
        sys.exit(
            "Operación interrumpida. "
            "Comprueba los registros antes de repetir."
        )

    except psycopg.errors.UniqueViolation:
        sys.exit(
            "El nombre de usuario ya existe. "
            "La transacción fue revertida."
        )

    except psycopg.Error as error:
        sys.exit(
            "Error de PostgreSQL "
            f"({type(error).__name__}). "
            "No se confirmó el alta."
        )
        
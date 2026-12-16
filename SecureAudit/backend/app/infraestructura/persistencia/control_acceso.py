"""
Persistencia de los intentos fallidos de inicio de sesión.

Los contadores se conservan en PostgreSQL para que los bloqueos
continúen después de reiniciar la API o el servidor. La capa de
servicios controla las transacciones.
"""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.seguridad.bloqueos import INACTIVIDAD, Ambito, Contador


MAXIMO_LIMPIEZA = 200

# La actualización sin cambios bloquea la fila existente hasta el
# final de la transacción: los intentos simultáneos se ordenan.
BLOQUEAR_CONTADOR = text("""
    INSERT INTO public.control_acceso AS c (
        ambito, clave, fallos, ultimo_fallo
    )
    VALUES (:ambito, :clave, 0, :ahora)
    ON CONFLICT (ambito, clave) DO UPDATE SET fallos = c.fallos
    RETURNING c.fallos, c.ultimo_fallo, c.bloqueado_hasta
""")

CONSULTAR_CONTADOR = text("""
    SELECT fallos, ultimo_fallo, bloqueado_hasta
    FROM public.control_acceso
    WHERE ambito = :ambito AND clave = :clave
""")

GUARDAR_CONTADOR = text("""
    UPDATE public.control_acceso
    SET fallos = :fallos,
        ultimo_fallo = :ultimo_fallo,
        bloqueado_hasta = :bloqueado_hasta,
        rechazo_registrado = FALSE
    WHERE ambito = :ambito AND clave = :clave
""")

# Solo retira el bloqueo que activó el propio intento.
DESCONTAR_FALLO = text("""
    UPDATE public.control_acceso
    SET fallos = GREATEST(fallos - 1, 0),
        bloqueado_hasta = CASE
            WHEN bloqueado_hasta = CAST(:bloqueo AS timestamptz)
            THEN NULL
            ELSE bloqueado_hasta
        END
    WHERE ambito = :ambito AND clave = :clave
""")

ELIMINAR_CONTADOR = text("""
    DELETE FROM public.control_acceso
    WHERE ambito = :ambito AND clave = :clave
""")

MARCAR_RECHAZO = text("""
    UPDATE public.control_acceso
    SET rechazo_registrado = TRUE
    WHERE ambito = :ambito
      AND clave = :clave
      AND bloqueado_hasta > :ahora
      AND NOT rechazo_registrado
""")

# Omite las filas en uso para no esperar a otros intentos.
ELIMINAR_EXPIRADOS = text("""
    DELETE FROM public.control_acceso
    WHERE (ambito, clave) IN (
        SELECT ambito, clave
        FROM public.control_acceso
        WHERE GREATEST(ultimo_fallo, bloqueado_hasta) <= :limite
        LIMIT :maximo
        FOR UPDATE SKIP LOCKED
    )
""")


def _identificar(ambito: Ambito, clave: str) -> dict[str, str]:
    """Construye los parámetros que identifican a un contador."""
    return {"ambito": ambito.value, "clave": clave}


def bloquear_contador(
    conexion: Connection,
    ambito: Ambito,
    clave: str,
    ahora: datetime,
) -> Contador:
    """
    Recupera un contador y lo reserva para la transacción activa.

    Para evitar interbloqueos, los contadores de un intento deben
    solicitarse siempre en el mismo orden.
    """
    registro = conexion.execute(
        BLOQUEAR_CONTADOR,
        {**_identificar(ambito, clave), "ahora": ahora},
    ).mappings().one()

    return Contador(**registro)


def consultar_contador(
    conexion: Connection,
    ambito: Ambito,
    clave: str,
) -> Contador | None:
    """Consulta un contador sin reservarlo."""
    registro = conexion.execute(
        CONSULTAR_CONTADOR,
        _identificar(ambito, clave),
    ).mappings().one_or_none()

    return None if registro is None else Contador(**registro)


def guardar_contador(
    conexion: Connection,
    ambito: Ambito,
    clave: str,
    contador: Contador,
) -> None:
    """Actualiza un contador reservado por la transacción."""
    conexion.execute(GUARDAR_CONTADOR, {
        **_identificar(ambito, clave),
        "fallos": contador.fallos,
        "ultimo_fallo": contador.ultimo_fallo,
        "bloqueado_hasta": contador.bloqueado_hasta,
    })


def descontar_fallo(
    conexion: Connection,
    ambito: Ambito,
    clave: str,
    bloqueo: datetime | None,
) -> None:
    """Deshace un intento que finalmente no resultó fallido."""
    conexion.execute(DESCONTAR_FALLO, {
        **_identificar(ambito, clave),
        "bloqueo": bloqueo,
    })


def eliminar_contador(
    conexion: Connection,
    ambito: Ambito,
    clave: str,
) -> None:
    """Reinicia un contador."""
    conexion.execute(ELIMINAR_CONTADOR, _identificar(ambito, clave))


def marcar_rechazo(
    conexion: Connection,
    ambito: Ambito,
    clave: str,
    ahora: datetime,
) -> bool:
    """
    Indica si es el primer rechazo del bloqueo vigente.

    Permite registrar un solo evento por bloqueo, para que las
    solicitudes repetidas no saturen la bitácora.
    """
    return conexion.execute(
        MARCAR_RECHAZO,
        {**_identificar(ambito, clave), "ahora": ahora},
    ).rowcount == 1


def eliminar_expirados(conexion: Connection, ahora: datetime) -> None:
    """Elimina un lote de contadores sin actividad en 24 horas."""
    conexion.execute(ELIMINAR_EXPIRADOS, {
        "limite": ahora - INACTIVIDAD,
        "maximo": MAXIMO_LIMPIEZA,
    })

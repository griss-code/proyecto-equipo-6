"""
Definición y validación de eventos de auditoría de SecureAudit.

Establece la estructura de los eventos registrados en la
bitácora para identificar la acción realizada, el recurso
involucrado, el resultado, el usuario, la dirección IP de
origen y la fecha y hora del evento.

Se utilizan enumeraciones StrEnum para mantener la consistencia
de los registros y modelos de Pydantic para validar los datos
antes de su almacenamiento en PostgreSQL.

Se restringe la modificación de los eventos una vez creados
y se rechazan los campos adicionales que no forman parte
de la estructura definida.
"""

from datetime import datetime, timezone
from enum import StrEnum
from ipaddress import IPv4Address, IPv6Address

from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class Accion(StrEnum):
    """Acciones que pueden registrarse en la bitácora."""

    INICIO_SESION = "INICIO_SESION"
    CIERRE_SESION = "CIERRE_SESION"

    CONSULTA_CATALOGO = "CONSULTA_CATALOGO"
    CREACION_INCIDENTE = "CREACION_INCIDENTE"
    SUPERVISION_INCIDENTES = "SUPERVISION_INCIDENTES"

    ENVIO_SOLUCION = "ENVIO_SOLUCION"
    EVALUACION_SOLUCION = "EVALUACION_SOLUCION"
    EJECUCION_SOLUCION = "EJECUCION_SOLUCION"
    SUPERVISION_SOLUCIONES = "SUPERVISION_SOLUCIONES"

    CONSULTA_EVALUACIONES_PROPIAS = "CONSULTA_EVALUACIONES_PROPIAS"

    GENERACION_REPORTE = "GENERACION_REPORTE"


class TipoRecurso(StrEnum):
    """Recursos sobre los que se realizan las acciones."""

    AUTENTICACION = "AUTENTICACION"
    INCIDENTE = "INCIDENTE"
    SOLUCION = "SOLUCION"
    EVALUACION = "EVALUACION"
    REPORTE = "REPORTE"


class Resultado(StrEnum):
    """Resultados permitidos para los eventos de auditoría."""

    EXITOSO = "EXITOSO"
    FALLIDO = "FALLIDO"
    CREDENCIALES_INVALIDAS = "CREDENCIALES_INVALIDAS"
    CAPTCHA_INVALIDO = "CAPTCHA_INVALIDO"
    BLOQUEO_ACTIVADO = "BLOQUEO_ACTIVADO"
    INTENTO_BLOQUEADO = "INTENTO_BLOQUEADO"
    DATOS_INVALIDOS = "DATOS_INVALIDOS"
    ACCESO_DENEGADO = "ACCESO_DENEGADO"
    ERROR_SERVICIO = "ERROR_SERVICIO"


def obtener_fecha_actual() -> datetime:
    """
    Obtiene la fecha y hora actual en UTC.

    Se utiliza UTC para mantener una referencia temporal
    uniforme en los registros de auditoría.

    Returns:
        Fecha y hora actual con información de zona horaria.
    """
    return datetime.now(timezone.utc)


class EventoAuditoria(BaseModel):
    """
    Representa un evento de auditoría de SecureAudit.

    Valida los datos del evento antes de enviarlos al
    componente de persistencia para su almacenamiento
    en la tabla bitacora_eventos.
    """

    model_config = ConfigDict(
        # Rechaza campos adicionales.
        extra="forbid",

        # Impide modificar el evento después de su creación.
        frozen=True,

        # Oculta los valores recibidos en errores de validación.
        hide_input_in_errors=True,
    )

    accion: Accion
    tipo_recurso: TipoRecurso
    resultado: Resultado

    # Los identificadores deben ser positivos cuando se proporcionan.
    id_usuario: PositiveInt | None = None
    id_recurso: PositiveInt | None = None

    direccion_ip: IPv4Address | IPv6Address | None = None

    fecha_hora: datetime = Field(
        default_factory=obtener_fecha_actual
    )
"""
API de recepción y supervisión de soluciones de SecureAudit.

Permite a los analistas enviar un archivo Python asociado
a un incidente publicado y al auditor consultar las soluciones
recibidas, su código fuente y sus resultados.

La identidad y el permiso se comprueban antes de recibir
el cuerpo multipart. El servicio de negocio repite la
autorización antes de registrar la solución.

Se aplican límites al tamaño declarado y real, al número
de archivos y a los campos permitidos.
"""

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    Request,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    PositiveInt,
)

from python_multipart.exceptions import (
    MultipartParseError,
)

from starlette.concurrency import (
    run_in_threadpool,
)

from starlette.datastructures import (
    FormData,
    UploadFile,
)

from starlette.exceptions import (
    HTTPException as ErrorHTTP,
)

from starlette.formparsers import (
    MultiPartException,
)

from app.api.autenticacion import (
    COOKIE,
    SIN_CACHE,
    comprobar_solicitud,
    obtener_ip,
)

from app.api.evaluaciones import (
    EvaluacionPublica,
    IdSolucion,
)

from app.core.configuracion import configuracion

from app.core.validaciones.archivos import (
    MAXIMO_BYTES_SCRIPT,
)

from app.infraestructura.persistencia.conexion import (
    motor,
)

from app.infraestructura.persistencia.incidentes import (
    ID_MAXIMO_BIGINT,
    LIMITE_MAXIMO,
    LIMITE_PREDETERMINADO,
)

from app.infraestructura.sonarqube.consulta import (
    ResultadoSonarQube,
)

from app.servicios.autenticacion.preautorizacion import (
    preautorizar_envio_solucion,
)

from app.servicios.soluciones.enviar_solucion import (
    ArchivoSolucion,
    enviar_solucion,
)

from app.servicios.soluciones.supervisar_soluciones import (
    EstadoCodigo,
    supervisar_analisis,
    supervisar_solucion,
    supervisar_soluciones,
)


# Un archivo de 256 KiB más las cabeceras multipart.
MAXIMO_BYTES_SOLICITUD = 512 * 1024

MAXIMO_ARCHIVOS = 1

MAXIMO_CAMPOS = 0

CAMPO_SOLUCION = "solucion"

CAMPOS_OBLIGATORIOS = frozenset({
    CAMPO_SOLUCION,
})

CAMPOS_PERMITIDOS = CAMPOS_OBLIGATORIOS


class SolucionCreada(BaseModel):
    """
    Respuesta mínima después de registrar una solución.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
    )

    id_solucion: PositiveInt


class SolucionSupervisada(EvaluacionPublica):
    """Estado de una solución con el nombre de su analista."""

    analista: str


class DetalleSupervisado(BaseModel):
    """Información de una solución que puede recibir el auditor."""

    model_config = ConfigDict(from_attributes=True)

    evaluacion: SolucionSupervisada
    sha256: str
    estado_codigo: EstadoCodigo
    codigo: str | None


router = APIRouter(
    prefix="/api",
    tags=["Soluciones"],
    dependencies=[
        Depends(comprobar_solicitud),
    ],
)


def _direccion_ip(
    request: Request,
) -> str | None:
    """
    Recupera la dirección IP validada del cliente.

    Args:
        request: Solicitud HTTP recibida.

    Returns:
        Dirección IP textual o None.
    """

    direccion = obtener_ip(request)

    if direccion is None:
        return None

    return str(direccion)


def _error_validacion() -> HTTPException:
    """
    Construye una respuesta genérica de validación.

    Returns:
        Excepción HTTP 422.
    """

    return HTTPException(
        status_code=422,
        detail="Datos de solicitud inválidos.",
        headers=SIN_CACHE,
    )


def _error_tamano() -> HTTPException:
    """
    Construye una respuesta por exceso de tamaño.

    Returns:
        Excepción HTTP 413.
    """

    return HTTPException(
        status_code=413,
        detail="La solicitud supera el tamaño permitido.",
        headers=SIN_CACHE,
    )


def _validar_tipo_contenido(
    request: Request,
) -> None:
    """
    Comprueba que exista una sola cabecera multipart.

    Args:
        request: Solicitud HTTP recibida.

    Raises:
        HTTPException: Si el tipo es inválido.
    """

    tipos = request.headers.getlist(
        "content-type"
    )

    if len(tipos) != 1:
        raise HTTPException(
            status_code=415,
            detail="Se requiere multipart/form-data.",
            headers=SIN_CACHE,
        )

    tipo_principal = (
        tipos[0]
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    if tipo_principal != "multipart/form-data":
        raise HTTPException(
            status_code=415,
            detail="Se requiere multipart/form-data.",
            headers=SIN_CACHE,
        )


def _obtener_longitud(
    request: Request,
) -> int | None:
    """
    Recupera y valida Content-Length.

    Args:
        request: Solicitud HTTP recibida.

    Returns:
        Tamaño declarado o None.

    Raises:
        HTTPException: Si la cabecera es inválida
            o supera el límite.
    """

    longitudes = request.headers.getlist(
        "content-length"
    )

    if len(longitudes) > 1:
        raise _error_validacion()

    if not longitudes:
        return None

    valor = longitudes[0]

    if (
        not valor.isascii()
        or not valor.isdecimal()
    ):
        raise _error_validacion()

    try:
        longitud = int(valor)

    except ValueError:
        raise _error_validacion() from None

    if longitud > MAXIMO_BYTES_SOLICITUD:
        raise _error_tamano()

    return longitud


async def _recibir_cuerpo(
    request: Request,
    longitud_declarada: int | None,
) -> bytes:
    """
    Recibe el cuerpo comprobando el tamaño efectivo.

    Args:
        request: Solicitud HTTP recibida.
        longitud_declarada: Tamaño indicado por el cliente.

    Returns:
        Cuerpo limitado de la solicitud.

    Raises:
        HTTPException: Si el cuerpo está vacío, excede
            el límite o no coincide con Content-Length.
    """

    cuerpo = bytearray()

    async for fragmento in request.stream():
        if (
            len(cuerpo) + len(fragmento)
            > MAXIMO_BYTES_SOLICITUD
        ):
            raise _error_tamano()

        cuerpo.extend(fragmento)

    if not cuerpo:
        raise _error_validacion()

    if (
        longitud_declarada is not None
        and len(cuerpo) != longitud_declarada
    ):
        raise _error_validacion()

    return bytes(cuerpo)


async def _analizar_formulario(
    request: Request,
    cuerpo: bytes,
) -> FormData:
    """
    Procesa el cuerpo previamente limitado.

    Args:
        request: Solicitud HTTP original.
        cuerpo: Contenido multipart limitado.

    Returns:
        Formulario procesado.

    Raises:
        HTTPException: Si el multipart es inválido.
    """

    entregado = False

    async def recibir():
        """Entrega una sola vez el cuerpo limitado."""

        nonlocal entregado

        if entregado:
            return {
                "type": "http.request",
                "body": b"",
                "more_body": False,
            }

        entregado = True

        return {
            "type": "http.request",
            "body": cuerpo,
            "more_body": False,
        }

    solicitud_limitada = Request(
        request.scope,
        receive=recibir,
    )

    try:
        return await solicitud_limitada.form(
            max_files=MAXIMO_ARCHIVOS,
            max_fields=MAXIMO_CAMPOS,
            max_part_size=MAXIMO_BYTES_SOLICITUD,
        )

    except (
        MultipartParseError,
        MultiPartException,
        UnicodeDecodeError,
    ):
        raise _error_validacion() from None

    except ErrorHTTP as error:
        if error.status_code == 400:
            raise _error_validacion() from None

        raise


async def _recibir_formulario(
    request: Request,
) -> FormData:
    """
    Recibe un formulario multipart limitado.

    Args:
        request: Solicitud HTTP recibida.

    Returns:
        Formulario procesado.
    """

    _validar_tipo_contenido(request)

    longitud = _obtener_longitud(request)

    cuerpo = await _recibir_cuerpo(
        request,
        longitud,
    )

    return await _analizar_formulario(
        request,
        cuerpo,
    )


def _validar_campos(
    formulario: FormData,
) -> None:
    """
    Rechaza campos ausentes, desconocidos o duplicados.

    Args:
        formulario: Formulario recibido.

    Raises:
        HTTPException: Si la estructura es inválida.
    """

    nombres = [
        nombre
        for nombre, _ in formulario.multi_items()
    ]

    campos = set(nombres)

    if len(nombres) != len(campos):
        raise _error_validacion()

    if not CAMPOS_OBLIGATORIOS.issubset(
        campos
    ):
        raise _error_validacion()

    if not campos.issubset(
        CAMPOS_PERMITIDOS
    ):
        raise _error_validacion()


async def _obtener_solucion(
    formulario: FormData,
) -> ArchivoSolucion:
    """
    Recupera el archivo proporcionado por el analista.

    Args:
        formulario: Formulario recibido.

    Returns:
        Archivo con nombre y contenido originales.

    Raises:
        HTTPException: Si el archivo es inválido,
            está vacío o supera el límite.
    """

    archivo = formulario.get(
        CAMPO_SOLUCION
    )

    if not isinstance(
        archivo,
        UploadFile,
    ):
        raise _error_validacion()

    if not archivo.filename:
        raise _error_validacion()

    if (
        archivo.size is not None
        and archivo.size > MAXIMO_BYTES_SCRIPT
    ):
        raise _error_tamano()

    contenido = await archivo.read(
        MAXIMO_BYTES_SCRIPT + 1
    )

    if len(contenido) > MAXIMO_BYTES_SCRIPT:
        raise _error_tamano()

    if not contenido:
        raise _error_validacion()

    return ArchivoSolucion(
        nombre=archivo.filename,
        contenido=contenido,
    )


@router.post(
    "/incidentes/{id_incidente}/soluciones",
    response_model=SolucionCreada,
    status_code=201,
    summary="Enviar una solución para un incidente",
    responses={
        401: {
            "description": "Sesión inválida o expirada",
        },
        403: {
            "description": "Operación no autorizada",
        },
        404: {
            "description": "Incidente inexistente",
        },
        409: {
            "description": "Incidente ya solucionado",
        },
        413: {
            "description": "Solicitud demasiado grande",
        },
        415: {
            "description": "Tipo de contenido inválido",
        },
        422: {
            "description": "Datos inválidos",
        },
        503: {
            "description": "Servicio no disponible",
        },
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": [
                            CAMPO_SOLUCION,
                        ],
                        "properties": {
                            CAMPO_SOLUCION: {
                                "type": "string",
                                "format": "binary",
                            },
                        },
                    },
                },
            },
        },
    },
)
async def registrar_nueva_solucion(
    request: Request,
    id_incidente: Annotated[
        int,
        Path(
            ge=1,
            le=ID_MAXIMO_BIGINT,
            description=(
                "Identificador numérico del incidente"
            ),
        ),
    ],
) -> SolucionCreada:
    """
    Recibe una solución asociada a un incidente.

    La autorización se comprueba antes de leer el cuerpo.
    Después de validar el multipart, el servicio realiza
    nuevamente la autorización y registra la solución.

    Args:
        request: Solicitud multipart recibida.
        id_incidente: Incidente seleccionado.

    Returns:
        Identificador de la solución registrada.
    """

    token = request.cookies.get(COOKIE)

    direccion_ip = _direccion_ip(request)

    # Evita procesar archivos de usuarios no autorizados.
    await run_in_threadpool(
        preautorizar_envio_solucion,
        motor,
        token,
        direccion_ip=direccion_ip,
    )

    formulario = await _recibir_formulario(
        request,
    )

    try:
        _validar_campos(formulario)

        archivo = await _obtener_solucion(
            formulario,
        )

    finally:
        await formulario.close()

    try:
        id_solucion = await run_in_threadpool(
            enviar_solucion,
            motor,
            token,
            id_incidente,
            archivo,
            direccion_ip=direccion_ip,
        )

    except (
        TypeError,
        ValueError,
    ):
        raise _error_validacion() from None

    return SolucionCreada(
        id_solucion=id_solucion,
    )


@router.get(
    "/soluciones",
    response_model=list[SolucionSupervisada],
    summary="Supervisar las soluciones recibidas",
)
def obtener_soluciones(
    request: Request,
    limite: Annotated[
        int,
        Query(ge=1, le=LIMITE_MAXIMO),
    ] = LIMITE_PREDETERMINADO,
    desplazamiento: Annotated[
        int,
        Query(ge=0, le=ID_MAXIMO_BIGINT),
    ] = 0,
):
    """Recupera las soluciones de todos los analistas."""
    return supervisar_soluciones(
        motor,
        request.cookies.get(COOKIE),
        limite,
        desplazamiento,
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/soluciones/{id_solucion}",
    response_model=DetalleSupervisado,
    summary="Supervisar una solución y su código fuente",
)
def obtener_solucion(
    request: Request,
    id_solucion: IdSolucion,
):
    """Recupera el estado, la huella y el código de una solución."""
    return supervisar_solucion(
        motor,
        request.cookies.get(COOKIE),
        id_solucion,
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/soluciones/{id_solucion}/analisis",
    response_model=ResultadoSonarQube | None,
    summary="Supervisar las métricas y hallazgos de una solución",
)
def obtener_analisis_solucion(
    request: Request,
    id_solucion: IdSolucion,
):
    """Recupera los resultados de SonarQube, si están disponibles."""
    return supervisar_analisis(
        motor,
        request.cookies.get(COOKIE),
        id_solucion,
        configuracion.SONAR_URL,
        configuracion.SONAR_TOKEN_CONSULTA,
        direccion_ip=_direccion_ip(request),
    )

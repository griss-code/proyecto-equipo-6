"""
API del catálogo de incidentes STRIDE de SecureAudit.

Proporciona las rutas HTTP necesarias para consultar las
categorías STRIDE, recuperar incidentes y registrar nuevos
escenarios mediante formularios multipart/form-data.

Se implementa una comprobación anticipada de identidad
y permisos antes de procesar las solicitudes de creación.

La autorización definitiva permanece en la capa de servicios.

Se establecen restricciones sobre el tamaño de las solicitudes,
la cantidad de archivos y los campos admitidos.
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

from pydantic import ValidationError

from python_multipart.exceptions import MultipartParseError

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException as ErrorHTTP
from starlette.formparsers import MultiPartException

from app.api.autenticacion import (
    COOKIE,
    SIN_CACHE,
    comprobar_solicitud,
    obtener_ip,
)

from app.core.validaciones.archivos import (
    MAXIMO_BYTES_SCRIPT,
)

from app.core.validaciones.incidentes import (
    SolicitudCreacionIncidente,
)

from app.core.validaciones.parametros import (
    ParametrosIncidente,
)

from app.core.validaciones.casos_prueba import (
    CasosPruebaIncidente,
)

from app.infraestructura.persistencia.conexion import (
    motor,
)

from app.infraestructura.persistencia.categorias import (
    CategoriaStride,
)

from app.infraestructura.persistencia.incidentes import (
    ID_MAXIMO_BIGINT,
    LIMITE_MAXIMO,
    LIMITE_PREDETERMINADO,
    ResumenIncidente,
)

from app.servicios.autenticacion.preautorizacion import (
    preautorizar_creacion_incidente,
)

from app.servicios.catalogo_stride.consultar_catalogo import (
    DetalleIncidente,
    consultar_categorias,
    consultar_catalogo,
    consultar_incidente,
)

from app.servicios.catalogo_stride.crear_incidente import (
    ArchivoRecibido,
    ScriptsIncidente,
    IncidenteCreado,
    crear_incidente,
)


# Límite global de recepción del formulario.
MAXIMO_BYTES_SOLICITUD = 4 * 1024 * 1024

# Límites de archivos y campos de texto.
MAXIMO_ARCHIVOS = 3
MAXIMO_CAMPOS = 3


CAMPOS_OBLIGATORIOS = frozenset({
    "incidente",
    "parametros",
    "casos_prueba",
    "inicializacion",
    "verificacion_final",
})


CAMPOS_PERMITIDOS = CAMPOS_OBLIGATORIOS | {
    "verificacion_entrada",
}


router = APIRouter(
    prefix="/api",
    tags=["Catálogo STRIDE"],
    dependencies=[Depends(comprobar_solicitud)],
)


def _direccion_ip(request: Request) -> str | None:
    """
    Recupera la dirección IP del cliente.

    Args:
        request: Solicitud HTTP recibida.

    Returns:
        Dirección IP validada en formato de texto o None.
    """

    direccion = obtener_ip(request)

    return str(direccion) if direccion is not None else None


def _error_validacion() -> HTTPException:
    """
    Construye una respuesta de validación genérica.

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


async def _recibir_formulario(
    request: Request,
) -> FormData:
    """
    Recibe y procesa un formulario multipart limitado.

    Comprueba el tamaño declarado y los bytes realmente
    recibidos antes de realizar el análisis multipart.

    Args:
        request: Solicitud HTTP recibida.

    Returns:
        Formulario procesado.

    Raises:
        HTTPException: Si el formulario es incompatible,
            excesivo o presenta una estructura inválida.
    """

    tipos = request.headers.getlist("content-type")

    if len(tipos) != 1:

        raise HTTPException(
            status_code=415,
            detail="Se requiere multipart/form-data.",
            headers=SIN_CACHE,
        )

    tipo_contenido = tipos[0]

    tipo_principal = (
        tipo_contenido.split(";", 1)[0].strip().lower()
    )

    if tipo_principal != "multipart/form-data":

        raise HTTPException(
            status_code=415,
            detail="Se requiere multipart/form-data.",
            headers=SIN_CACHE,
        )

    longitudes = request.headers.getlist(
        "content-length"
    )

    if len(longitudes) > 1:
        raise _error_validacion()

    if longitudes:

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

    # Comprobar el tamaño real de la solicitud.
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

    if longitudes and len(cuerpo) != longitud:
        raise _error_validacion()

    entregado = False

    async def recibir():
        """Entrega al analizador el contenido previamente limitado."""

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
            "body": bytes(cuerpo),
            "more_body": False,
        }

    solicitud_limitada = Request(
        request.scope,
        receive=recibir,
    )

    try:

        formulario = await solicitud_limitada.form(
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

    return formulario


def _validar_campos(
    formulario: FormData,
) -> None:
    """
    Comprueba los campos autorizados del formulario.

    Rechaza campos desconocidos, duplicados y ausentes.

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

    if not CAMPOS_OBLIGATORIOS.issubset(campos):
        raise _error_validacion()

    if not campos.issubset(CAMPOS_PERMITIDOS):
        raise _error_validacion()


def _obtener_texto(
    formulario: FormData,
    campo: str,
) -> str:
    """
    Recupera un campo textual obligatorio.

    Args:
        formulario: Formulario recibido.
        campo: Nombre del campo solicitado.

    Returns:
        Contenido textual recibido.

    Raises:
        HTTPException: Si el campo es inválido.
    """

    valor = formulario.get(campo)

    if not isinstance(valor, str):
        raise _error_validacion()

    if not valor.strip():
        raise _error_validacion()

    return valor


async def _obtener_archivo(
    formulario: FormData,
    campo: str,
) -> ArchivoRecibido:
    """
    Recupera un archivo recibido mediante multipart.

    Args:
        formulario: Formulario recibido.
        campo: Nombre del archivo solicitado.

    Returns:
        Archivo con su nombre y contenido original.

    Raises:
        HTTPException: Si el archivo es inválido o excesivo.
    """

    archivo = formulario.get(campo)

    if not isinstance(archivo, UploadFile):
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

    return ArchivoRecibido(
        nombre=archivo.filename,
        contenido=contenido,
    )


@router.get(
    "/categorias",
    response_model=list[CategoriaStride],
    summary="Consultar categorías STRIDE",
)
def obtener_categorias(
    request: Request,
) -> list[CategoriaStride]:
    """
    Recupera las categorías disponibles en el catálogo.

    Args:
        request: Solicitud HTTP recibida.

    Returns:
        Lista de categorías STRIDE.
    """

    return consultar_categorias(
        motor,
        request.cookies.get(COOKIE),
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/incidentes",
    response_model=list[ResumenIncidente],
    summary="Consultar catálogo de incidentes",
)
def obtener_catalogo(
    request: Request,
    limite: Annotated[
        int,
        Query(
            ge=1,
            le=LIMITE_MAXIMO,
        ),
    ] = LIMITE_PREDETERMINADO,
    desplazamiento: Annotated[
        int,
        Query(
            ge=0,
            le=ID_MAXIMO_BIGINT,
        ),
    ] = 0,
) -> list[ResumenIncidente]:
    """
    Recupera el catálogo paginado de incidentes.

    Args:
        request: Solicitud HTTP recibida.
        limite: Cantidad máxima de registros.
        desplazamiento: Cantidad de registros omitidos.

    Returns:
        Lista de incidentes resumidos.
    """

    return consultar_catalogo(
        motor,
        request.cookies.get(COOKIE),
        limite=limite,
        desplazamiento=desplazamiento,
        direccion_ip=_direccion_ip(request),
    )


@router.get(
    "/incidentes/{id_incidente}",
    response_model=DetalleIncidente,
    summary="Consultar el detalle de un incidente",
)
def obtener_detalle_incidente(
    request: Request,
    id_incidente: Annotated[
        int,
        Path(
            ge=1,
            le=ID_MAXIMO_BIGINT,
        ),
    ],
) -> DetalleIncidente:
    """
    Recupera el detalle y los parámetros de un incidente.

    Args:
        request: Solicitud HTTP recibida.
        id_incidente: Identificador solicitado.

    Returns:
        Información autorizada del incidente.
    """

    return consultar_incidente(
        motor,
        request.cookies.get(COOKIE),
        id_incidente,
        direccion_ip=_direccion_ip(request),
    )


@router.post(
    "/incidentes",
    response_model=IncidenteCreado,
    status_code=201,
    summary="Crear un incidente STRIDE",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": [
                            "incidente",
                            "parametros",
                            "casos_prueba",
                            "inicializacion",
                            "verificacion_final",
                        ],
                        "properties": {
                            "incidente": {
                                "type": "string",
                            },
                            "parametros": {
                                "type": "string",
                            },
                            "casos_prueba": {
                                "type": "string",
                            },
                            "inicializacion": {
                                "type": "string",
                                "format": "binary",
                            },
                            "verificacion_entrada": {
                                "type": "string",
                                "format": "binary",
                            },
                            "verificacion_final": {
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
async def registrar_nuevo_incidente(
    request: Request,
) -> IncidenteCreado:
    """
    Recibe y registra un incidente completo del catálogo.

    Comprueba la identidad y los permisos del usuario antes
    de procesar el formulario y recibir sus archivos.

    La autorización definitiva se realiza nuevamente en
    el servicio de creación del incidente.

    Args:
        request: Solicitud HTTP multipart recibida.

    Returns:
        Identificador del incidente registrado.

    Raises:
        ErrorSesionInvalida: Si la sesión no es válida.
        ErrorAccesoDenegado: Si el usuario no tiene permiso.
        HTTPException: Si los datos recibidos son inválidos.
    """

    token = request.cookies.get(COOKIE)

    direccion_ip = _direccion_ip(request)

    # 1. Comprobar la autorización antes de procesar
    # el cuerpo de la solicitud.
    await run_in_threadpool(
        preautorizar_creacion_incidente,
        motor,
        token,
        direccion_ip=direccion_ip,
    )

    # 2. Recibir únicamente solicitudes preautorizadas.
    formulario = await _recibir_formulario(
        request,
    )

    try:

        # 3. Comprobar la estructura del formulario.
        _validar_campos(formulario)

        # 4. Validar los campos JSON.
        try:

            solicitud = (
                SolicitudCreacionIncidente.model_validate_json(
                    _obtener_texto(
                        formulario,
                        "incidente",
                    )
                )
            )

            contrato = ParametrosIncidente.model_validate_json(
                _obtener_texto(
                    formulario,
                    "parametros",
                )
            )

            pruebas = CasosPruebaIncidente.model_validate_json(
                _obtener_texto(
                    formulario,
                    "casos_prueba",
                )
            )

        except ValidationError:

            raise _error_validacion() from None

        # 5. Recuperar los scripts obligatorios.
        inicializacion = await _obtener_archivo(
            formulario,
            "inicializacion",
        )

        verificacion_final = await _obtener_archivo(
            formulario,
            "verificacion_final",
        )

        # 6. Recuperar el verificador de entrada opcional.
        verificacion_entrada = None

        if "verificacion_entrada" in formulario:

            verificacion_entrada = await _obtener_archivo(
                formulario,
                "verificacion_entrada",
            )

        scripts = ScriptsIncidente(
            inicializacion=inicializacion,
            verificacion_final=verificacion_final,
            verificacion_entrada=verificacion_entrada,
        )

    finally:

        # 7. Liberar los recursos del formulario.
        await formulario.close()

    try:

        # 8. Ejecutar el servicio de negocio.
        # El servicio vuelve a comprobar la autorización.
        resultado = await run_in_threadpool(
            crear_incidente,
            motor,
            token,
            solicitud,
            contrato,
            pruebas,
            scripts,
            direccion_ip=direccion_ip,
        )

    except ValueError:

        raise _error_validacion() from None

    return resultado
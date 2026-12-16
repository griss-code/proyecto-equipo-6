/**
 * Cliente HTTP de SecureAudit.
 *
 * Centraliza la comunicación entre el frontend
 * y los servicios REST del backend.
 *
 * Las sesiones se administran mediante cookies
 * protegidas y gestionadas por el navegador.
 */

const RUTA_API = "/api";

const TIEMPO_ESPERA = 30000;


/**
 * Representa un error controlado de comunicación.
 */
export class ErrorAPI extends Error {

    constructor(estado, mensaje, codigo = null, espera = null) {

        super(mensaje);

        this.name = "ErrorAPI";
        this.estado = estado;

        // Identifica la causa; su texto corresponde a la vista.
        this.codigo = codigo;

        // Segundos que deben transcurrir antes de reintentar.
        this.espera = espera;
    }
}


/**
 * Mensajes autorizados para la interfaz de usuario.
 */
const MENSAJES = Object.freeze({

    400: "La solicitud no es válida.",

    401: "La sesión es inválida o ha expirado.",

    403: "No tienes autorización para realizar esta operación.",

    404: "El recurso solicitado no existe.",

    413: "El archivo supera el tamaño permitido.",

    415: "El formato de la solicitud no es compatible.",

    422: "Revisa los datos proporcionados.",

    429: "Demasiadas solicitudes. Inténtalo más tarde.",

    500: "Ocurrió un error interno del servidor.",

    503: "El servicio no está disponible temporalmente."

});


/**
 * Recupera el código controlado de un error, si existe.
 */
async function obtenerCodigo(respuesta) {
    try {
        const { codigo } = await respuesta.json();

        return typeof codigo === "string" ? codigo : null;

    } catch {
        return null;
    }
}


/**
 * Interpreta la cabecera Retry-After expresada en segundos.
 */
function obtenerEspera(respuesta) {
    const valor = respuesta.headers.get("Retry-After") ?? "";

    return /^[1-9][0-9]{0,4}$/.test(valor) ? Number(valor) : null;
}


/**
 * Realiza una solicitud HTTP al backend de SecureAudit.
 *
 * @param {string} ruta Ruta relativa de la API.
 * @param {object} opciones Configuración de la solicitud.
 * @returns {Promise<object|null>} Respuesta del servidor.
 */
export async function solicitar(
    ruta,
    {
        metodo = "GET",
        datos = null,
        espera = TIEMPO_ESPERA
    } = {}
) {

    if (window.location.protocol !== "https:") {

        throw new ErrorAPI(
            0,
            "La aplicación requiere una conexión HTTPS."
        );
    }

    if (
        typeof ruta !== "string" ||
        !ruta.startsWith("/") ||
        ruta.startsWith("//")
    ) {

        throw new ErrorAPI(
            0,
            "La ruta solicitada es inválida."
        );
    }

    const url = new URL(
        `${RUTA_API}${ruta}`,
        window.location.origin
    );

    if (
        url.origin !== window.location.origin ||
        !url.pathname.startsWith("/api/")
    ) {

        throw new ErrorAPI(
            0,
            "Destino de comunicación no autorizado."
        );
    }

    if (!["GET", "POST"].includes(metodo)) {

        throw new ErrorAPI(
            0,
            "Método HTTP no permitido."
        );
    }

    const controlador = new AbortController();

    const temporizador = setTimeout(
        () => controlador.abort(),
        espera
    );

    const cabeceras = {
        "Accept": "application/json"
    };

    const configuracion = {

        method: metodo,

        credentials: "same-origin",

        mode: "same-origin",

        cache: "no-store",

        redirect: "error",

        headers: cabeceras,

        signal: controlador.signal

    };

    if (metodo === "POST") {

        cabeceras["X-SecureAudit"] = "1";
    }

    if (datos !== null && metodo === "POST") {

        if (datos instanceof FormData) {

            configuracion.body = datos;

        } else {

            cabeceras["Content-Type"] = "application/json";

            configuracion.body = JSON.stringify(datos);
        }
    }

    try {

        const respuesta = await fetch(
            url,
            configuracion
        );

        if (!respuesta.ok) {

            const mensaje = MENSAJES[respuesta.status]
                ?? "No fue posible completar la solicitud.";

            throw new ErrorAPI(
                respuesta.status,
                mensaje,
                await obtenerCodigo(respuesta),
                obtenerEspera(respuesta)
            );
        }

        if (respuesta.status === 204) {

            return null;
        }

        const tipo = respuesta.headers.get(
            "Content-Type"
        ) ?? "";

        if (
            tipo.split(";")[0].trim().toLowerCase()
            !== "application/json"
        ) {

            throw new ErrorAPI(
                0,
                "El servidor devolvió una respuesta inesperada."
            );
        }

        return await respuesta.json();

    } catch (error) {

        if (error instanceof ErrorAPI) {

            throw error;
        }

        if (error.name === "AbortError") {

            throw new ErrorAPI(
                0,
                "El servidor tardó demasiado en responder."
            );
        }

        throw new ErrorAPI(
            0,
            "No fue posible establecer comunicación con el servidor."
        );

    } finally {

        clearTimeout(temporizador);
    }
}
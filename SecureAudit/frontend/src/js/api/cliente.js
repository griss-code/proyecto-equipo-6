/**
 * Cliente de servicios de SecureAudit.
 *
 * Centraliza las operaciones de autenticación,
 * consulta del catálogo, creación de incidentes,
 * envío y supervisión de soluciones, consulta
 * de evaluaciones y reportes.
 */

import { solicitar, ErrorAPI } from "./http.js";
import { S } from "../estado.js";


const MAXIMO_BYTES_SOLUCION = 256 * 1024;
export const MAXIMO_REGISTROS = 100;
const MAXIMO_BIGINT = 9223372036854775807n;


function validarId(id, recurso) {
    const identificador = String(id);

    if (
        !/^[1-9][0-9]{0,18}$/.test(identificador) ||
        BigInt(identificador) > MAXIMO_BIGINT
    ) {
        throw new ErrorAPI(
            422,
            `El identificador ${recurso} es inválido.`
        );
    }

    return identificador;
}


function validarIdIncidente(idIncidente) {
    return validarId(idIncidente, "del incidente");
}


function validarIdSolucion(idSolucion) {
    return validarId(idSolucion, "de la solución");
}


export async function comprobarEstado() {
    return solicitar("/estado");
}


export async function consultarClaveCaptcha() {
    const respuesta = await solicitar("/autenticacion/captcha");
    const clave = respuesta?.clave_publica;

    if (
        typeof clave !== "string" ||
        !/^[0-9A-Za-z_-]{20,64}$/.test(clave)
    ) {
        throw new ErrorAPI(
            0,
            "La clave pública del CAPTCHA es inválida."
        );
    }

    return clave;
}


export async function autenticar(
    nombreUsuario,
    contrasena,
    tokenCaptcha
) {
    return solicitar("/autenticacion/login", {
        metodo: "POST",
        datos: {
            nombre_usuario: nombreUsuario,
            contrasena: contrasena,
            token_captcha: tokenCaptcha
        }
    });
}


export async function consultarSesion() {
    try {
        return await solicitar(
            "/autenticacion/sesion"
        );

    } catch (error) {
        if (
            error instanceof ErrorAPI &&
            error.estado === 401
        ) {
            return null;
        }

        throw error;
    }
}


export async function cerrarSesion() {
    return solicitar("/autenticacion/logout", {
        metodo: "POST"
    });
}


export async function consultarCategorias() {
    return solicitar("/categorias");
}


export async function consultarCatalogo(
    limite = 50,
    desplazamiento = 0
) {
    if (
        !Number.isSafeInteger(limite) ||
        limite < 1 ||
        limite > 100 ||
        !Number.isSafeInteger(desplazamiento) ||
        desplazamiento < 0
    ) {
        throw new ErrorAPI(
            422,
            "Los parámetros de paginación son inválidos."
        );
    }

    const parametros = new URLSearchParams({
        limite: String(limite),
        desplazamiento: String(desplazamiento)
    });

    return solicitar(
        `/incidentes?${parametros.toString()}`
    );
}


export async function consultarIncidente(idIncidente) {
    const identificador = validarIdIncidente(
        idIncidente
    );

    return solicitar(
        `/incidentes/${identificador}`
    );
}


const ESPERA_REGISTRO = 120000;


export async function crearIncidente(formulario) {
    if (!(formulario instanceof FormData)) {
        throw new ErrorAPI(
            422,
            "El formulario del incidente es inválido."
        );
    }

    // El servidor ejecuta los scripts antes de responder.
    return solicitar("/incidentes", {
        metodo: "POST",
        datos: formulario,
        espera: ESPERA_REGISTRO
    });
}


export async function enviarSolucion(
    idIncidente,
    archivo
) {
    const identificador = validarIdIncidente(
        idIncidente
    );

    if (!(archivo instanceof File)) {
        throw new ErrorAPI(
            422,
            "Selecciona un archivo de solución."
        );
    }

    if (
        !archivo.name ||
        !archivo.name.endsWith(".py")
    ) {
        throw new ErrorAPI(
            422,
            "La solución debe ser un archivo Python con extensión .py."
        );
    }

    if (
        !Number.isSafeInteger(archivo.size) ||
        archivo.size < 1 ||
        archivo.size > MAXIMO_BYTES_SOLUCION
    ) {
        throw new ErrorAPI(
            413,
            "La solución debe ocupar entre 1 byte y 256 KiB."
        );
    }

    const formulario = new FormData();

    formulario.append(
        "solucion",
        archivo,
        archivo.name
    );

    const respuesta = await solicitar(
        `/incidentes/${identificador}/soluciones`,
        {
            metodo: "POST",
            datos: formulario
        }
    );

    if (
        !respuesta ||
        typeof respuesta !== "object" ||
        !Number.isSafeInteger(respuesta.id_solucion) ||
        respuesta.id_solucion <= 0
    ) {
        throw new ErrorAPI(
            0,
            "El servidor devolvió un identificador de solución inválido."
        );
    }

    return respuesta.id_solucion;
}


export async function consultarEvaluaciones() {
    return solicitar(
        `/evaluaciones?limite=${MAXIMO_REGISTROS}`
    );
}


export async function consultarEstadisticas() {
    return solicitar("/evaluaciones/estadisticas");
}


export async function consultarEvaluacion(idSolucion) {
    return solicitar(
        `/evaluaciones/${validarIdSolucion(idSolucion)}`
    );
}


export async function consultarAnalisis(idSolucion) {
    return solicitar(
        `/evaluaciones/${validarIdSolucion(idSolucion)}/analisis`
    );
}


export async function consultarEstadisticasAuditoria() {
    return solicitar("/supervision/estadisticas");
}


export async function consultarIncidentesSupervisados() {
    return solicitar(
        `/supervision/incidentes?limite=${MAXIMO_REGISTROS}`
    );
}


export async function consultarAprobaciones(idIncidente) {
    return solicitar(
        `/supervision/incidentes/${validarIdIncidente(idIncidente)}/aprobaciones`
    );
}


export async function consultarSoluciones(desplazamiento) {
    const parametros = new URLSearchParams({
        limite: String(MAXIMO_REGISTROS),
        desplazamiento: String(desplazamiento)
    });

    return solicitar(
        `/soluciones?${parametros.toString()}`
    );
}


export async function consultarSolucion(idSolucion) {
    return solicitar(
        `/soluciones/${validarIdSolucion(idSolucion)}`
    );
}


export async function consultarAnalisisSolucion(idSolucion) {
    return solicitar(
        `/soluciones/${validarIdSolucion(idSolucion)}/analisis`
    );
}


export async function consultarCriteriosReporte() {
    return solicitar("/reportes/criterios");
}


export async function consultarReporte({
    incident: idIncidente,
    analyst: idAnalista,
    status: resultado
}) {
    const parametros = new URLSearchParams();

    // Un criterio vacío consulta todos los registros.
    if (idIncidente) {
        parametros.set(
            "id_incidente",
            validarIdIncidente(idIncidente)
        );
    }

    if (idAnalista) {
        parametros.set(
            "id_analista",
            validarId(idAnalista, "del analista")
        );
    }

    if (resultado) {
        parametros.set("resultado", resultado);
    }

    return solicitar(
        `/reportes?${parametros.toString()}`
    );
}


export function incident(id) {
    return S.incidents.find(
        (elemento) => String(elemento.id) === String(id)
    );
}


export function solution(id) {
    return S.solutions.find(
        (elemento) => String(elemento.id) === String(id)
    );
}

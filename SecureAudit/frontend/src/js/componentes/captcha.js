/**
 * Integración de Cloudflare Turnstile con SecureAudit.
 *
 * Gestiona la carga explícita del componente, la obtención
 * del token y su renovación durante la autenticación.
 */

import { consultarClaveCaptcha } from "../api/cliente.js";
import { accesoBloqueado } from "./bloqueo.js";

const URL_TURNSTILE =
    "https://challenges.cloudflare.com/turnstile/v0/api.js" +
    "?render=explicit&onload=secureAuditTurnstileListo";

let widget = null;
let tokenCaptcha = null;
let carga = null;
let generacion = 0;
let avisoCaptcha = "";


/**
 * Carga el componente mediante el callback oficial.
 */
function cargarTurnstile() {
    if (typeof window.turnstile?.render === "function") {
        return Promise.resolve();
    }

    if (carga) {
        return carga;
    }

    carga = new Promise((resolve, reject) => {
        const script = document.createElement("script");

        let terminado = false;

        function finalizarError() {
            if (terminado) {
                return;
            }

            terminado = true;

            clearTimeout(temporizador);

            delete window.secureAuditTurnstileListo;

            script.remove();

            carga = null;

            reject(
                new Error("No se pudo cargar Turnstile.")
            );
        }

        const temporizador = setTimeout(
            finalizarError,
            15000
        );

        window.secureAuditTurnstileListo = () => {
            if (terminado) {
                return;
            }

            if (typeof window.turnstile?.render !== "function") {
                finalizarError();
                return;
            }

            terminado = true;

            clearTimeout(temporizador);

            delete window.secureAuditTurnstileListo;

            resolve();
        };

        script.src = URL_TURNSTILE;
        script.async = true;
        script.defer = true;
        script.onerror = finalizarError;

        document.head.appendChild(script);
    });

    return carga;
}


/**
 * Controla la disponibilidad del botón de acceso.
 */
function habilitarAcceso(habilitado) {
    const boton = document.getElementById(
        "login-button"
    );

    if (boton) {
        boton.disabled = !habilitado || accesoBloqueado();
    }
}


/**
 * Presenta los mensajes del desafío.
 *
 * Un mensaje vacío solo retira los propios: el desafío puede
 * resolverse al instante y borrar un error del acceso.
 */
function informar(mensaje) {
    const elemento = document.getElementById(
        "login-error"
    );

    // No reemplaza la espera de un bloqueo.
    if (!elemento || accesoBloqueado()) {
        return;
    }

    if (mensaje || elemento.textContent === avisoCaptcha) {
        elemento.textContent = mensaje;
    }

    avisoCaptcha = mensaje;
}


/**
 * Inicializa el desafío de seguridad.
 */
export async function iniciarCaptcha() {
    const contenedor = document.getElementById(
        "turnstile-container"
    );

    if (!contenedor) {
        return;
    }

    eliminarCaptcha();

    const actual = generacion;

    habilitarAcceso(false);

    informar("");

    try {
        const [clavePublica] = await Promise.all([
            consultarClaveCaptcha(),
            cargarTurnstile(),
        ]);

        if (
            actual !== generacion ||
            !contenedor.isConnected
        ) {
            return;
        }

        contenedor.replaceChildren();

        widget = window.turnstile.render(
            contenedor,
            {
                sitekey: clavePublica,

                theme: "light",

                language: "es",

                size: "flexible",

                callback: (token) => {
                    if (actual !== generacion) {
                        return;
                    }

                    tokenCaptcha = token;

                    informar("");

                    habilitarAcceso(true);
                },

                "expired-callback": () => {
                    if (actual !== generacion) {
                        return;
                    }

                    tokenCaptcha = null;

                    habilitarAcceso(false);

                    informar(
                        "La verificación ha expirado."
                    );
                },

                "error-callback": (codigo) => {
                    if (actual !== generacion) {
                        return;
                    }

                    tokenCaptcha = null;

                    habilitarAcceso(false);

                    informar(
                        "No fue posible completar la verificación."
                    );

                    console.warn(
                        "Código de error Turnstile:",
                        codigo
                    );
                },

                "timeout-callback": () => {
                    if (actual !== generacion) {
                        return;
                    }

                    tokenCaptcha = null;

                    habilitarAcceso(false);

                    informar(
                        "El tiempo de verificación ha terminado."
                    );
                },
            }
        );

    } catch {
        if (actual !== generacion) {
            return;
        }

        tokenCaptcha = null;

        habilitarAcceso(false);

        informar(
            "No se pudo cargar el CAPTCHA. Recarga la página."
        );
    }
}


/**
 * Recupera el token vigente.
 */
export function obtenerTokenCaptcha() {
    return tokenCaptcha;
}


/**
 * Ajusta el botón cuando comienza o termina un bloqueo.
 *
 * Al terminar se habilita siempre. Si el desafío caducó durante
 * la espera, se solicita otro.
 */
export function actualizarAcceso(bloqueado) {
    if (!bloqueado && !tokenCaptcha) {
        reiniciarCaptcha();
    }

    habilitarAcceso(!bloqueado);
}


/**
 * Solicita un nuevo desafío de seguridad.
 */
export function reiniciarCaptcha() {
    tokenCaptcha = null;

    habilitarAcceso(false);

    if (
        widget !== null &&
        window.turnstile
    ) {
        window.turnstile.reset(widget);
    }
}


/**
 * Libera el componente y descarta el token anterior.
 */
export function eliminarCaptcha() {
    generacion++;

    tokenCaptcha = null;

    if (
        widget !== null &&
        window.turnstile
    ) {
        window.turnstile.remove(widget);
    }

    widget = null;
}
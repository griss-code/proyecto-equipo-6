/**
 * Bloqueo temporal del inicio de sesión.
 *
 * Solo presenta la espera informada por el backend, que es quien
 * aplica el bloqueo. El fin se conserva en la pestaña para seguir
 * mostrándolo al recargar la página.
 */

const CLAVE = "secureaudit-bloqueo";

// Ningún bloqueo del backend supera una hora.
const MAXIMO_SEGUNDOS = 60 * 60;

const INTERVALO = 250;

let bloqueo = null;
let temporizador = null;


function formatear(segundos) {
    const partes = [Math.floor(segundos / 60), segundos % 60];

    return partes
        .map((x) => String(x).padStart(2, "0"))
        .join(":");
}


function restante() {
    return bloqueo
        ? Math.ceil((bloqueo.hasta - Date.now()) / 1000)
        : 0;
}


/**
 * Indica si el usuario escrito está bloqueado.
 *
 * Otra persona puede usar el mismo navegador con su propia
 * cuenta: el backend decide si también debe esperar.
 */
export function accesoBloqueado() {
    const escrito = document
        .getElementById("login-user")?.value.trim();

    return restante() > 0 &&
        (!escrito || escrito === bloqueo.usuario);
}


function mostrar(segundos) {
    const mensaje = document.getElementById("login-error");

    if (!mensaje) {
        return;
    }

    let contador = document.getElementById("login-wait");

    if (!contador) {
        contador = document.createElement("strong");
        contador.id = "login-wait";
        // Evita que un lector de pantalla anuncie cada segundo.
        contador.setAttribute("role", "timer");
        contador.setAttribute("aria-live", "off");

        mensaje.textContent =
            "Demasiados intentos de inicio de sesión. " +
            "Inténtalo nuevamente en:";
        mensaje.after(contador);
    }

    contador.textContent = formatear(segundos);
}


function ocultar() {
    const contador = document.getElementById("login-wait");

    if (contador) {
        contador.remove();
        document.getElementById("login-error").textContent = "";
    }
}


/**
 * Descarta la espera mostrada sin afectar al backend.
 */
export function descartarBloqueo() {
    clearInterval(temporizador);
    bloqueo = null;
    sessionStorage.removeItem(CLAVE);
    ocultar();
}


function iniciar(alCambiar) {
    let anterior = null;

    function actualizar() {
        // El formulario ya no está en pantalla.
        if (!document.getElementById("login-form")) {
            clearInterval(temporizador);
            return;
        }

        const segundos = restante();
        const bloqueado = accesoBloqueado();

        if (segundos <= 0) {
            descartarBloqueo();
        } else if (bloqueado) {
            mostrar(segundos);
        } else {
            ocultar();
        }

        if (bloqueado !== anterior) {
            anterior = bloqueado;
            alCambiar(bloqueado);
        }
    }

    clearInterval(temporizador);
    temporizador = setInterval(actualizar, INTERVALO);
    actualizar();
}


/**
 * Muestra la espera informada por la cabecera Retry-After.
 *
 * @param {number} segundos Espera pendiente.
 * @param {string} usuario Nombre de usuario enviado.
 * @param {Function} alCambiar Recibe si el acceso está bloqueado.
 */
export function mostrarBloqueo(segundos, usuario, alCambiar) {
    bloqueo = {
        hasta: Date.now() + segundos * 1000,
        usuario,
    };
    sessionStorage.setItem(CLAVE, JSON.stringify(bloqueo));
    iniciar(alCambiar);
}


/**
 * Recupera la espera pendiente después de recargar la página.
 */
export function restaurarBloqueo(alCambiar) {
    try {
        const { hasta, usuario } = JSON.parse(
            sessionStorage.getItem(CLAVE)
        );

        if (
            Number.isFinite(hasta) &&
            typeof usuario === "string" &&
            hasta <= Date.now() + MAXIMO_SEGUNDOS * 1000
        ) {
            bloqueo = { hasta, usuario };
        }

    } catch {
        // No hay una espera guardada o su formato no es válido.
        bloqueo = null;
    }

    if (restante() > 0) {
        iniciar(alCambiar);
    } else {
        descartarBloqueo();
    }
}

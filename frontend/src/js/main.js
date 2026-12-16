/**
 * Controlador principal de SecureAudit.
 *
 * Coordina autenticación, sesiones, catálogo, registro
 * de incidentes, envío de soluciones, evaluaciones
 * y reportes.
 */

import {
  formatoIncidente,
  formatoSolucion,
} from "./componentes/comunes.js";
import {
  S,
  establecerEstadisticas,
  establecerSesion,
  limpiarSesion,
} from "./estado.js";
import {
  autenticar,
  consultarSesion,
  cerrarSesion,
  consultarCatalogo,
  consultarCategorias,
  consultarEstadisticas,
  consultarEstadisticasAuditoria,
  consultarIncidente,
  consultarIncidentesSupervisados,
  enviarSolucion,
  incident,
} from "./api/cliente.js";
import {
  obtenerTokenCaptcha,
  reiniciarCaptcha,
  eliminarCaptcha,
  actualizarAcceso,
} from "./componentes/captcha.js";
import {
  descartarBloqueo,
  mostrarBloqueo,
} from "./componentes/bloqueo.js";
import {
  app,
  render,
  nav,
} from "./navegacion.js";
import {
  addIncident,
  ErrorFormulario,
  mensajeIncompatibilidad,
} from "./vistas/auditor/registro.js";
import {
  cargarCriterios,
  generarReporte,
} from "./vistas/auditor/consulta-reportes.js";
import {
  abrirSolucion,
  cargarAprobaciones,
  cargarSoluciones,
} from "./vistas/auditor/supervision.js";
import {
  abrirEvaluacion,
  cargarEvaluaciones,
} from "./vistas/analista/seguimiento.js";


const MAXIMO_BYTES_SOLUCION = 256 * 1024;

let procesando = false;


function mostrarError(mensaje) {
  const errorLogin = document.getElementById(
    "login-error"
  );

  if (errorLogin) {
    errorLogin.textContent = mensaje;
    return;
  }

  const contenedor = app.querySelector(".content") || app;
  let aviso = document.getElementById("api-error");

  if (!aviso) {
    aviso = document.createElement("div");
    aviso.id = "api-error";
    aviso.className = "notice warn";
    aviso.setAttribute("role", "alert");
    contenedor.prepend(aviso);
  }

  aviso.textContent = mensaje;
}


function adaptarIncidente(registro) {
  if (
    !registro ||
    !Number.isSafeInteger(registro.id_incidente) ||
    registro.id_incidente <= 0
  ) {
    throw new Error("Identificador inválido.");
  }

  const parametros = Array.isArray(registro.parametros)
    ? registro.parametros
    : [];

  const entradas = parametros.map((parametro) => {
    const obligatorio = parametro.obligatorio
      ? "Obligatorio"
      : "Opcional";

    return (
      `${parametro.posicion}. ${parametro.nombre}` +
      ` (${parametro.tipo_dato})` +
      ` — ${parametro.valor_autorizado}` +
      ` — ${obligatorio}`
    );
  });

  return {
    id: String(registro.id_incidente),
    name: registro.nombre ?? "",
    short: registro.descripcion ?? "",
    description: registro.descripcion ?? "",
    stride: registro.categoria ?? "",
    objective: registro.objetivo_remediacion ?? "",
    expected: registro.salida_esperada ?? "",
    testInputs: entradas.join("\n"),
    created: registro.fecha_creacion ?? "",
    solved: registro.solucionado === true,
    solvedBy: registro.analistas?.length ?? 0,
    solvers: registro.analistas ?? [],
    published: true,
  };
}


async function cargarCatalogo() {
  const registros =
    S.role === "auditor"
      ? await consultarIncidentesSupervisados()
      : await consultarCatalogo(50, 0);

  if (!Array.isArray(registros)) {
    throw new Error("Catálogo inválido.");
  }

  S.incidents = registros.map(adaptarIncidente);
}


/**
 * Recupera la información de la pantalla de inicio.
 */
async function cargarInicio() {
  establecerEstadisticas(
    S.role === "auditor"
      ? await consultarEstadisticasAuditoria()
      : await consultarEstadisticas()
  );
}


/**
 * Recupera un incidente completo y lo selecciona.
 *
 * @returns {Promise<boolean>} Indica si fue seleccionado.
 */
async function seleccionarIncidente(id) {
  if (!/^[1-9][0-9]*$/.test(id)) {
    mostrarError("El identificador es inválido.");
    return false;
  }

  const registro = await consultarIncidente(id);
  const incidente = adaptarIncidente(registro);

  if (incidente.id !== id) {
    throw new Error("Incidente incompatible.");
  }

  const posicion = S.incidents.findIndex(
    (elemento) => elemento.id === incidente.id
  );

  if (posicion >= 0) {
    S.incidents[posicion] = incidente;
  } else {
    S.incidents.push(incidente);
  }

  S.incidentId = incidente.id;

  return true;
}


async function abrirIncidente(id) {
  if (!(await seleccionarIncidente(id))) {
    return;
  }

  if (S.role === "auditor") {
    await cargarAprobaciones(id);
  }

  await nav(
    S.role === "auditor"
      ? "incidentAdmin"
      : "incident"
  );
}


async function volverAlLogin(mensaje = "") {
  eliminarCaptcha();
  limpiarSesion();
  await render();

  if (mensaje) {
    mostrarError(mensaje);
  }
}


async function entrar(usuario) {
  establecerSesion(usuario);
  eliminarCaptcha();
  app.textContent = "Cargando información…";

  try {
    await cargarInicio();
    await render();

  } catch (error) {
    if (error.estado === 401) {
      await volverAlLogin(
        "La sesión ha expirado."
      );
      return;
    }

    await render();
    mostrarError(
      "La sesión está activa, pero no fue posible cargar la información inicial."
    );
  }
}


async function iniciarSesion() {
  const usuario = document.getElementById("login-user");
  const contrasena = document.getElementById("login-password");
  const boton = document.getElementById("login-button");
  const token = obtenerTokenCaptcha();

  if (!token) {
    mostrarError("Completa la verificación de seguridad.");
    return;
  }

  const nombreUsuario = usuario.value.trim();

  if (!nombreUsuario || !contrasena.value) {
    mostrarError("Introduce tu usuario y contraseña.");
    return;
  }

  boton.disabled = true;
  boton.textContent = "Iniciando sesión…";
  descartarBloqueo();
  mostrarError("");

  try {
    const identidad = await autenticar(
      nombreUsuario,
      contrasena.value,
      token
    );

    contrasena.value = "";
    await entrar(identidad);

  } catch (error) {
    contrasena.value = "";

    if (S.usuario) {
      mostrarError("No fue posible cargar la interfaz.");
      return;
    }

    reiniciarCaptcha();
    boton.textContent = "Iniciar sesión";

    if (error.estado === 429 && error.espera) {
      mostrarBloqueo(error.espera, nombreUsuario, actualizarAcceso);
      return;
    }

    mostrarError(
      error.estado === 401
        ? "Usuario o contraseña incorrectos."
        : error.codigo === "CAPTCHA_INVALIDO"
          ? "La verificación de seguridad no es válida. Complétala nuevamente."
        : error.estado === 503
          ? "El servicio está temporalmente no disponible."
          : "No fue posible iniciar sesión."
    );
  }
}


async function finalizarSesion() {
  try {
    await cerrarSesion();
    await volverAlLogin();

  } catch (error) {
    if (error.estado === 401) {
      await volverAlLogin();
      return;
    }

    mostrarError(
      "No se pudo confirmar el cierre de sesión. Inténtalo nuevamente."
    );
  }
}


function errorIncidente(mensaje) {
  const elemento = document.getElementById(
    "incident-error"
  );

  if (elemento) {
    elemento.textContent = mensaje;
    elemento.scrollIntoView({
      behavior: "smooth",
      block: "center",
    });
  } else {
    mostrarError(mensaje);
  }
}


async function registrarIncidente(formulario) {
  const boton = formulario.querySelector(
    'button[type="submit"]'
  );
  const textoOriginal = boton.textContent;
  const aviso = document.getElementById("incident-error");

  if (aviso) {
    aviso.textContent = "";
  }

  boton.disabled = true;
  boton.textContent = "Comprobando y registrando…";

  let identificador;

  try {
    identificador = await addIncident(formulario);

  } catch (error) {
    if (error.estado === 401) {
      await volverAlLogin("La sesión ha expirado.");
      return;
    }

    if (error instanceof ErrorFormulario) {
      errorIncidente(error.message);
    } else if (error.estado === 403) {
      errorIncidente(
        "No tienes autorización para crear incidentes."
      );
    } else if (error.estado === 413) {
      errorIncidente(
        "La solicitud supera el tamaño permitido."
      );
    } else if (error.estado === 422) {
      errorIncidente(
        mensajeIncompatibilidad(error.codigo) ??
          "Revisa los datos, parámetros, casos de prueba y archivos."
      );
    } else if (error.estado === 503) {
      errorIncidente(
        "No fue posible comprobar o almacenar los scripts. El incidente no se registró; inténtalo más tarde."
      );
    } else if (error.estado === 415) {
      errorIncidente(
        "El formato de la solicitud es inválido."
      );
    } else {
      errorIncidente(
        "No se pudo confirmar el registro. Consulta el catálogo antes de volver a enviar."
      );
    }

    boton.disabled = false;
    boton.textContent = textoOriginal;
    return;
  }

  formulario.reset();
  boton.textContent = "Incidente registrado";

  let actualizado = true;

  try {
    await cargarCatalogo();

  } catch (error) {
    actualizado = false;

    if (error.estado === 401) {
      await volverAlLogin(
        `Incidente ${formatoIncidente(identificador)} registrado. Inicia sesión nuevamente.`
      );
      return;
    }
  }

  await nav("oversee");

  const contenedor = app.querySelector(".content");

  if (contenedor) {
    const mensaje = document.createElement("div");
    mensaje.className = actualizado
      ? "notice"
      : "notice warn";
    mensaje.setAttribute("role", "status");
    mensaje.textContent = actualizado
      ? `Incidente ${formatoIncidente(identificador)} registrado correctamente.`
      : `Incidente ${formatoIncidente(identificador)} registrado. Actualiza el catálogo para consultarlo.`;
    contenedor.prepend(mensaje);
  }
}


function mostrarErrorSolucion(mensaje) {
  const elemento = document.getElementById(
    "submit-error"
  );

  if (elemento) {
    elemento.textContent = mensaje;
  } else {
    mostrarError(mensaje);
  }
}


function validarArchivoSolucion(archivo) {
  if (!(archivo instanceof File)) {
    return "Selecciona el archivo Python de la solución.";
  }

  if (!archivo.name.endsWith(".py")) {
    return "La solución debe utilizar la extensión .py.";
  }

  if (archivo.size < 1) {
    return "El archivo de solución está vacío.";
  }

  if (archivo.size > MAXIMO_BYTES_SOLUCION) {
    return "El archivo supera el máximo de 256 KiB.";
  }

  return "";
}


async function registrarSolucion(formulario) {
  const entrada = formulario.querySelector(
    "#solution-file"
  );
  const boton = formulario.querySelector(
    'button[type="submit"]'
  );
  const archivo = entrada?.files?.[0];
  const errorArchivo = validarArchivoSolucion(archivo);

  mostrarErrorSolucion("");

  if (errorArchivo) {
    mostrarErrorSolucion(errorArchivo);
    return;
  }

  const idIncidente = String(S.incidentId ?? "");

  if (!/^[1-9][0-9]*$/.test(idIncidente)) {
    mostrarErrorSolucion(
      "El incidente seleccionado es inválido."
    );
    return;
  }

  const textoOriginal = boton.textContent;
  boton.disabled = true;
  boton.textContent = "Enviando solución…";

  let idSolucion;

  try {
    idSolucion = await enviarSolucion(
      idIncidente,
      archivo
    );

  } catch (error) {
    if (error.estado === 401) {
      await volverAlLogin("La sesión ha expirado.");
      return;
    }

    const mensajes = {
      403: "No tienes autorización para enviar soluciones.",
      404: "El incidente seleccionado ya no está disponible.",
      409: "Ya cuentas con una solución aprobada para este incidente.",
      413: "El archivo supera el tamaño permitido.",
      415: "El formulario enviado no es compatible.",
      422: "El archivo Python no cumple las restricciones.",
      503: "El servicio está temporalmente no disponible.",
    };

    mostrarErrorSolucion(
      mensajes[error.estado] ??
      "No fue posible confirmar el envío. No lo repitas hasta comprobar su estado."
    );

    boton.disabled = false;
    boton.textContent = textoOriginal;
    return;
  }

  try {
    await mostrarEvaluacion(String(idSolucion));

  } catch (error) {
    if (error.estado === 401) {
      await volverAlLogin("La sesión ha expirado.");
      return;
    }

    // La solución ya está registrada: no debe enviarse de nuevo.
    formulario.reset();
    boton.textContent = "Solución enviada";
    mostrarErrorSolucion(
      `La solución ${formatoSolucion(idSolucion)} fue registrada, pero no fue posible mostrar su progreso. Consúltala en Mis evaluaciones.`
    );
  }
}


async function mostrarEvaluacion(id) {
  await abrirEvaluacion(id, async (error) => {
    if (error.estado === 401) {
      await volverAlLogin("La sesión ha expirado.");
      return;
    }

    mostrarError(
      "Se interrumpió la actualización automática. Abre de nuevo el resultado desde Mis evaluaciones."
    );
  });
}


async function mostrarReporte(formulario) {
  const boton = formulario.querySelector(
    'button[type="submit"]'
  );
  const contenido = boton.innerHTML;

  boton.disabled = true;
  boton.textContent = "Generando reporte…";

  try {
    await generarReporte(formulario);
    await render();
    document.getElementById("report-out")?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });

  } catch (error) {
    if (error.estado === 401) {
      await volverAlLogin("La sesión ha expirado.");
      return;
    }

    boton.disabled = false;
    boton.innerHTML = contenido;

    mostrarError(
      error.estado === 403
        ? "No tienes autorización para realizar esta operación."
        : error.estado === 422
          ? "Los criterios seleccionados no son válidos."
          : "No fue posible generar el reporte. Inténtalo nuevamente."
    );
  }
}


document.addEventListener("submit", async (evento) => {
  evento.preventDefault();

  if (procesando) {
    return;
  }

  const formulario = evento.target;
  const formulariosPermitidos = [
    "login-form",
    "create-incident-form",
    "submit-solution-form",
    "report-form",
  ];

  if (!formulariosPermitidos.includes(formulario.id)) {
    return;
  }

  procesando = true;

  try {
    if (formulario.id === "login-form") {
      await iniciarSesion();
      return;
    }

    if (
      formulario.id === "create-incident-form" &&
      S.role === "auditor" &&
      S.page === "create"
    ) {
      await registrarIncidente(formulario);
      return;
    }

    if (
      formulario.id === "submit-solution-form" &&
      S.role === "analyst" &&
      S.page === "submit"
    ) {
      await registrarSolucion(formulario);
      return;
    }

    if (
      formulario.id === "report-form" &&
      S.role === "auditor" &&
      S.page === "reports"
    ) {
      await mostrarReporte(formulario);
    }

  } finally {
    procesando = false;
  }
});


document.addEventListener("change", (evento) => {
  const elemento = evento.target;

  if (elemento.closest("#submit-solution-form")) {
    if (elemento.matches('input[type="file"]')) {
      const archivo = elemento.files?.[0];
      const etiqueta = document.getElementById(
        "chosen-" + elemento.id
      );

      if (etiqueta) {
        etiqueta.textContent = archivo
          ? "Seleccionado: " + archivo.name
          : "";
      }

      mostrarErrorSolucion(
        archivo
          ? validarArchivoSolucion(archivo)
          : ""
      );
    }

    return;
  }

  if (!elemento.closest("#create-incident-form")) {
    return;
  }

  if (elemento.name === "input-verification-method") {
    const contenedor = document.getElementById(
      "custom-input-verifier"
    );
    const archivo = document.getElementById("new-input");
    const personalizado = elemento.value === "custom";

    if (contenedor) {
      contenedor.hidden = !personalizado;
    }

    if (archivo && !personalizado) {
      archivo.value = "";

      const etiqueta = document.getElementById(
        "chosen-new-input"
      );

      if (etiqueta) {
        etiqueta.textContent = "";
      }
    }

    return;
  }

  if (elemento.matches('input[type="file"]')) {
    const etiqueta = document.getElementById(
      "chosen-" + elemento.id
    );
    const archivo = elemento.files?.[0];

    if (etiqueta) {
      etiqueta.textContent = archivo
        ? "Seleccionado: " + archivo.name
        : "";
    }
  }
});


document.addEventListener("click", async (evento) => {
  const boton = evento.target.closest(
    "[data-page],[data-action]"
  );

  if (!boton || procesando) {
    return;
  }

  evento.preventDefault();
  procesando = true;

  try {
    if (boton.dataset.action === "retry") {
      await iniciarAplicacion();
      return;
    }

    if (!S.usuario) {
      return;
    }

    if (boton.dataset.page) {
      const pagina = boton.dataset.page;

      if (pagina === "create") {
        if (S.role !== "auditor") {
          mostrarError("Acceso reservado al auditor.");
          return;
        }

        const categorias = await consultarCategorias();

        if (
          !Array.isArray(categorias) ||
          categorias.length === 0 ||
          !categorias.every((categoria) =>
            Number.isSafeInteger(categoria.id_categoria) &&
            categoria.id_categoria > 0 &&
            typeof categoria.nombre === "string"
          )
        ) {
          mostrarError(
            "No fue posible recuperar las categorías STRIDE."
          );
          return;
        }

        S.categories = categorias;
        await nav("create");
        return;
      }

      if (pagina === "home") {
        await cargarInicio();
      }

      if (["catalog", "oversee"].includes(pagina)) {
        await cargarCatalogo();
      }

      if (pagina === "results" && S.role === "analyst") {
        await cargarEvaluaciones();
      }

      if (pagina === "review" && S.role === "auditor") {
        await cargarSoluciones();
      }

      if (pagina === "reports" && S.role === "auditor") {
        await cargarCriterios();
      }

      await nav(pagina);
      return;
    }

    switch (boton.dataset.action) {
      case "logout":
        await finalizarSesion();
        break;

      case "view-incident":
      case "view-admin-incident":
        await abrirIncidente(boton.dataset.id);
        break;

      case "view-result":
        if (S.role === "analyst") {
          await mostrarEvaluacion(boton.dataset.id);
        }
        break;

      case "view-solution":
        if (S.role === "auditor") {
          await abrirSolucion(
            boton.dataset.id,
            async (error) => {
              if (error.estado === 401) {
                await volverAlLogin("La sesión ha expirado.");
              }
            }
          );
        }
        break;

      case "go-submit": {
        if (S.role !== "analyst") {
          mostrarError(
            "El envío de soluciones está reservado al analista."
          );
          break;
        }

        if (
          await seleccionarIncidente(boton.dataset.id ?? "")
        ) {
          // Pudo solucionarse después de mostrar el botón.
          await nav(
            incident(S.incidentId).solved ? "incident" : "submit"
          );
        }
        break;
      }
    }

  } catch (error) {
    if (error.estado === 401) {
      await volverAlLogin("La sesión ha expirado.");
    } else if (error.estado === 403) {
      mostrarError(
        "No tienes autorización para realizar esta operación."
      );
    } else if (error.estado === 404) {
      mostrarError(
        "El recurso solicitado no existe."
      );
    } else {
      mostrarError(
        "No fue posible completar la operación."
      );
    }

  } finally {
    procesando = false;
  }
});


async function iniciarAplicacion() {
  if (window.location.protocol !== "https:") {
    app.textContent =
      "SecureAudit requiere una conexión HTTPS.";
    return;
  }

  app.textContent = "Comprobando sesión…";

  try {
    const usuario = await consultarSesion();

    if (usuario) {
      await entrar(usuario);
    } else {
      await volverAlLogin();
    }

  } catch {
    limpiarSesion();

    app.innerHTML = `
      <main class="content">
        <div class="notice warn">
          No fue posible comprobar la sesión.
        </div>

        <button
          class="btn primary"
          type="button"
          data-action="retry">
          Reintentar
        </button>
      </main>
    `;
  }
}


iniciarAplicacion();

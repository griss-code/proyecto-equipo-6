/**
 * Navegación de SecureAudit.
 *
 * Controla la presentación de las vistas de acuerdo
 * con la identidad recuperada desde el backend.
 * La autorización efectiva corresponde al servidor.
 */

import { S } from "./estado.js";
import { create } from "./vistas/auditor/crear-incidente.js";
import { dashAuditor } from "./vistas/auditor/inicio.js";
import {
  incidentAdmin,
  overview,
} from "./vistas/auditor/incidentes.js";
import {
  review,
  solutionAdmin,
} from "./vistas/auditor/soluciones.js";
import { reports } from "./vistas/auditor/reportes.js";
import { shell } from "./componentes/menu.js";
import { renderLogin } from "./vistas/login.js";
import {
  catalog,
  incidentDetail,
} from "./vistas/analista/catalogo.js";
import { dashAnalyst } from "./vistas/analista/inicio.js";
import { submit } from "./vistas/analista/enviar.js";
import {
  results,
  resultDetail,
} from "./vistas/analista/resultados.js";
import {
  iniciarCaptcha,
  eliminarCaptcha,
  actualizarAcceso,
} from "./componentes/captcha.js";
import { restaurarBloqueo } from "./componentes/bloqueo.js";


export const app = document.getElementById("app");


const PAGINAS = {
  analyst: [
    "home",
    "catalog",
    "incident",
    "submit",
    "results",
    "result",
  ],

  auditor: [
    "home",
    "create",
    "oversee",
    "incidentAdmin",
    "review",
    "solutionAdmin",
    "reports",
  ],
};


function pendiente() {
  return `
    <div class="notice">
      Esta funcionalidad se encuentra en proceso de integración.
    </div>
  `;
}


function seleccionarVista() {
  switch (S.page) {
    case "create":
      return S.role === "auditor"
        ? create()
        : pendiente();

    case "home":
      return S.role === "analyst"
        ? dashAnalyst()
        : dashAuditor();

    case "catalog":
      return catalog();

    case "oversee":
      return S.role === "auditor"
        ? overview()
        : pendiente();

    case "incident":
      return incidentDetail();

    case "incidentAdmin":
      return S.role === "auditor"
        ? incidentAdmin()
        : pendiente();

    case "submit":
      return S.role === "analyst"
        ? submit()
        : pendiente();

    case "results":
      return S.role === "analyst"
        ? results()
        : pendiente();

    case "result":
      return S.role === "analyst"
        ? resultDetail()
        : pendiente();

    case "review":
      return S.role === "auditor"
        ? review()
        : pendiente();

    case "solutionAdmin":
      return S.role === "auditor"
        ? solutionAdmin()
        : pendiente();

    case "reports":
      return S.role === "auditor"
        ? reports()
        : pendiente();

    default:
      return pendiente();
  }
}


export async function render() {
  eliminarCaptcha();

  if (!S.usuario || !S.role) {
    app.innerHTML = renderLogin();
    restaurarBloqueo(actualizarAcceso);

    try {
      await iniciarCaptcha();

    } catch {
      const error = document.getElementById(
        "login-error"
      );

      if (error) {
        error.textContent =
          "No fue posible cargar la verificación de seguridad.";
      }
    }

    return;
  }

  app.innerHTML = shell(seleccionarVista());

  const entradaSolucion = document.getElementById(
    "solution-file"
  );

  if (entradaSolucion) {
    entradaSolucion.setAttribute(
      "accept",
      ".py,text/x-python"
    );
  }

  if (S.role === "auditor") {
    app.querySelectorAll(
      '[data-action="go-submit"]'
    ).forEach((boton) => boton.remove());

    app.querySelectorAll(
      '[data-page="catalog"]'
    ).forEach((boton) => {
      boton.dataset.page = "oversee";
    });
  }

  const menuMovil = app.querySelector(".mobile-nav");

  if (menuMovil) {
    const boton = document.createElement("button");

    boton.type = "button";
    boton.dataset.action = "logout";
    boton.textContent = "Cerrar sesión";

    menuMovil.append(boton);
  }
}


export async function nav(page) {
  if (!S.usuario || !S.role) {
    return;
  }

  const permitidas = PAGINAS[S.role];

  if (!permitidas?.includes(page)) {
    return;
  }

  S.page = page;

  await render();

  window.scrollTo(0, 0);
}

import { S, currentName, currentRole } from "../estado.js";
import { ico } from "./iconos.js";
import { secureAuditLogo } from "./logo.js";
import { e, initials } from "./comunes.js";

const navItems = {
  analyst: [
    ["home", "Inicio", "home"],
    ["catalog", "Catálogo de incidentes", "grid"],
    ["results", "Mis evaluaciones", "activity"],
  ],
  auditor: [
    ["home", "Inicio", "home"],
    ["create", "Crear incidente STRIDE", "plus"],
    ["oversee", "Supervisar incidentes", "layers"],
    ["review", "Scripts y evaluaciones", "code"],
    ["reports", "Generar reportes", "chart"],
  ],
};
export function shell(content) {
  const nav = navItems[S.role];
  const currentNav = nav.find(([id]) => S.page === id) || [
    S.page,
    {
      incident: "Detalle de incidente",
      submit: "Presentar solución",
      result: "Resultado de evaluación",
      incidentAdmin: "Detalle de incidente",
      solutionAdmin: "Detalle de evaluación",
    }[S.page] || "Inicio",
  ];
  const buttons = nav
    .map(
      ([id, label, icon]) =>
        `<button class="nav-button ${id === S.page ? "active" : ""}" data-page="${id}">${ico(icon)}<span>${e(label)}</span></button>`,
    )
    .join("");
  return `<div class="app-root">
      <aside class="sidebar">
      <div class="side-brand">${secureAuditLogo("dark", true)}</div>
      <div class="side-caption">Módulos de ${S.role === "auditor" ? "auditoría" : "trabajo"}</div>
      <nav aria-label="Menú principal">${buttons}</nav>
      <div class="side-footer">
      <button class="logout" data-action="logout">${ico("out")}<span>Cerrar sesión</span></button></div></aside>
      <div class="main-wrap">
      <header class="topbar">
      <div class="topbar-left">SecureAudit &nbsp; / &nbsp; <strong>${e(currentNav[1])}</strong></div>
      <div class="topbar-right"><span class="top-user"><span class="top-user-avatar">${initials(currentName())}</span><span class="account-details"><strong>${e(currentName())}</strong><small>${e(currentRole())}</small></span></span></div></header>
      <div class="mobile-nav">${nav.map(([id, label]) => `<button data-page="${id}" class="${id === S.page ? "active" : ""}">${e(label)}</button>`).join("")}</div>
      <main class="content">${content}</main></div></div>`;
}

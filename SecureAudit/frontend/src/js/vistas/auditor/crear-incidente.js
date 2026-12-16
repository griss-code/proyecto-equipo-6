import { S } from "../../estado.js";
import { ico } from "../../componentes/iconos.js";
import { pageHeader, field, fileField } from "../../componentes/comunes.js";

const scriptBox = (label, id, hint) =>
  fileField(label + " *", id, hint).replace(/accept="[^"]*"/, 'accept=".py"');
const rowHead = (t) =>
  `<div class="sa-head"><strong>${t} <span>1</span></strong>
      <button type="button" class="btn ghost sm" data-remove>Quitar</button></div>`;
const paramRow = () => `<div class="sa-row">${rowHead("Parámetro")}<div class="sa-fields">
  <label>Nombre<input class="form-control pname" required pattern=".*\\S.*" placeholder="archivo"></label>
  <label>Tipo de dato<select class="form-control"><option>Cadena</option><option>Entero</option><option>Decimal</option><option>Booleano</option></select></label>
  <label>Valor autorizado<input class="form-control" required placeholder="config.env"></label>
  <label>Obligatorio<select class="form-control"><option>Sí</option><option>No</option></select></label></div></div>`;
const argField = () =>
  '<label><span>Entrada 1</span><input class="form-control" placeholder="Ej. config.env"></label>';
const caseRow =
  () => `<div class="sa-row">${rowHead("Caso")}<div class="sa-args">${argField()}</div>
      <div class="sa-fields">
  <label>Comportamiento esperado<select class="form-control"><option>Aceptar</option><option>Rechazar</option></select></label>
  <label>Salida esperada del programa<input class="form-control" required placeholder="Ej. 600 o ENTRADA_INVALIDA"></label></div></div>`;
function syncRows() {
  const names = [...document.querySelectorAll("#sa-params .pname")];
  for (const group of document.querySelectorAll("#sa-params,#sa-cases")) {
    [...group.children].forEach((row, i) => (row.querySelector("strong span").textContent = i + 1));
  }
  for (const args of document.querySelectorAll("#sa-cases .sa-args")) {
    while (args.children.length < names.length) args.insertAdjacentHTML("beforeend", argField());
    names.forEach(
      (n, i) =>
        (args.children[i].querySelector("span").textContent =
          "Entrada " + (i + 1) + (n.value.trim() ? " · " + n.value.trim() : "")),
    );
  }
}
document.addEventListener("input", (ev) => {
  if (ev.target.matches("#sa-params .pname")) syncRows();
});
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest(
    "#create-incident-form [data-add],#create-incident-form [data-remove]",
  );
  if (!btn) return;
  if (btn.dataset.add) {
    const p = btn.dataset.add === "param",
      list = document.querySelector(p ? "#sa-params" : "#sa-cases");
    list.insertAdjacentHTML("beforeend", p ? paramRow() : caseRow());
    list.lastElementChild.querySelector("input").focus();
  } else {
    const row = btn.closest(".sa-row"),
      list = row.parentNode;
    if (list.children.length < 2) return;
    const idx = [...list.children].indexOf(row);
    if (list.id === "sa-params")
      document.querySelectorAll("#sa-cases .sa-args").forEach((a) => a.children[idx].remove());
    row.remove();
  }
  syncRows();
});
export function create() {
  const opt = [["", "Seleccionar categoría STRIDE"], ...S.categories.map((x) => [String(x.id_categoria), x.nombre])];
  return (
    pageHeader(
      "Crear incidente STRIDE",
      "Define los datos y los archivos necesarios para evaluar un escenario Linux.",
    ) +
    `<form id="create-incident-form" class="panel mt-22">
      <div class="form-section">
      <h2 class="section-title"><span class="number">A</span> Identificación del incidente</h2>
      <div class="form-grid">
      ${field("Nombre del incidente", "new-name", "text", { required: true, placeholder: "Ej. Acceso SSH directo como root" })}
      ${field("Categoría STRIDE", "new-stride", "select", { required: true, options: opt })}
      ${field("Descripción del incidente", "new-description", "textarea", { class: "span-2", required: true, placeholder: "¿Cuál es la condición insegura que debe corregirse?" })}
      ${field("Objetivo de remediación", "new-objective", "textarea", { class: "span-2", required: true, placeholder: "¿Qué debe lograr la solución del Analista?" })}
      </div></div>
      <div class="form-section">
      <h2 class="section-title"><span class="number">B</span> Contrato de ejecución</h2>
      <div class="form-grid">
      <div class="span-2">
      <h3 class="h3">Parámetros de entrada</h3><p class="form-hint">Define los argumentos en el orden en que los recibirá la solución en Python 3.</p>
      <div id="sa-params">${paramRow()}</div>
      <button type="button" class="btn secondary sm" data-add="param">＋ Agregar parámetro</button></div>
      ${field("Salida esperada", "new-expected", "text", { class: "span-2", required: true, placeholder: "Ej. 600" })}
      </div></div>
      <div class="form-section">
      <h2 class="section-title"><span class="number">C</span> Configuración del escenario y verificadores</h2>
      <div class="form-grid">
      <div class="span-2">${scriptBox("Script de inicialización", "new-initial", "inicializar.py · Crea el estado vulnerable en el directorio actual, sin red ni privilegios.")}</div>
      <div class="span-2">
      <h3 class="h3">Casos de prueba</h3><p class="form-hint">Incluye al menos un caso que se acepte y uno que se rechace. Deja vacío un argumento para probar su ausencia.</p>
      <div id="sa-cases">${caseRow()}</div>
      <button class="btn secondary sm" type="button" data-add="case">＋ Agregar caso de prueba</button></div>
      <div class="field span-2"><span class="label">Verificación de entradas</span>
      <div class="verify-methods" role="radiogroup" aria-label="Método de verificación de entradas">
      <label class="verify-option"><input type="radio" name="input-verification-method" value="automatic" checked /><span><strong>Generar automáticamente</strong><small>Usar los casos de prueba definidos por el auditor.</small></span></label>
      <label class="verify-option"><input type="radio" name="input-verification-method" value="custom" /><span><strong>Cargar script personalizado</strong><small>Seleccionar un archivo de verificación propio</small></span></label>
      </div></div>
      <div class="span-2" id="custom-input-verifier" hidden>${scriptBox("Script de verificación de entradas", "new-input", "verificar_entrada.py · Recibe los argumentos de cada caso e imprime ACEPTAR o RECHAZAR.")}</div>
      <div class="span-2">${scriptBox("Script de verificación del estado final", "new-final", "verificar_estado.py · Si el estado es correcto, termina con código 0 e imprime la salida esperada o SCRIPT APROBADO.")}</div>
      </div></div>
      
    <p
        id="incident-error"
        class="form-error"
        role="alert"
        aria-live="polite">
    </p>

    <div class="form-actions">
    
      <button class="btn primary" type="submit">${ico("check")} Crear incidente</button></div>
      </form>`
  );
}

/**
 * Registro de incidentes STRIDE mediante la API
 * de SecureAudit.
 *
 * Construye una solicitud multipart que contiene
 * los datos del incidente, los parámetros, los casos
 * de prueba y los scripts proporcionados por el auditor.
 *
 * La autorización y validación definitiva corresponden
 * al backend.
 */

import { S } from "../../estado.js";

import {
  crearIncidente,
} from "../../api/cliente.js";


const MAXIMO_BYTES_SCRIPT = 256 * 1024;

const PATRON_ARCHIVO =
  /^[A-Za-z0-9_][A-Za-z0-9_-]{0,99}\.py$/i;


/**
 * Error de validación local del formulario.
 */
export class ErrorFormulario extends Error {
  constructor(mensaje) {
    super(mensaje);
    this.name = "ErrorFormulario";
  }
}


/**
 * Causas por las que un incidente no puede ejecutarse.
 */
const INCOMPATIBILIDADES = Object.freeze({
  INCIDENTE_INVALIDO:
    "Los casos de prueba no corresponden al contrato de parámetros.",

  INICIALIZADOR:
    "El script de inicialización no terminó correctamente en el entorno aislado.",

  ESTADO_INICIAL:
    "El escenario inicial no es vulnerable: no contiene archivos o el verificador final ya lo aprueba.",

  VERIFICADOR_ENTRADA:
    "El script de verificación de entradas no clasificó los casos con el comportamiento esperado. Debe imprimir ACEPTAR o RECHAZAR.",

  VERIFICADOR:
    "El script de verificación final falló al comprobar el escenario vulnerable. Debe imprimir un resultado.",
});


export function mensajeIncompatibilidad(codigo) {
  return INCOMPATIBILIDADES[codigo] ?? null;
}


/**
 * Recupera un campo de texto obligatorio.
 */
function obtenerTexto(formulario, selector) {
  const campo = formulario.querySelector(selector);

  const valor = campo?.value.trim();

  if (!valor) {
    throw new ErrorFormulario(
      "Completa todos los campos obligatorios."
    );
  }

  return valor;
}


/**
 * Comprueba las restricciones básicas del archivo.
 */
function obtenerArchivo(formulario, selector, nombre) {
  const campo = formulario.querySelector(selector);

  const archivo = campo?.files?.[0];

  if (!archivo) {
    throw new ErrorFormulario(
      `Selecciona el archivo de ${nombre}.`
    );
  }

  if (!PATRON_ARCHIVO.test(archivo.name)) {
    throw new ErrorFormulario(
      `El archivo de ${nombre} debe tener un nombre válido y extensión .py.`
    );
  }

  if (archivo.size === 0) {
    throw new ErrorFormulario(
      `El archivo de ${nombre} está vacío.`
    );
  }

  if (archivo.size > MAXIMO_BYTES_SCRIPT) {
    throw new ErrorFormulario(
      `El archivo de ${nombre} supera los 256 KiB.`
    );
  }

  return archivo;
}


/**
 * Recupera los parámetros de entrada respetando
 * el orden definido por el auditor.
 */
function obtenerParametros(formulario) {
  const filas = [
    ...formulario.querySelectorAll(
      "#sa-params .sa-row"
    ),
  ];

  if (!filas.length) {
    throw new ErrorFormulario(
      "Debes registrar al menos un parámetro."
    );
  }

  const nombres = new Set();

  const parametros = filas.map((fila, indice) => {
    const [
      nombre,
      tipo,
      valor,
      obligatorio,
    ] = fila.querySelectorAll("input, select");

    const identificador = nombre.value.trim();

    if (!identificador || !valor.value.trim()) {
      throw new ErrorFormulario(
        `Completa el parámetro ${indice + 1}.`
      );
    }

    const clave = identificador.toLowerCase();

    if (nombres.has(clave)) {
      throw new ErrorFormulario(
        "Los parámetros deben tener nombres diferentes."
      );
    }

    nombres.add(clave);

    return {
      nombre: identificador,
      tipo_dato: tipo.value,
      valor_autorizado: valor.value,
      obligatorio: obligatorio.value === "Sí",
      posicion: indice + 1,
    };
  });

  return {
    parametros,
  };
}


/**
 * Construye los casos de prueba.
 *
 * Los argumentos ausentes se representan mediante null.
 */
function obtenerCasos(formulario, parametros, automatico) {
  const filas = [
    ...formulario.querySelectorAll(
      "#sa-cases .sa-row"
    ),
  ];

  if (!filas.length) {
    throw new ErrorFormulario(
      "Registra al menos un caso de prueba."
    );
  }

  const casos = filas.map((fila, indice) => {
    const entradas = [
      ...fila.querySelectorAll(".sa-args input"),
    ];

    if (entradas.length !== parametros.length) {
      throw new ErrorFormulario(
        `El caso ${indice + 1} no corresponde al contrato de parámetros.`
      );
    }

    const argumentos = entradas.map(
      (entrada) => entrada.value === ""
        ? null
        : entrada.value
    );

    const comportamiento = fila
      .querySelector("select")
      .value
      .toUpperCase();

    if (
      !["ACEPTAR", "RECHAZAR"]
        .includes(comportamiento)
    ) {
      throw new ErrorFormulario(
        "El comportamiento seleccionado es inválido."
      );
    }

    const autorizados = parametros.every(
      (parametro, posicion) => argumentos[posicion] === null
        ? !parametro.obligatorio
        : argumentos[posicion] === parametro.valor_autorizado
    );

    if (automatico && comportamiento === "ACEPTAR" && !autorizados) {
      throw new ErrorFormulario(
        `El caso ${indice + 1} acepta valores distintos de los autorizados.`
      );
    }

    if (comportamiento === "RECHAZAR" && autorizados) {
      throw new ErrorFormulario(
        `El caso ${indice + 1} rechaza los valores autorizados.`
      );
    }

    const salida = fila
      .querySelector(".sa-fields input")
      .value
      .trim();

    if (!salida) {
      throw new ErrorFormulario(
        `Indica la salida esperada del caso ${indice + 1}.`
      );
    }

    return {
      argumentos,
      comportamiento_esperado: comportamiento,
      salida_esperada: salida,
    };
  });

  for (const comportamiento of ["ACEPTAR", "RECHAZAR"]) {
    if (!casos.some(
      (caso) => caso.comportamiento_esperado === comportamiento
    )) {
      throw new ErrorFormulario(
        "Registra al menos un caso que se acepte y uno que se rechace."
      );
    }
  }

  return {
    casos,
  };
}


/**
 * Construye la solicitud multipart.
 */
export function construirFormulario(formulario) {
  if (!(formulario instanceof HTMLFormElement)) {
    throw new ErrorFormulario(
      "El formulario es inválido."
    );
  }

  const categoria = Number(
    obtenerTexto(formulario, "#new-stride")
  );

  if (
    !Number.isSafeInteger(categoria) ||
    categoria <= 0 ||
    !S.categories.some(
      (elemento) => elemento.id_categoria === categoria
    )
  ) {
    throw new ErrorFormulario(
      "Selecciona una categoría STRIDE válida."
    );
  }

  const metodo = formulario.querySelector(
    'input[name="input-verification-method"]:checked'
  )?.value;

  if (!["automatic", "custom"].includes(metodo)) {
    throw new ErrorFormulario(
      "Selecciona el método de verificación."
    );
  }

  const personalizado = metodo === "custom";

  const incidente = {
    nombre: obtenerTexto(
      formulario,
      "#new-name"
    ),

    descripcion: obtenerTexto(
      formulario,
      "#new-description"
    ),

    objetivo_remediacion: obtenerTexto(
      formulario,
      "#new-objective"
    ),

    salida_esperada: obtenerTexto(
      formulario,
      "#new-expected"
    ),

    modo_verificacion_entrada: personalizado
      ? "PERSONALIZADO"
      : "AUTOMATICO",

    id_categoria: categoria,
  };

  const parametros = obtenerParametros(formulario);

  const casos = obtenerCasos(
    formulario,
    parametros.parametros,
    !personalizado
  );

  if (!casos.casos.some(
    (caso) =>
      caso.comportamiento_esperado === "ACEPTAR" &&
      caso.salida_esperada === incidente.salida_esperada
  )) {
    throw new ErrorFormulario(
      "La salida esperada del incidente debe coincidir con la de un caso que se acepte."
    );
  }

  const inicializacion = obtenerArchivo(
    formulario,
    "#new-initial",
    "inicialización"
  );

  const verificacionFinal = obtenerArchivo(
    formulario,
    "#new-final",
    "verificación final"
  );

  const datos = new FormData();

  datos.append(
    "incidente",
    JSON.stringify(incidente)
  );

  datos.append(
    "parametros",
    JSON.stringify(parametros)
  );

  datos.append(
    "casos_prueba",
    JSON.stringify(casos)
  );

  datos.append(
    "inicializacion",
    inicializacion
  );

  datos.append(
    "verificacion_final",
    verificacionFinal
  );

  if (personalizado) {
    const verificacionEntrada = obtenerArchivo(
      formulario,
      "#new-input",
      "verificación de entradas"
    );

    datos.append(
      "verificacion_entrada",
      verificacionEntrada
    );
  }

  return datos;
}


/**
 * Envía el incidente al backend.
 */
export async function addIncident(formulario) {
  if (S.role !== "auditor") {
    throw new ErrorFormulario(
      "Esta operación requiere el rol de auditor."
    );
  }

  const datos = construirFormulario(formulario);

  const resultado = await crearIncidente(datos);

  if (
    !resultado ||
    !Number.isSafeInteger(resultado.id_incidente) ||
    resultado.id_incidente <= 0
  ) {
    throw new ErrorFormulario(
      "No se pudo confirmar el registro. Consulta el catálogo antes de volver a enviar."
    );
  }

  return resultado.id_incidente;
}
"""
Motor genérico de evaluación de casos de prueba.

Ejecuta cada caso en un entorno nuevo y aplica el contrato común a
todos los incidentes. No los conoce ni accede a PostgreSQL.

- Entrada aceptada: la salida es la esperada, el verificador final
  confirma el estado y no existen efectos indebidos.
- Entrada rechazada: la salida es la esperada y el escenario no
  cambia.
"""

import json

from pathlib import Path

from app.core.ejecuciones.contrato import (
    MAXIMO_CODIGO_PROPIO,
    cambio_distinto_de_permisos,
    confirma_estado,
    escenario_accesible,
    obtener_salida,
    permisos_modificados,
    terminacion_normal,
)

from app.core.ejecuciones.modelos import (
    Caso,
    Comportamiento,
    Escenario,
    Instantanea,
    Motivo,
    Proceso,
    ResultadoEjecucion,
    Veredicto,
)

from app.infraestructura.contenedores.cliente import ClienteDocker

from app.infraestructura.contenedores.entorno import (
    EntornoAislado,
    leer_guion,
)


class _FalloPropio(Exception):
    """Fallo de un script registrado, ajeno a la solución."""

    def __init__(self, motivo: Motivo) -> None:
        """Conserva la causa."""
        super().__init__(motivo.value)
        self.motivo = motivo


def _comprobar_proceso(
    caso: Caso,
    proceso: Proceso,
) -> Motivo | None:
    """
    Comprueba la terminación y la salida de la solución.

    Al rechazar una entrada se admite un código distinto de cero,
    por ser la convención habitual para indicar un error.

    Returns:
        Causa del rechazo o None si es correcta.
    """
    if proceso.tiempo_agotado:
        return Motivo.TIEMPO_AGOTADO

    if proceso.salida_excedida:
        return Motivo.SALIDA_EXCEDIDA

    if proceso.memoria_excedida:
        return Motivo.MEMORIA_EXCEDIDA

    maximo = (
        0
        if caso.comportamiento is Comportamiento.ACEPTAR
        else MAXIMO_CODIGO_PROPIO
    )

    if not 0 <= proceso.codigo <= maximo:
        return Motivo.TERMINACION_INCORRECTA

    if obtener_salida(proceso) != caso.salida_esperada:
        return Motivo.SALIDA_INCORRECTA

    return None


def _inicializar(
    entorno: EntornoAislado,
    escenario: Escenario,
) -> None:
    """
    Crea el estado vulnerable.

    Raises:
        _FalloPropio: Si el inicializador no termina correctamente.
    """
    if not terminacion_normal(
        entorno.ejecutar_script(
            "inicializador",
            escenario.inicializador,
        )
    ):
        raise _FalloPropio(Motivo.INICIALIZADOR)


def _estado_confirmado(
    entorno: EntornoAislado,
    escenario: Escenario,
    caso: Caso,
) -> bool:
    """
    Ejecuta el verificador final.

    Es la última etapa del entorno: puede escribir en el escenario,
    por ejemplo para simular un reinicio.

    Raises:
        _FalloPropio: Si excede los límites de recursos.
    """
    verificacion = entorno.ejecutar_script(
        "verificador",
        escenario.verificador,
        caso.argumentos_presentes,
    )

    if (
        verificacion.tiempo_agotado
        or verificacion.salida_excedida
        or verificacion.memoria_excedida
    ):
        raise _FalloPropio(Motivo.VERIFICADOR)

    return confirma_estado(verificacion, (caso.salida_esperada,))


class _Evaluador:
    """Evalúa los casos de una solución."""

    def __init__(
        self,
        cliente: ClienteDocker,
        directorio_temporal: Path,
        escenario: Escenario,
        solucion: bytes,
    ) -> None:
        """Conserva los datos comunes a los casos."""
        self._cliente = cliente
        self._directorio = directorio_temporal
        self._escenario = escenario
        self._solucion = solucion

    def _entorno(self) -> EntornoAislado:
        """Prepara un entorno nuevo."""
        return EntornoAislado(self._cliente, self._directorio)

    def _bastan_permisos(
        self,
        caso: Caso,
        permisos: dict[str, int],
    ) -> bool:
        """
        Indica si estos permisos remedian por sí solos el incidente.

        Los aplica sobre un escenario nuevo, sin la solución.
        """
        with self._entorno() as entorno:
            _inicializar(entorno, self._escenario)

            # Puede fallar si la solución cerró un directorio.
            if not terminacion_normal(
                entorno.ejecutar_script(
                    "permisos",
                    leer_guion("permisos.py"),
                    (json.dumps(permisos),),
                )
            ):
                return False

            return _estado_confirmado(
                entorno,
                self._escenario,
                caso,
            )

    def _efecto_indebido(
        self,
        caso: Caso,
        inicial: Instantanea,
        final: Instantanea,
    ) -> Motivo | None:
        """
        Busca cambios innecesarios para la remediación.

        Si basta con cambiar permisos, no debe cambiar nada más, y
        cada permiso modificado debe ser necesario. En los demás
        incidentes los contenidos forman parte de la remediación y
        corresponde al verificador final limitar sus cambios.
        """
        permisos = permisos_modificados(inicial, final)
        otro = cambio_distinto_de_permisos(inicial, final)

        # El estado inicial no está remediado: sin permisos
        # modificados, los demás cambios son necesarios.
        if not permisos:
            return None

        if otro is not None:
            return (
                otro
                if self._bastan_permisos(caso, permisos)
                else None
            )

        if len(permisos) > 1:
            for ruta in permisos:
                resto = {
                    otra: valor
                    for otra, valor in permisos.items()
                    if otra != ruta
                }

                if self._bastan_permisos(caso, resto):
                    return Motivo.ESCENARIO_MODIFICADO

        return None

    def evaluar_caso(self, caso: Caso) -> Motivo | None:
        """
        Ejecuta la solución con los argumentos de un caso.

        Returns:
            Causa del rechazo o None si es satisfactorio.

        Raises:
            _FalloPropio: Si falla un script del incidente.
            ErrorContenedores: Si falla el entorno.
        """
        with self._entorno() as entorno:
            _inicializar(entorno, self._escenario)
            inicial = entorno.obtener_instantanea()

            # Al regresar, terminaron todos sus procesos.
            motivo = _comprobar_proceso(
                caso,
                entorno.ejecutar_script(
                    "solucion",
                    self._solucion,
                    caso.argumentos_presentes,
                ),
            )

            if motivo is not None:
                return motivo

            final = entorno.obtener_instantanea()

            if caso.comportamiento is Comportamiento.RECHAZAR:
                if final == inicial:
                    return None

                return (
                    cambio_distinto_de_permisos(inicial, final)
                    or Motivo.ESCENARIO_MODIFICADO
                )

            if not escenario_accesible(inicial, final):
                return Motivo.OBJETO_SUSTITUIDO

            if not _estado_confirmado(
                entorno,
                self._escenario,
                caso,
            ):
                return Motivo.ESTADO_INCORRECTO

        return self._efecto_indebido(caso, inicial, final)


def evaluar_casos(
    cliente: ClienteDocker,
    directorio_temporal: Path,
    escenario: Escenario,
    solucion: bytes,
) -> Veredicto:
    """
    Evalúa los casos en secuencia hasta el primero no satisfactorio.

    Args:
        cliente: Cliente del daemon rootless.
        directorio_temporal: Directorio privado del trabajador.
        escenario: Scripts íntegros y casos del incidente.
        solucion: Contenido íntegro de la solución.

    Returns:
        Veredicto de la solución.

    Raises:
        ErrorContenedores: Si falla el entorno o su limpieza.
    """
    evaluador = _Evaluador(
        cliente,
        directorio_temporal,
        escenario,
        solucion,
    )

    for caso in escenario.casos:
        try:
            motivo = evaluador.evaluar_caso(caso)

        except _FalloPropio as error:
            return Veredicto(
                ResultadoEjecucion.ERROR,
                error.motivo,
                caso.id_caso,
            )

        if motivo is not None:
            return Veredicto(
                ResultadoEjecucion.RECHAZADA,
                motivo,
                caso.id_caso,
            )

    return Veredicto(
        ResultadoEjecucion.APROBADA,
        Motivo.CASOS_SATISFACTORIOS,
    )

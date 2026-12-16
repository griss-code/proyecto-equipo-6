"""
Publicación de la interfaz web de SecureAudit.

Permite servir el documento HTML, las hojas de estilo,
los módulos JavaScript y los recursos gráficos desde
el mismo origen HTTPS utilizado por la API.

La publicación se limita a los directorios destinados
a los recursos públicos de la interfaz.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles


DIRECTORIO_FRONTEND = (
    Path(__file__).resolve().parents[3]
    / "frontend"
)

DOCUMENTO_PRINCIPAL = DIRECTORIO_FRONTEND / "index.html"

# Permite conservar los archivos, pero obliga a comprobar si cambiaron.
# Evita que el navegador combine módulos de versiones distintas.
REVALIDAR = {"Cache-Control": "no-cache"}


class ArchivosRevalidados(StaticFiles):
    """Archivos estáticos que el navegador valida antes de usarlos."""

    def file_response(self, *args, **kwargs) -> Response:
        """Agrega la política, también a las respuestas 304."""
        respuesta = super().file_response(*args, **kwargs)
        respuesta.headers.update(REVALIDAR)

        return respuesta


def configurar_frontend(app: FastAPI) -> None:
    """
    Registra los recursos públicos de la interfaz web.

    Args:
        app: Aplicación principal de FastAPI.
    """

    @app.get(
        "/",
        include_in_schema=False,
    )
    def mostrar_inicio() -> FileResponse:
        """
        Entrega el documento principal de SecureAudit.
        """

        return FileResponse(
            path=DOCUMENTO_PRINCIPAL,
            media_type="text/html",
            headers={
                **REVALIDAR,
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "same-origin",
            },
        )

    app.mount(
        "/src/css",
        ArchivosRevalidados(
            directory=DIRECTORIO_FRONTEND / "src" / "css",
            follow_symlink=False,
        ),
        name="estilos",
    )

    app.mount(
        "/src/js",
        ArchivosRevalidados(
            directory=DIRECTORIO_FRONTEND / "src" / "js",
            follow_symlink=False,
        ),
        name="javascript",
    )

    app.mount(
        "/img",
        StaticFiles(
            directory=DIRECTORIO_FRONTEND / "img",
            follow_symlink=False,
        ),
        name="imagenes",
    )

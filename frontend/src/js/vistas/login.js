/**
 * Vista de autenticación de SecureAudit.
 *
 * Conserva la identidad visual de la aplicación
 * e incorpora el componente Cloudflare Turnstile.
 */

import {
  secureAuditLogo,
} from "../componentes/logo.js";

/**
 * Representa la animación original del acceso.
 */
function animatedLoginPanel() {
  return `
        <iframe
            class="original-animation"
            title="Animación de SecureAudit"
            sandbox
            src="img/animacion/login.html">
        </iframe>
    `;
}

/**
 * Construye el formulario de inicio de sesión.
 */
export function renderLogin() {
  return `
        <main class="login-shell">

            <section class="login-panel">

                <div class="login-brand">
                    ${secureAuditLogo()}
                </div>

                <div class="login-content">

                    <h1>Iniciar sesión</h1>

                    <form
                        id="login-form"
                        method="post"
                        action="/api/autenticacion/login">

                        <div class="field">

                            <label
                                class="label"
                                for="login-user">
                                Usuario
                                <span class="required">*</span>
                            </label>

                            <input
                                class="form-control"
                                id="login-user"
                                name="nombre_usuario"
                                type="text"
                                placeholder="Usuario"
                                autocomplete="username"
                                maxlength="50"
                                autocapitalize="none"
                                spellcheck="false"
                                required>

                        </div>

                        <div class="field">

                            <label
                                class="label"
                                for="login-password">
                                Contraseña
                                <span class="required">*</span>
                            </label>

                            <input
                                class="form-control"
                                id="login-password"
                                name="contrasena"
                                type="password"
                                placeholder="Contraseña"
                                autocomplete="current-password"
                                required>

                        </div>

                        <div
                            id="turnstile-container">
                        </div>

                        <p
                            class="form-error"
                            id="login-error"
                            role="alert"
                            aria-live="polite">
                        </p>

                        <button
                            id="login-button"
                            class="btn primary full"
                            type="submit"
                            disabled>
                            Iniciar sesión
                        </button>

                    </form>

                </div>

                <footer class="login-bottom">
                    SecureAudit
                </footer>

            </section>

            <aside class="login-art">
                ${animatedLoginPanel()}
            </aside>

        </main>
    `;
}
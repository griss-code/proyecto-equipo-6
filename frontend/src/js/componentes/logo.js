export const secureAuditLogo = (theme = "light", compact = false) => {
  const wordClass = theme === "dark" ? "sa-logo on-dark" : "sa-logo";
  return `<span class="${wordClass}${compact ? " compact" : ""}" aria-label="SecureAudit"><img class="sa-mark" src="img/logos/${theme}.svg" alt=""><span class="sa-word"><span>Secure</span><span class="accent">Audit</span></span></span>`;
};

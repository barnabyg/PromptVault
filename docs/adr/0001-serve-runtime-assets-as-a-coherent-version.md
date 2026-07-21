# Serve runtime assets as a coherent version

PromptVault serves build-free JavaScript modules that depend on one another, and independently cached versions previously combined into a broken UI. The root HTML is therefore served with `Cache-Control: no-store`, and every runtime CSS and JavaScript URL receives the same content-derived version. Any asset change invalidates the complete runtime set; this sacrifices some fine-grained caching so the browser can never assemble an incompatible mixture of frontend modules.

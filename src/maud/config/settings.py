"""Configuração Django. Tudo que muda por ambiente vem de variável de ambiente."""

import os
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _env_bool(name: str, default: bool = False) -> bool:
    return _env(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


BASE_DIR = Path(__file__).resolve().parents[3]


def _load_dotenv(path: Path) -> None:
    """Lê .env local (só desenvolvimento). Variável já definida no ambiente sempre vence."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        value = value.strip()
        # Aspas em volta saem, como faz o docker compose: o mesmo .env vale nos dois lados.
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(name.strip(), value)


_load_dotenv(BASE_DIR / ".env")

DEBUG = _env_bool("DJANGO_DEBUG", default=False)
SECRET_KEY = _env("DJANGO_SECRET_KEY") or ("dev-only-insecure-key" if DEBUG else "")
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY é obrigatória fora de DEBUG")
ALLOWED_HOSTS = [
    h.strip() for h in _env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h
]
# Endereços com https na frente de um proxy (ex.: tailscale serve). Sem isso o "Entrar" falha
# com erro de CSRF, porque o navegador diz https e o Django recebe http.
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in _env("DJANGO_CSRF_TRUSTED_ORIGINS").split(",") if o.strip()
]

# Chaves de API aceitas no header X-Api-Key (ver maud.shared.http).
MAUD_API_KEYS = [k.strip() for k in _env("MAUD_API_KEYS").split(",") if k.strip()]
# API: listas paginadas por limit/offset (padrão 100 por página, no máximo 500)
NINJA_PAGINATION_PER_PAGE = 100
NINJA_PAGINATION_MAX_LIMIT = 500
# Painel: rentabilidade com DADOS DE EXEMPLO (só para ver o desenho enquanto não há fechamento).
# Liga só em desenvolvimento; em produção o painel mostra "sem fechamento" (ADR 0008).
PANEL_DEMO_RETURNS = DEBUG and _env_bool("PANEL_DEMO_RETURNS", default=True)
if DEBUG and not MAUD_API_KEYS:
    MAUD_API_KEYS = ["dev-key"]

# Fallback temporário até o cálculo de preço da apólice entrar em produção. A resposta da API
# o marca como PRELIMINARY e is_default=true; desligar remove o fallback sem apagar histórico.
ENABLE_DEFAULT_POLICY_PRICE = _env_bool("ENABLE_DEFAULT_POLICY_PRICE", default=True)
DEFAULT_POLICY_PRICE = _env("DEFAULT_POLICY_PRICE", "10")

# App de passivo: só a leitura do que está em aberto, antes de inativar, encerrar ou expirar
# (ADR 0015). Sem URL ou chave, essas três ações são recusadas (open_items_unavailable).
SHAREHOLDER_API_URL = _env("SHAREHOLDER_API_URL")
SHAREHOLDER_API_KEY = _env("SHAREHOLDER_API_KEY")
SHAREHOLDER_API_TIMEOUT_SECONDS = int(_env("SHAREHOLDER_API_TIMEOUT_SECONDS", "5"))

# Cache em Redis (ADR 0017; leia maud/shared/cache.py antes de cachear). Sem REDIS_URL, nada é
# guardado: nunca use cache de memória do processo, que não vê a troca de geração dos outros.
REDIS_URL = _env("REDIS_URL")
CACHE_TTL_SECONDS = int(_env("CACHE_TTL_SECONDS", "300"))
REDIS_RETRY_SECONDS = int(_env("REDIS_RETRY_SECONDS", "30"))
CACHES = {
    "default": (
        {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "KEY_PREFIX": "management",
            "TIMEOUT": CACHE_TTL_SECONDS,
            "OPTIONS": {
                "serializer": "maud.shared.cache.JsonSerializer",
                "socket_connect_timeout": 1,
                "socket_timeout": 1,
            },
        }
        if REDIS_URL
        else {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}
    )
}

# Webhook de saída (avisos do outbox). Sem URL, os avisos ficam na fila até configurar.
WEBHOOK_URL = _env("WEBHOOK_URL")
WEBHOOK_SECRET = _env("WEBHOOK_SECRET")

# Cotações diárias (BCB PTAX e FRED, públicas). Desligue onde não houver internet.
MARKET_DATA_ENABLED = _env_bool("MARKET_DATA_ENABLED", True)
MARKET_DATA_TIMEOUT_SECONDS = int(_env("MARKET_DATA_TIMEOUT_SECONDS", "20"))
MARKET_DATA_LOOKBACK_BUSINESS_DAYS = int(_env("MARKET_DATA_LOOKBACK_BUSINESS_DAYS", "5"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "ninja",
    # Módulos, de baixo para cima (mesma ordem das camadas do import-linter).
    "maud.shared",
    "maud.modules.branding",
    "maud.modules.entities",
    "maud.modules.assets",
    "maud.modules.providers",
    "maud.modules.products",
    "maud.modules.accounts",
    "maud.modules.transactions",
    "maud.modules.positions",
    "maud.modules.onboarding",
    "maud.modules.example",
    "maud.web",  # telas (ADR 0010): casca, login, painel
    "maud.jobs",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serve o staticfiles/ (admin), sem nginx
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "maud.web.middleware.DisplayPreferencesMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "maud.config.urls"
WSGI_APPLICATION = "maud.config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Raiz do pacote: a tela de cada slice mora ao lado do handler (features/<slice>/page.html).
        "DIRS": [BASE_DIR / "src" / "maud"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "maud.web.context_processors.shell",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": _env("POSTGRES_HOST", "127.0.0.1"),
        "PORT": _env("POSTGRES_PORT", "5435"),
        "NAME": _env("POSTGRES_DB", "maud_glina_management"),
        "USER": _env("POSTGRES_USER", "maud"),
        "PASSWORD": _env("POSTGRES_PASSWORD", "maud"),
        "ATOMIC_REQUESTS": False,  # transações são explícitas nos handlers
        "CONN_MAX_AGE": 60,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "UTC"  # tudo gravado em UTC; data-base é campo date explícito
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # gerado pelo collectstatic no build da imagem
# Arquivos enviados pela tela (ADR 0010). Hoje a pasta media/ (fora do git, volume no Docker);
# em produção, um storage de objetos: troque só o "default" abaixo. O código usa sempre o storage.
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "media/"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": _env("LOG_LEVEL", "INFO")},
}

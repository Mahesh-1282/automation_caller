"""Settings for automation_caller.

Sources, highest priority first:
  1. real environment variables
  2. automation_caller/.env
  3. the Tenent app's .env (TENENT_ENV_FILE) — only for the Supabase / Telegram
     values, so those secrets live in one place instead of being copied here.

`runtime/active_providers.json` (written by scripts/preflight_check.py) records
which providers and models actually worked; the routers prefer those picks.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = ROOT / "runtime"
ACTIVE_PROVIDERS_FILE = RUNTIME_DIR / "active_providers.json"

# Tenent env name -> our name
_TENENT_FALLBACKS = {
    "SUPABASE_URL": ("SUPABASE_URL", "PUBLIC_SUPABASE_URL"),
    "SUPABASE_SERVICE_ROLE_KEY": ("SUPABASE_SERVICE_ROLE_KEY",),
    "TELEGRAM_BOT_TOKEN": ("TELEGRAM_BOT_TOKEN",),
}


def _csv(value: str) -> list[str]:
    return [p.strip().lower() for p in value.split(",") if p.strip()]


@dataclass
class Settings:
    nvidia_api_key: str = ""
    groq_api_key: str = ""
    gemini_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    llm_provider_order: list[str] = field(default_factory=lambda: ["nvidia", "groq", "gemini", "ollama"])
    model_overrides: dict[str, str] = field(default_factory=dict)

    stt_provider_order: list[str] = field(default_factory=lambda: ["groq", "mlx", "local"])
    groq_stt_model: str = "whisper-large-v3-turbo"
    local_whisper_model: str = "large-v3-turbo"
    mlx_whisper_model: str = "mlx-community/whisper-large-v3-turbo"

    supabase_url: str = ""
    supabase_service_role_key: str = ""
    telegram_bot_token: str = ""
    tenent_env_file: str = ""
    tenent_env_loaded: bool = False

    default_max_beds_per_variant: int = 25

    # Tenent server-to-server API (docs/TENENT-CONTRACT.md)
    tenent_base_url: str = "https://tenent.jntuhostelkhastalu.workers.dev"
    caller_shared_secret: str = ""
    caller_pepper: str = ""
    # Just-in-time phone lookup for onboarding leads (Place Details Enterprise)
    google_maps_api_key: str = ""
    places_daily_cap: int = 30
    # Where call state lives: "supabase" once migrations 001+002 are applied, else a local JSON file
    store: str = "auto"
    transport: str = "simulator"

    @classmethod
    def load(cls, env_file: Path | None = None) -> "Settings":
        local = {k: v for k, v in dotenv_values(env_file or ROOT / ".env").items() if v}
        merged = {**local, **{k: v for k, v in os.environ.items() if v}}

        def get(name: str, default: str = "") -> str:
            return (merged.get(name) or default).strip()

        tenent_path = Path(get("TENENT_ENV_FILE", "../Tenent/.env"))
        if not tenent_path.is_absolute():
            tenent_path = (ROOT / tenent_path).resolve()
        tenent = {k: v for k, v in dotenv_values(tenent_path).items() if v} if tenent_path.is_file() else {}

        def get_with_tenent(name: str) -> str:
            if get(name):
                return get(name)
            for alias in _TENENT_FALLBACKS[name]:
                if tenent.get(alias):
                    return tenent[alias].strip()
            return ""

        overrides = {
            p: get(f"{p.upper()}_MODEL") for p in ("nvidia", "groq", "gemini", "ollama") if get(f"{p.upper()}_MODEL")
        }
        return cls(
            nvidia_api_key=get("NVIDIA_API_KEY"),
            groq_api_key=get("GROQ_API_KEY"),
            gemini_api_key=get("GEMINI_API_KEY"),
            ollama_base_url=get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
            llm_provider_order=_csv(get("LLM_PROVIDER_ORDER", "nvidia,groq,gemini,ollama")),
            model_overrides=overrides,
            stt_provider_order=_csv(get("STT_PROVIDER_ORDER", "groq,mlx,local")),
            groq_stt_model=get("GROQ_STT_MODEL", "whisper-large-v3-turbo"),
            local_whisper_model=get("LOCAL_WHISPER_MODEL", "large-v3-turbo"),
            mlx_whisper_model=get("MLX_WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo"),
            supabase_url=get_with_tenent("SUPABASE_URL").rstrip("/"),
            supabase_service_role_key=get_with_tenent("SUPABASE_SERVICE_ROLE_KEY"),
            telegram_bot_token=get_with_tenent("TELEGRAM_BOT_TOKEN"),
            tenent_env_file=str(tenent_path),
            tenent_env_loaded=bool(tenent),
            default_max_beds_per_variant=int(get("DEFAULT_MAX_BEDS_PER_VARIANT", "25")),
            tenent_base_url=get("TENENT_BASE_URL", "https://tenent.jntuhostelkhastalu.workers.dev").rstrip("/"),
            caller_shared_secret=get("CALLER_SHARED_SECRET"),
            caller_pepper=get("CALLER_PEPPER"),
            google_maps_api_key=get("GOOGLE_MAPS_API_KEY"),
            places_daily_cap=int(get("PLACES_DAILY_CAP", "30")),
            store=get("CALLER_STORE", "auto").lower(),
            transport=get("CALLER_TRANSPORT", "simulator").lower(),
        )


def load_active_providers() -> dict:
    """Preflight's verified picks, or {} if preflight has not run yet."""
    try:
        return json.loads(ACTIVE_PROVIDERS_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_active_providers(data: dict) -> Path:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    ACTIVE_PROVIDERS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    return ACTIVE_PROVIDERS_FILE

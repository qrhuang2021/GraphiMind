from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class GenerationModelOption:
    id: str
    label: str
    is_default: bool = False


GENERATION_MODEL_CATALOG: tuple[GenerationModelOption, ...] = (
    GenerationModelOption(id="gpt-5.5", label="GPT-5.5", is_default=True),
    GenerationModelOption(id="gpt-5.5-pro", label="GPT-5.5 Pro"),
    GenerationModelOption(id="gpt-5.4", label="GPT-5.4"),
    GenerationModelOption(id="gpt-5.4-mini", label="GPT-5.4 Mini"),
    GenerationModelOption(id="gpt-5.4-nano", label="GPT-5.4 Nano"),
)


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./data/graphimind.sqlite3"
    jiekou_api_key: str | None = None
    jiekou_base_url: str = "https://api.highwayapi.ai/openai/v1"
    jiekou_chat_url: str | None = None
    jiekou_tool_mode: Literal["tools", "functions"] = "tools"
    generation_model_catalog: tuple[GenerationModelOption, ...] = (
        GENERATION_MODEL_CATALOG
    )

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> Settings:
        local_env = _load_local_env(env_file)
        return cls(
            database_url=_setting(
                "GRAPHIMIND_DATABASE_URL", local_env, cls.database_url
            ),
            jiekou_api_key=_setting("JIEKOU_API_KEY", local_env),
            jiekou_base_url=_first_setting(
                ("JIEKOU_BASE_URL", "JIEKOU_OPENAI_BASE_URL"),
                local_env,
                cls.jiekou_base_url,
            ),
            jiekou_chat_url=_setting("JIEKOU_OPENAI_CHAT_URL", local_env),
            jiekou_tool_mode=_tool_mode_setting(local_env),
        )

    @property
    def default_generation_model(self) -> str:
        default = next(
            (option for option in self.generation_model_catalog if option.is_default),
            self.generation_model_catalog[0],
        )
        return default.id


def _setting(
    name: str, local_env: dict[str, str], default: str | None = None
) -> str | None:
    if name in os.environ:
        return os.environ[name]
    return local_env.get(name, default)


def _first_setting(
    names: tuple[str, ...], local_env: dict[str, str], default: str
) -> str:
    for name in names:
        value = _setting(name, local_env)
        if value:
            return value
    return default


def _load_local_env(env_file: Path | None = None) -> dict[str, str]:
    path = env_file or Path(__file__).resolve().parents[3] / ".env"
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key:
            continue
        values[key] = _strip_env_value(value.strip())
    return values


def _strip_env_value(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def _tool_mode_setting(local_env: dict[str, str]) -> Literal["tools", "functions"]:
    value = (_setting("JIEKOU_TOOL_MODE", local_env, "tools") or "tools").lower()
    return "functions" if value == "functions" else "tools"

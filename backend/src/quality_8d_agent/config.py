"""Application settings with safe environment variable fallback."""

from __future__ import annotations

import os
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration for quality-8d-agent."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_api_key: str = Field(default="", repr=False)
    zhipu_api_key: str = Field(default="", repr=False)
    glm_api_key: str = Field(default="", repr=False)
    dashscope_api_key: str = Field(default="", repr=False)
    llm_base_url: str = Field(default="https://open.bigmodel.cn/api/paas/v4/")
    llm_model: str = Field(default="glm-4-flash")
    embedding_model: str = Field(default="embedding-3")
    enable_embeddings: bool = Field(default=False)
    db_path: str = Field(default=str(BACKEND_ROOT / "data" / "quality_8d.db"))
    max_steps: int = Field(default=10, ge=1, le=30)
    max_repairs: int = Field(default=2, ge=0, le=5)
    request_timeout_seconds: float = Field(default=60.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    llm_retry_base_delay: float = Field(default=0.75, ge=0.0, le=30.0)
    llm_reasoning_effort: str = Field(default="")

    def resolve_api_key(self) -> str:
        """Return endpoint-appropriate API key without leaking secrets."""
        if self.llm_api_key.strip():
            return self.llm_api_key.strip()

        base_lower = self.llm_base_url.lower()
        if "bigmodel.cn" in base_lower or "z.ai" in base_lower:
            for val in (
                self.zhipu_api_key,
                os.environ.get("ZHIPU_API_KEY", ""),
                self.glm_api_key,
                os.environ.get("GLM_API_KEY", ""),
            ):
                if val.strip():
                    return val.strip()
            return ""

        if "dashscope" in base_lower:
            for val in (
                self.dashscope_api_key,
                os.environ.get("DASHSCOPE_API_KEY", ""),
            ):
                if val.strip():
                    return val.strip()
            return ""

        for val in (
            self.zhipu_api_key,
            os.environ.get("ZHIPU_API_KEY", ""),
            self.glm_api_key,
            os.environ.get("GLM_API_KEY", ""),
            self.dashscope_api_key,
            os.environ.get("DASHSCOPE_API_KEY", ""),
        ):
            if val.strip():
                return val.strip()
        return ""

    def resolve_db_path(self) -> Path:
        """Resolve database path relative to backend root when not absolute."""
        p = Path(self.db_path)
        if not p.is_absolute():
            p = BACKEND_ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def resolve_eval_reports_dir(self) -> Path:
        """Return eval_reports directory under backend root, creating it if needed."""
        reports_dir = BACKEND_ROOT / "eval_reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        return reports_dir

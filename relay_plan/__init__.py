"""Relay-plan deterministic planner, model router, and OpenAI-compatible client."""

from .client import RelayClient
from .router import DEFAULT_BASE_URL, ROLE_REGISTRY, build_plan, get_model_config, list_models_info
from .tools import register_relay_tools

__all__ = [
    "DEFAULT_BASE_URL",
    "ROLE_REGISTRY",
    "RelayClient",
    "build_plan",
    "get_model_config",
    "list_models_info",
    "register_relay_tools",
]

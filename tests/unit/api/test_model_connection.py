"""Unit tests for OpenAI flagship model normalization and connection dispatching."""

import pytest
from api.core.config import (
    VALID_OPENAI_MODELS,
    get_openai_dispatch_params,
    is_dual_mode_model,
    is_reasoning_first_model,
    resolve_openai_model,
    settings,
)


def test_flagship_models_registered_and_luna_is_default():
    # 4 Flagship models must be registered
    assert "gpt-6-luna" in VALID_OPENAI_MODELS
    assert "gpt-6.1-terra" in VALID_OPENAI_MODELS
    assert "gpt-6.1-sol" in VALID_OPENAI_MODELS
    assert "gpt-6-astra" in VALID_OPENAI_MODELS

    # Default fallback
    assert resolve_openai_model(None) == "gpt-6-luna"
    assert resolve_openai_model("") == "gpt-6-luna"
    assert resolve_openai_model("unknown-model") == "gpt-6-luna"

    # Alias matching
    assert resolve_openai_model("luna") == "gpt-6-luna"
    assert resolve_openai_model("terra") == "gpt-6.1-terra"
    assert resolve_openai_model("sol") == "gpt-6.1-sol"
    assert resolve_openai_model("astra") == "gpt-6-astra"


def test_flagship_models_case_and_whitespace_insensitivity():
    assert resolve_openai_model("  LUNA  ") == "gpt-6-luna"
    assert resolve_openai_model("Terra") == "gpt-6.1-terra"
    assert resolve_openai_model("SOL") == "gpt-6.1-sol"
    assert resolve_openai_model(" Astra ") == "gpt-6-astra"
    assert resolve_openai_model("GPT-6-LUNA") == "gpt-6-luna"


def test_settings_default_openai_model_is_luna():
    assert settings.OPENAI_MODEL == "gpt-6-luna"


def test_model_aware_classification_and_dispatch():
    # Reasoning-first models: astra & sol (and o1/o3)
    assert is_reasoning_first_model("gpt-6-astra") is True
    assert is_reasoning_first_model("gpt-6.1-sol") is True
    assert is_reasoning_first_model("gpt-6-luna") is False

    # Dual-mode models: luna & terra
    assert is_dual_mode_model("gpt-6-luna") is True
    assert is_dual_mode_model("gpt-6.1-terra") is True
    assert is_dual_mode_model("gpt-6-astra") is False

    # Dispatch: Reasoning-first model always omits temperature and sends reasoning_effort
    params_astra = get_openai_dispatch_params("gpt-6-astra", reasoning_effort="high")
    assert "temperature" not in params_astra
    assert params_astra.get("reasoning_effort") == "high"

    # Dispatch: Reasoning-first model with 'off' or 'none' falls back to 'medium' reasoning
    params_astra_off = get_openai_dispatch_params("gpt-6-astra", reasoning_effort="off")
    assert "temperature" not in params_astra_off
    assert params_astra_off.get("reasoning_effort") == "medium"

    # Dispatch: Dual-mode model with reasoning active sends reasoning_effort and omits temperature
    params_luna_reasoning = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="medium")
    assert "temperature" not in params_luna_reasoning
    assert params_luna_reasoning.get("reasoning_effort") == "medium"

    # Dispatch: Dual-mode model with reasoning disabled ('off' / 'none') sends temperature and omits reasoning_effort
    params_luna_off = get_openai_dispatch_params("gpt-6-luna", reasoning_effort="off")
    assert "reasoning_effort" not in params_luna_off
    assert params_luna_off.get("temperature") == 0.3

    # Dispatch: Legacy model (gpt-4o) sends temperature and omits reasoning_effort
    params_4o = get_openai_dispatch_params("gpt-4o", reasoning_effort="high")
    assert "reasoning_effort" not in params_4o
    assert params_4o.get("temperature") == 0.3

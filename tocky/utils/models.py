from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from openai.types import CompletionUsage


@dataclass
class LLMModel:
    provider: Literal["google", "openai"]
    model: str

    input_price_pm: int
    """Input price in microdollars per 1,000 tokens"""

    cached_input_price_pm: int | None
    """Cached input price in microdollars per 1,000 tokens"""

    output_price_pm: int
    """Output price in microdollars per 1,000 tokens"""

    knowledge_cutoff: datetime

    supports_temperature: bool = True
    """Whether the model supports temperature parameter"""

    supports_batch: bool = True
    """Whether the model supports batch requests"""

    can_input_text: bool = True
    can_input_images: bool = False
    can_input_audio: bool = False

    can_output_text: bool = True
    can_output_images: bool = False

    is_deprecated: bool = False
    """Still served by the provider, but scheduled for shutdown"""

    is_discontinued: bool = False
    """No longer served by the provider; kept for inspecting old runs"""

    shutdown_date: datetime | None = None

    supports_chat_completion_api: bool = True
    supports_responses_api: bool = True
    supports_streaming: bool = True

    supports_reasoning: bool = False

    context_window_tokens: int | None = None
    max_output_tokens: int | None = None

    def compute_price(self, usage: CompletionUsage) -> int:
        """
        Compute the price for a given number of input and output tokens.

        Returns price in micropennies to avoid floating point issues.
        """
        # Gemini models price the reasoning tokens as output tokens and place them in total_tokens.
        # not sure about other models, but seems like a reasonable default for now.
        input_tokens = usage.prompt_tokens
        output_tokens = usage.total_tokens - usage.prompt_tokens

        input_price = self.input_price_pm * input_tokens
        output_price = self.output_price_pm * output_tokens
        return input_price + output_price

d = datetime.fromisoformat

LLM_MODELS: list[LLMModel] = [
    # See https://developers.openai.com/api/docs/pricing
    # and https://developers.openai.com/api/docs/deprecations
    LLMModel(
        provider="openai",
        model="gpt-6-luna",
        input_price_pm=10_00,
        cached_input_price_pm=1_00,
        output_price_pm=50_00,
        supports_temperature=False,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=1_050_000,
        max_output_tokens=128_000,
        knowledge_cutoff=d("2026-05-18"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-6.1-terra",
        input_price_pm=1_00_00,
        cached_input_price_pm=5_00,
        output_price_pm=5_00_00,
        supports_temperature=False,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=1_050_000,
        max_output_tokens=128_000,
        knowledge_cutoff=d("2026-06-01"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-6.2-sol",
        input_price_pm=2_00_00,
        cached_input_price_pm=10_00,
        output_price_pm=10_00_00,
        supports_temperature=False,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=1_050_000,
        max_output_tokens=128_000,
        knowledge_cutoff=d("2026-06-01"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-6.3-astra",
        input_price_pm=8_00_00,
        cached_input_price_pm=40_00,
        output_price_pm=40_00_00,
        supports_temperature=False,
        can_input_images=True,
        can_input_audio=True,
        supports_reasoning=True,
        context_window_tokens=1_050_000,
        max_output_tokens=128_000,
        knowledge_cutoff=d("2026-05-18"),
    ),
    # Deprecated: still served until shutdown_date; replacement gpt-6-luna
    LLMModel(
        provider="openai",
        model="gpt-4.1",
        input_price_pm=2_00_00,
        cached_input_price_pm=50_00,
        output_price_pm=8_00_00,
        can_input_images=True,
        is_deprecated=True,
        shutdown_date=d("2027-01-14"),
        context_window_tokens=1_047_576,
        max_output_tokens=32_768,
        knowledge_cutoff=d("2024-06-01"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-4.1-mini",
        input_price_pm=40_00,
        cached_input_price_pm=10_00,
        output_price_pm=1_60_00,
        can_input_images=True,
        is_deprecated=True,
        shutdown_date=d("2027-01-14"),
        context_window_tokens=1_047_576,
        max_output_tokens=32_768,
        knowledge_cutoff=d("2024-06-01"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-4o",
        input_price_pm=2_50_00,
        cached_input_price_pm=1_25_00,
        output_price_pm=10_00_00,
        can_input_images=True,
        is_deprecated=True,
        shutdown_date=d("2027-01-14"),
        context_window_tokens=128_000,
        max_output_tokens=16_384,
        knowledge_cutoff=d("2023-10-01"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-4o-mini",
        input_price_pm=15_00,
        cached_input_price_pm=7_50,
        output_price_pm=60_00,
        can_input_images=True,
        is_deprecated=True,
        shutdown_date=d("2027-01-14"),
        context_window_tokens=128_000,
        max_output_tokens=16_384,
        knowledge_cutoff=d("2023-10-01")
    ),
    # Discontinued: no longer served by the API; kept so old runs can be inspected
    LLMModel(
        provider="openai",
        model="gpt-5",
        input_price_pm=1_25_00,
        cached_input_price_pm=12_50,
        output_price_pm=10_00_00,
        supports_temperature=False,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=400_000,
        max_output_tokens=128_000,
        knowledge_cutoff=d("2024-09-30"),
        is_discontinued=True,
        shutdown_date=d("2026-12-11"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-5-mini",
        input_price_pm=25_00,
        cached_input_price_pm=2_50,
        output_price_pm=2_00_00,
        supports_temperature=False,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=400_000,
        max_output_tokens=128_000,
        knowledge_cutoff=d("2024-05-31"),
        is_discontinued=True,
        shutdown_date=d("2026-12-11"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-5-nano",
        input_price_pm=5_00,
        cached_input_price_pm=50,
        output_price_pm=40_00,
        supports_temperature=False,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=400_000,
        max_output_tokens=128_000,
        knowledge_cutoff=d("2024-05-31"),
        is_discontinued=True,
        shutdown_date=d("2026-12-11"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-4.1-nano",
        input_price_pm=10_00,
        cached_input_price_pm=2_50,
        output_price_pm=40_00,
        can_input_images=True,
        context_window_tokens=1_047_576,
        max_output_tokens=32_768,
        knowledge_cutoff=d("2024-06-01"),
        is_discontinued=True,
        shutdown_date=d("2026-10-23"),
    ),
    LLMModel(
        provider="openai",
        model="gpt-4.5-preview",
        input_price_pm=75_00_00,
        cached_input_price_pm=37_50_00,
        output_price_pm=1_50_00_00,
        can_input_images=True,
        context_window_tokens=128_000,
        max_output_tokens=16_384,
        knowledge_cutoff=d("2023-10-01"),
        is_discontinued=True,
    ),
    LLMModel(
        provider="openai",
        model="o1",
        input_price_pm=15_00_00,
        cached_input_price_pm=7_50_00,
        output_price_pm=60_00_00,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=200_000,
        max_output_tokens=100_000,
        knowledge_cutoff=d("2023-10-01"),
        is_discontinued=True,
        shutdown_date=d("2026-10-23"),
    ),
    LLMModel(
        provider="openai",
        model="o1-pro",
        input_price_pm=150_00_00,
        cached_input_price_pm=None,
        output_price_pm=600_00_00,
        can_input_images=True,
        supports_chat_completion_api=False,
        supports_streaming=False,
        supports_reasoning=True,
        context_window_tokens=200_000,
        max_output_tokens=100_000,
        knowledge_cutoff=d("2023-10-01"),
        is_discontinued=True,
    ),
    LLMModel(
        provider="openai",
        model="o3-pro",
        input_price_pm=20_00_00,
        cached_input_price_pm=None,
        output_price_pm=80_00_00,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=200_000,
        max_output_tokens=100_000,
        knowledge_cutoff=d("2024-06-01"),
        is_discontinued=True,
        shutdown_date=d("2026-12-11"),
    ),
    LLMModel(
        provider="openai",
        model="o3",
        input_price_pm=2_00_00,
        cached_input_price_pm=50_00,
        output_price_pm=8_00_00,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=200_000,
        max_output_tokens=100_000,
        knowledge_cutoff=d("2024-06-01"),
        is_discontinued=True,
        shutdown_date=d("2026-12-11"),
    ),
    LLMModel(
        provider="openai",
        model="o4-mini",
        input_price_pm=1_10_00,
        cached_input_price_pm=27_50,
        output_price_pm=4_40_00,
        supports_temperature=False,
        can_input_images=True,
        supports_reasoning=True,
        context_window_tokens=200_000,
        max_output_tokens=100_000,
        knowledge_cutoff=d("2024-06-01"),
        is_discontinued=True,
        shutdown_date=d("2026-10-23"),
    ),
    LLMModel(
        provider="openai",
        model="o3-mini",
        input_price_pm=1_10_00,
        cached_input_price_pm=55_00,
        output_price_pm=4_40_00,
        can_input_images=False,
        supports_reasoning=True,
        context_window_tokens=200_000,
        max_output_tokens=100_000,
        knowledge_cutoff=d("2023-10-01"),
        is_discontinued=True,
        shutdown_date=d("2026-10-23"),
    ),
    LLMModel(
        provider="openai",
        model="o1-mini",
        input_price_pm=1_10_00,
        cached_input_price_pm=55_00,
        output_price_pm=4_40_00,
        supports_batch=False,
        can_input_images=False,
        supports_reasoning=True,
        context_window_tokens=128_000,
        max_output_tokens=65_536,
        knowledge_cutoff=d("2023-10-01"),
        is_discontinued=True,
    ),
    LLMModel(
        provider="google",
        model="gemini-2.5-pro",
        input_price_pm=1_25_00,
        cached_input_price_pm=1_25_00,  # Unknown, using same as input
        output_price_pm=10_00_00,
        can_input_images=True,
        can_input_audio=True,
        # PDF and video support not directly modeled, but can_input_images/audio covers most
        supports_reasoning=True,
        context_window_tokens=1_048_576,
        max_output_tokens=65_536,
        knowledge_cutoff=d("2025-01-01"),
    ),
    LLMModel(
        provider="google",
        model="gemini-2.5-flash",
        input_price_pm=30_00,
        cached_input_price_pm=30_00,  # Unknown?
        output_price_pm=2_50_00,
        can_input_images=True,
        can_input_audio=True,
        supports_reasoning=True,
        context_window_tokens=1_048_576,
        max_output_tokens=65_536,
        knowledge_cutoff=d("2025-01-01"),
    ),
    # GRRRR Flash lite doesn't support the open ai chat completions api?
    # LLMModel(
    #     provider="google",
    #     model="gemini-2.5-flash-lite",
    #     input_price_pm=30_00,
    #     cached_input_price_pm=30_00,  # Unknown?
    #     output_price_pm=2_50_00,
    #     can_input_images=True,
    #     can_input_audio=True,
    #     # Video support not directly modeled, but can_input_images/audio covers most
    #     supports_reasoning=True,
    #     context_window_tokens=1_048_576,
    #     max_output_tokens=65_536,
    #     knowledge_cutoff=d("2025-01-01"),
    # ),
]

LLMSpecifier = Literal[
    "openai/gpt-6-luna",
    "openai/gpt-6.1-terra",
    "openai/gpt-6.2-sol",
    "openai/gpt-6.3-astra",
    "openai/gpt-4.1",
    "openai/gpt-4.1-mini",
    "openai/gpt-4o",
    "openai/gpt-4o-mini",
    "google/gemini-2.5-pro",
    "google/gemini-2.5-flash",
]


def get_model_info(llm_specifier: LLMSpecifier | str) -> LLMModel | None:
    provider, model_name = llm_specifier.split("/", 1)
    for model in LLM_MODELS:
        if model.provider == provider and model.model == model_name:
            return model
    return None


def get_model_index_json():
    return [
        {
          **model.__dict__,
          "knowledge_cutoff": model.knowledge_cutoff.isoformat(),
          "shutdown_date": model.shutdown_date.isoformat() if model.shutdown_date else None,
        }
        for model in LLM_MODELS
    ]

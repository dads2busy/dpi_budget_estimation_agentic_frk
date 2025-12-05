# config/model_config.py
import os

from pydantic_ai.models.openai import OpenAIChatModel

from config.settings import settings

# Set environment variables for Pydantic AI to auto-detect Ollama
os.environ["OPENAI_BASE_URL"] = settings.ollama_base_url
os.environ["OPENAI_API_KEY"] = settings.ollama_api_key or "ollama"


def get_ollama_model(model_name: str) -> OpenAIChatModel:
    """
    Create an OpenAI-compatible model configured to use Ollama.

    Pydantic AI reads OPENAI_BASE_URL and OPENAI_API_KEY from environment variables.
    Uses OpenAIChatModel for Chat Completions API compatibility with Ollama.

    Args:
        model_name: Name of the Ollama model (e.g., 'qwen2.5:72b')

    Returns:
        Configured OpenAIChatModel instance pointing to Ollama
    """
    return OpenAIChatModel(model_name)


# Lazy initialization functions
def get_classification_model() -> OpenAIChatModel:
    return get_ollama_model(settings.classification_model)


def get_data_acquisition_model() -> OpenAIChatModel:
    return get_ollama_model(settings.data_acquisition_model)


def get_qa_model() -> OpenAIChatModel:
    return get_ollama_model(settings.qa_model)


def get_reconciliation_model() -> OpenAIChatModel:
    return get_ollama_model(settings.reconciliation_model)


def get_statistical_model() -> OpenAIChatModel:
    return get_ollama_model(settings.statistical_model)

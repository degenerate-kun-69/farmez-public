"""
Gemini LLM Client - LangChain Google Generative AI Integration
==============================================================
Factory for creating Gemini LLM instances with proper configuration.
"""
from typing import Optional, Dict, Any
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import config


def create_gemini_llm(
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_output_tokens: Optional[int] = None,
    top_p: Optional[float] = None,
    top_k: Optional[int] = None,
    **kwargs
) -> ChatGoogleGenerativeAI:
    """
    Create a configured Gemini LLM instance.

    Args:
        model: Model name (default: config.gemini.model)
        temperature: Sampling temperature (default: config.gemini.temperature)
        max_output_tokens: Max output tokens (default: config.gemini.max_output_tokens)
        top_p: Top-p sampling (default: config.gemini.top_p)
        top_k: Top-k sampling (default: config.gemini.top_k)
        **kwargs: Additional arguments passed to ChatGoogleGenerativeAI

    Returns:
        Configured ChatGoogleGenerativeAI instance

    Raises:
        ValueError: If GEMINI_API_KEY is not configured
    """
    if not config.gemini.api_key:
        raise ValueError(
            "GEMINI_API_KEY not configured. Set environment variable or update config."
        )

    return ChatGoogleGenerativeAI(
        model=model or config.gemini.model,
        temperature=temperature if temperature is not None else config.gemini.temperature,
        max_output_tokens=max_output_tokens or config.gemini.max_output_tokens,
        top_p=top_p if top_p is not None else config.gemini.top_p,
        top_k=top_k if top_k is not None else config.gemini.top_k,
        google_api_key=config.gemini.api_key,
        **kwargs
    )


def create_gemini_llm_for_agent(agent_name: str) -> ChatGoogleGenerativeAI:
    """
    Create a Gemini LLM configured for a specific agent type.

    Different agents may need different temperature/token settings.

    Args:
        agent_name: Name of the agent (supervisor, sensor, crop, deficiency,
                   selection, quantity, timing, advisory, human_review)

    Returns:
        Configured ChatGoogleGenerativeAI instance for the agent
    """
    # Agent-specific configurations
    agent_configs = {
        "supervisor": {
            "temperature": 0.1,  # Low temperature for routing decisions
            "max_output_tokens": 512
        },
        "sensor": {
            "temperature": 0.1,  # Precise parsing
            "max_output_tokens": 1024
        },
        "crop": {
            "temperature": 0.2,  # Factual lookup
            "max_output_tokens": 1024
        },
        "deficiency": {
            "temperature": 0.2,  # Calculation-heavy
            "max_output_tokens": 1024
        },
        "selection": {
            "temperature": 0.3,  # Some creativity in ranking
            "max_output_tokens": 2048
        },
        "quantity": {
            "temperature": 0.1,  # Precise calculations
            "max_output_tokens": 2048
        },
        "timing": {
            "temperature": 0.2,  # Weather-dependent advice
            "max_output_tokens": 1024
        },
        "advisory": {
            "temperature": 0.4,  # Natural language generation
            "max_output_tokens": 4096
        },
        "human_review": {
            "temperature": 0.3,
            "max_output_tokens": 1024
        }
    }

    agent_config = agent_configs.get(agent_name, {})

    return create_gemini_llm(**agent_config)


# Convenience function for backward compatibility
def get_llm() -> ChatGoogleGenerativeAI:
    """Get default Gemini LLM instance."""
    return create_gemini_llm()


# Model information
GEMINI_MODELS = {
    "gemini-3.6-flash": {
        "description": "Default fast Gemini Flash model",
        "context_window": 1_000_000,
        "cost_per_1k_input": 0.000075,
        "cost_per_1k_output": 0.0003
    },
    "gemini-1.5-flash": {
        "description": "Fast, cost-effective model for high-volume tasks",
        "context_window": 1_000_000,
        "cost_per_1k_input": 0.000075,
        "cost_per_1k_output": 0.0003
    },
    "gemini-1.5-flash-8b": {
        "description": "Smaller, faster variant of Flash",
        "context_window": 1_000_000,
        "cost_per_1k_input": 0.0000375,
        "cost_per_1k_output": 0.00015
    },
    "gemini-1.5-pro": {
        "description": "Most capable model for complex reasoning",
        "context_window": 2_000_000,
        "cost_per_1k_input": 0.00125,
        "cost_per_1k_output": 0.005
    },
    "gemini-2.0-flash-exp": {
        "description": "Experimental next-gen Flash model",
        "context_window": 1_000_000,
        "cost_per_1k_input": 0.000075,
        "cost_per_1k_output": 0.0003
    }
}


def get_model_info(model: str = None) -> Dict[str, Any]:
    """Get information about a Gemini model."""
    model = model or config.gemini.model
    return GEMINI_MODELS.get(model, {"description": "Unknown model"})


# Async version for use in async contexts
async def create_gemini_llm_async(**kwargs) -> ChatGoogleGenerativeAI:
    """Async wrapper for create_gemini_llm (same implementation, for consistency)."""
    return create_gemini_llm(**kwargs)
import os

from app.core.config import settings

try:
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
except ImportError:  # pragma: no cover
    ChatOpenAI = None  # type: ignore
    OpenAIEmbeddings = None  # type: ignore

try:
    from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
except ImportError:  # pragma: no cover
    ChatGoogleGenerativeAI = None  # type: ignore
    GoogleGenerativeAIEmbeddings = None  # type: ignore


def _resolve_provider(provider: str | None, fallback: str) -> str:
    name = (provider or fallback or "openai").strip().lower()
    return name


def _get_gemini_key() -> str | None:
    return settings.GEMINI_API_KEY or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")


def get_chat_model(
    *,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    provider: str | None = None,
    **kwargs,
):
    selected = _resolve_provider(provider, settings.LLM_PROVIDER)
    if selected == "openai":
        if ChatOpenAI is None:
            raise RuntimeError("langchain-openai is not installed")
        return ChatOpenAI(
            model=model or settings.LLM_MODEL,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
    if selected == "gemini":
        if ChatGoogleGenerativeAI is None:
            raise RuntimeError("langchain-google-genai is not installed")
        api_key = _get_gemini_key()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        return ChatGoogleGenerativeAI(
            model=model or settings.LLM_MODEL,
            temperature=temperature,
            max_tokens=max_tokens,
            google_api_key=api_key,
            **kwargs,
        )
    raise RuntimeError(f"Unsupported LLM provider: {selected}")


def get_embeddings(
    *,
    model: str | None = None,
    provider: str | None = None,
    **kwargs,
):
    selected = _resolve_provider(provider, settings.EMBEDDINGS_PROVIDER or settings.LLM_PROVIDER)
    if selected == "openai":
        if OpenAIEmbeddings is None:
            raise RuntimeError("langchain-openai is not installed")
        return OpenAIEmbeddings(model=model or settings.EMBEDDINGS_MODEL, **kwargs)
    if selected == "gemini":
        if GoogleGenerativeAIEmbeddings is None:
            raise RuntimeError("langchain-google-genai is not installed")
        api_key = _get_gemini_key()
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        return GoogleGenerativeAIEmbeddings(model=model or settings.EMBEDDINGS_MODEL, google_api_key=api_key, **kwargs)
    raise RuntimeError(f"Unsupported embeddings provider: {selected}")

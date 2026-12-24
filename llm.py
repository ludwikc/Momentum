"""Text/vision transport only. Speech and embeddings keep their own clients."""
import os

OLLAMA_URL = "http://127.0.0.1:11434/v1"


def local() -> bool:
    provider = os.getenv("MOMENTUM_LLM_PROVIDER", "openai").strip().lower()
    if provider not in {"openai", "ollama"}:
        raise ValueError("MOMENTUM_LLM_PROVIDER must be openai or ollama")
    return provider == "ollama"


def configured() -> bool:
    return local() or bool(os.getenv("OPENAI_API_KEY"))


def client(**options):
    from openai import OpenAI

    if not local():
        return OpenAI(api_key=os.getenv("OPENAI_API_KEY"), **options)

    # Never inherit an API key, proxy or remote base URL for local requests.
    import httpx
    options.setdefault("timeout", 120)
    return OpenAI(
        api_key="ollama", base_url=OLLAMA_URL, max_retries=0,
        http_client=httpx.Client(trust_env=False, follow_redirects=False),
        **options,
    )


def chat_model() -> str:
    """Optional second local model for ordinary talk (better Polish), or ""."""
    return os.getenv("MOMENTUM_OLLAMA_CHAT_MODEL", "").strip()


def complete(connection, *, local_model: str = "", **kwargs):
    if local():
        kwargs["model"] = local_model or os.getenv("MOMENTUM_OLLAMA_MODEL", "qwen3.5:4b")
        kwargs["reasoning_effort"] = "none"
        if "max_completion_tokens" in kwargs:
            kwargs["max_tokens"] = kwargs.pop("max_completion_tokens")
        kwargs.setdefault("max_tokens", 1500)
        # Keep all leading system instructions in one message for Qwen.
        messages = kwargs["messages"]
        n = 0
        while n < len(messages) and messages[n]["role"] == "system":
            n += 1
        if n > 1:
            prompt = "\n\n".join(m["content"] for m in messages[:n])
            kwargs["messages"] = [{"role": "system", "content": prompt}, *messages[n:]]
    return connection.chat.completions.create(**kwargs)

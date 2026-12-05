import logging
import os
import threading

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

logger = logging.getLogger(__name__)
DEFAULT_GEMINI_TIMEOUT_SECONDS = 15

_network_error_types = [ConnectionError, TimeoutError, OSError]
try:
    import httpx2
    _network_error_types.append(httpx2.HTTPError)
except ImportError:
    pass
try:
    import requests
    _network_error_types.append(requests.exceptions.RequestException)
except ImportError:
    pass
_NETWORK_ERRORS = tuple(_network_error_types)

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"

_client_lock = threading.Lock()
_cached_client = None
_cached_api_key = None


class GeminiConfigError(Exception):
    """Raised when Gemini configuration (such as GEMINI_API_KEY) is missing or invalid."""


def get_gemini_api_key():
    """
    Read GEMINI_API_KEY from environment variables without exposing its value.
    """
    return (os.getenv("GEMINI_API_KEY") or "").strip()


def is_gemini_configured():
    """
    Return True if a non-empty GEMINI_API_KEY is present in the environment.
    """
    return bool(get_gemini_api_key())


def get_gemini_model():
    """
    Read GEMINI_MODEL from environment variables, defaulting to gemini-3.8-flash.
    """
    return (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL


def get_gemini_timeout_ms():
    """
    Read GEMINI_TIMEOUT_SECONDS from environment variables and convert to milliseconds.
    """
    raw = (os.getenv("GEMINI_TIMEOUT_SECONDS") or "").strip()
    if raw:
        try:
            parsed = int(raw)
            if parsed > 0:
                return parsed * 1000
        except ValueError:
            logger.warning("Invalid GEMINI_TIMEOUT_SECONDS value; using default timeout.")
    return DEFAULT_GEMINI_TIMEOUT_SECONDS * 1000


def get_gemini_client():
    """
    Return a safely initialized and cached google.genai.Client instance.
    Re-initializes only if no client exists yet or the configured key changed.
    """
    global _cached_client, _cached_api_key

    api_key = get_gemini_api_key()
    if not api_key:
        raise GeminiConfigError(
            "GEMINI_API_KEY is not configured. Please set it in src/.env.local or your environment."
        )

    with _client_lock:
        if _cached_client is None or _cached_api_key != api_key:
            _cached_client = genai.Client(api_key=api_key)
            _cached_api_key = api_key
        return _cached_client


def reset_gemini_client():
    """
    Clear the cached Gemini client (useful for tests).
    """
    global _cached_client, _cached_api_key
    with _client_lock:
        _cached_client = None
        _cached_api_key = None


def _classify_api_error(exc):
    """
    Map Google GenAI APIError status codes to clear, non-sensitive user/caller messages.
    """
    status_code = getattr(exc, "code", None)

    if status_code in (401, 403):
        return "Gemini authentication failed. Please verify your GEMINI_API_KEY and API permissions."
    if status_code == 429:
        return "Gemini rate limit or quota exceeded. Please wait and try again shortly."
    if status_code == 404:
        return "The configured Gemini model was not found or is unavailable."
    if status_code == 400:
        return "The Gemini API rejected the request due to invalid input or configuration."
    if isinstance(status_code, int) and status_code >= 500:
        return "The Gemini service is temporarily unavailable. Please try again later."
    return "Gemini API request failed. Please check your configuration and try again."


def generate_response(prompt, model=None, system_instruction=None):
    """
    Generate a text response from Gemini for the given prompt.

    Returns a dictionary:
        {
            "success": bool,
            "text": str | None,
            "model": str,
            "error": str | None,
        }
    """
    selected_model = (model or "").strip() or get_gemini_model()

    if not isinstance(prompt, str) or not prompt.strip():
        return {
            "success": False,
            "text": None,
            "model": selected_model,
            "error": "Prompt must be a non-empty string.",
        }

    try:
        client = get_gemini_client()
        config_kwargs = {
            "http_options": types.HttpOptions(timeout=get_gemini_timeout_ms()),
        }
        if isinstance(system_instruction, str) and system_instruction.strip():
            config_kwargs["system_instruction"] = system_instruction.strip()

        kwargs = {
            "model": selected_model,
            "contents": prompt.strip(),
            "config": types.GenerateContentConfig(**config_kwargs),
        }

        response = client.models.generate_content(**kwargs)
        text = getattr(response, "text", None)

        if not isinstance(text, str) or not text.strip():
            logger.warning("Gemini returned an empty text response (model=%s).", selected_model)
            return {
                "success": False,
                "text": None,
                "model": selected_model,
                "error": "Gemini returned an empty response.",
            }

        return {
            "success": True,
            "text": text.strip(),
            "model": selected_model,
            "error": None,
        }

    except GeminiConfigError as exc:
        logger.warning("Gemini configuration check failed: %s", exc)
        return {
            "success": False,
            "text": None,
            "model": selected_model,
            "error": str(exc),
        }
    except genai_errors.APIError as exc:
        logger.warning(
            "Gemini API error (model=%s, status=%s).",
            selected_model,
            getattr(exc, "code", "unknown"),
        )
        return {
            "success": False,
            "text": None,
            "model": selected_model,
            "error": _classify_api_error(exc),
        }
    except _NETWORK_ERRORS as exc:
        logger.warning(
            "Gemini network/timeout error (model=%s, type=%s).",
            selected_model,
            type(exc).__name__,
        )
        return {
            "success": False,
            "text": None,
            "model": selected_model,
            "error": "Network error while contacting Gemini API. Please check connectivity.",
        }
    except Exception as exc:
        logger.error(
            "Unexpected Gemini communication error (model=%s, type=%s).",
            selected_model,
            type(exc).__name__,
        )
        return {
            "success": False,
            "text": None,
            "model": selected_model,
            "error": "An unexpected error occurred while communicating with Gemini.",
        }

import os
import sys

from dotenv import load_dotenv

# Ensure src directory is on sys.path when invoked from project root
base_dir = os.path.dirname(os.path.abspath(__file__))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

# Load environment variables using the project's .env / .env.local convention
env_path = os.path.join(base_dir, ".env")
env_local_path = os.path.join(base_dir, ".env.local")
load_dotenv(dotenv_path=env_path)
if os.path.exists(env_local_path):
    load_dotenv(dotenv_path=env_local_path, override=True)

from services.gemini_service import (  # noqa: E402
    generate_response,
    get_gemini_model,
    is_gemini_configured,
)


def main():
    configured = is_gemini_configured()
    model_name = get_gemini_model()

    print(f"GEMINI_API_KEY configured: {configured}")
    print(f"Configured GEMINI_MODEL: {model_name}")

    if not configured:
        print(
            "Error: GEMINI_API_KEY is missing. Set it in src/.env.local before running this test."
        )
        return 1

    test_prompt = (
        "Reply with a single short sentence confirming connectivity for the "
        "KGiSL Institute of Technology Admission Chatbot."
    )
    print("Sending test prompt to Gemini...")
    result = generate_response(test_prompt)

    if result["success"]:
        print(f"Success ({result['model']}):")
        print(result["text"])
        return 0

    print(f"Failure ({result['model']}): {result['error']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())

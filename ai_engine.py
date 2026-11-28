import json
import os
import re

from google import genai

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

SYSTEM = """You are a senior software engineer and project generator.
Return ONLY valid JSON with this exact shape:
{"files":[{"path":"relative/path.ext","content":"complete file content"}],"summary":"short summary"}

Generate a complete, runnable project from the user's specification.
Include README.md and all required source/config files.
Use safe relative paths.
Never include secrets, API keys, tokens, passwords, or real credentials.
Use environment variables for secrets and include a .env.example with placeholders only.
Do not claim deployment has happened.
Do not include binary files.
Keep the project practical and self-contained.
If live data requires a third-party API, document the required environment variables
and clearly label unavailable/mock data.
Do not create malware, credential theft, destructive code, or code that bypasses access controls.
"""


def _call(prompt: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Add it in Render Environment."
        )

    client = genai.Client(api_key=api_key)

    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt,
            config={
                "system_instruction": SYSTEM,
                "response_mime_type": "application/json",
                "max_output_tokens": 16000,
                "temperature": 0.2,
            },
        )

        raw = (response.text or "").strip()

        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Gemini returned invalid project JSON: {exc}"
            ) from exc

        if not isinstance(data, dict):
            raise RuntimeError("Gemini response is not a JSON object")

        if not isinstance(data.get("files"), list):
            raise RuntimeError("Gemini response did not contain a files list")

        return data

    finally:
        client.close()


def generate_project(user_prompt: str) -> dict:
    return _call(
        "Create a complete software project for this request. "
        "Return all files with full content. User request:\n"
        + user_prompt
    )


def fix_project(change_request: str, existing_files: dict) -> dict:
    compact = []
    total = 0

    for name, content in existing_files.items():
        piece = f"\n--- FILE: {name} ---\n{content}\n"

        if total + len(piece) > 50000:
            break

        compact.append(piece)
        total += len(piece)

    prompt = (
        "Update/fix the existing project according to this request. "
        "Return the FULL updated contents of every file that should exist "
        "in the final project, not diffs. Preserve unrelated functionality.\n"
        f"Change request: {change_request}\n"
        "Existing project files:\n"
        + "".join(compact)
    )

    return _call(prompt)
"""
Thin wrapper around the Anthropic Messages API.

Model: claude-sonnet-4-5 (current Sonnet, fast + capable)
Key:   read from ANTHROPIC_API_KEY environment variable
"""

import os
import time
from typing import Optional

import anthropic

_MODEL = "claude-sonnet-4-5"
_client: Optional[anthropic.Anthropic] = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise EnvironmentError(
                "ANTHROPIC_API_KEY is not set.\n"
                "Run:  export ANTHROPIC_API_KEY=sk-ant-..."
            )
        _client = anthropic.Anthropic(api_key=key)
    return _client


def call_claude(
    system: str,
    user: str,
    max_tokens: int = 2048,
    model: str = _MODEL,
    retries: int = 3,
) -> str:
    """
    Call Claude and return the full text response.
    Retries automatically on rate-limit and server errors.
    """
    client = _get_client()
    last_err: Optional[Exception] = None

    for attempt in range(retries):
        try:
            resp = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return "".join(
                block.text for block in resp.content if hasattr(block, "text")
            )
        except anthropic.APIStatusError as e:
            last_err = e
            if e.status_code in (429, 529):          # rate-limit / overload
                time.sleep(5 * (attempt + 1))
            elif e.status_code >= 500:                # server error
                time.sleep(2 ** attempt)
            else:
                raise                                 # 4xx — don't retry
        except anthropic.APIConnectionError:
            last_err = None
            time.sleep(2 ** attempt)

    raise RuntimeError(f"Claude API failed after {retries} attempts: {last_err}")

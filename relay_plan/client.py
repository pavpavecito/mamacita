"""Minimal stdlib HTTP client for OpenAI-compatible /chat/completions."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from .router import API_KEY_ENV


class RelayClient:
    """Stdlib urllib client with timeout and single fallback retry."""

    def __init__(self, timeout: float = 60.0) -> None:
        self.timeout = timeout

    def _post_chat(
        self, base_url: str, api_key: str, model: str, prompt: str
    ) -> dict[str, Any]:
        url = f"{base_url.rstrip('/')}/chat/completions"
        payload = json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        return {"model": data.get("model", model), "content": content}

    def chat(
        self,
        *,
        base_url: str,
        model: str,
        fallback_model: str,
        prompt: str,
    ) -> dict[str, Any]:
        api_key = os.environ.get(API_KEY_ENV, "").strip()
        if not api_key:
            raise RuntimeError(f"Missing {API_KEY_ENV} environment variable")

        try:
            res = self._post_chat(base_url, api_key, model, prompt)
            res["used_fallback"] = False
            return res
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError) as first_err:
            retry_model = fallback_model or model
            try:
                res = self._post_chat(base_url, api_key, retry_model, prompt)
                res["used_fallback"] = True
                return res
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError) as second_err:
                raise RuntimeError(
                    f"Chat completion failed ({first_err}); fallback ({retry_model}) also failed ({second_err})"
                ) from second_err

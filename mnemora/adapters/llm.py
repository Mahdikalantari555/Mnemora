"""Explicitly configured OpenAI-compatible extraction; outputs are proposals only."""

import json
import urllib.request


class LLMExtractor:
    id = "llm"

    def __init__(self, url: str, model: str, *, api_key=None, timeout=5.0):
        self.url = url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.last = {"available": False, "reason": "not called"}

    def health(self) -> dict:
        return {"id": self.id, "model": self.model, **self.last, "promotion": "never automatic"}

    def extract(self, text: str, locale: str | None = None) -> list[dict]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": 'Return only JSON: {"entities":[],"relations":[]}. Do not infer unsupported facts.',
                },
                {"role": "user", "content": text},
            ],
            "temperature": 0,
        }
        try:
            request = urllib.request.Request(
                self.url + "/chat/completions", data=json.dumps(payload).encode(), headers=headers
            )
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read(1024 * 1024).decode("utf-8"))
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            if (
                not isinstance(parsed, dict)
                or not isinstance(parsed.get("entities", []), list)
                or not isinstance(parsed.get("relations", []), list)
            ):
                raise ValueError("invalid structured response")
            self.last = {"available": True, "reason": None}
            return [{"kind": "extraction", "model": self.model, "value": parsed, "evidence": text}]
        except Exception:
            self.last = {"available": False, "reason": "unavailable or malformed response"}
            return []

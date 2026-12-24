"""Optional Duckling HTTP client; no request is made unless explicitly configured."""

import json
import urllib.parse
import urllib.request

from mnemora.ingest.parser import BuiltinParser, Extraction, ParseResult


class DucklingParser:
    id = "duckling"
    version = "duckling-http-1"
    supported = {"en", "de", "fr", "es", "it", "pt", "nl"}

    def __init__(self, url: str, *, timeout: float = 2.0, locales=None):
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.locales = set(locales or ["en"])
        self.last = {"available": False, "reason": "not checked"}
        self.fallback = BuiltinParser()

    def health(self) -> dict:
        return {
            "id": self.id,
            "available": self.last.get("available", False),
            "reason": self.last.get("reason"),
            "locales": sorted(self.locales & self.supported),
            "fallback": "builtin-1.0",
        }

    def parse(self, text: str, locale: str | None = None) -> ParseResult:
        base = self.fallback.parse(text, locale)
        language = (locale or "en").split("-")[0].split("_")[0].lower()
        if language not in self.locales or language not in self.supported:
            self.last = {"available": False, "reason": "unsupported locale; built-in parser used"}
            return base
        payload = urllib.parse.urlencode({"text": text, "locale": language, "tz": "UTC"}).encode()
        try:
            request = urllib.request.Request(
                self.url + "/parse",
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read(1024 * 1024).decode("utf-8"))
            if not isinstance(data, list):
                raise ValueError("invalid response")
            for item in data:
                if not isinstance(item, dict) or item.get("dim") not in {
                    "time",
                    "number",
                    "duration",
                    "quantity",
                }:
                    continue
                value = item.get("value", {})
                if (
                    not isinstance(value, dict)
                    or not isinstance(item.get("start"), int)
                    or not isinstance(item.get("end"), int)
                ):
                    continue
                if item["start"] < 0 or item["end"] > len(text) or item["end"] <= item["start"]:
                    continue
                base.extractions.append(
                    Extraction(
                        item["dim"],
                        value.get("value", value),
                        f"duckling.{item['dim']}.v1",
                        self.version,
                        item["start"],
                        item["end"],
                        text[item["start"] : item["end"]],
                        language,
                    )
                )
            self.last = {"available": True, "reason": None}
            base.method = "builtin+duckling"
            return base
        except Exception:
            self.last = {
                "available": False,
                "reason": "service unavailable or malformed response; built-in parser used",
            }
            return base

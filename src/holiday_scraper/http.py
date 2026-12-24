import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests


class RequestBudgetExceeded(RuntimeError):
    pass


class HttpClient:
    def __init__(
        self,
        cache_dir: Path,
        timeout: float = 30,
        delay: float = 1.0,
        offline: bool = True,
        max_requests: int = 12,
        allowed_origins: set[str] | None = None,
    ):
        if max_requests < 1:
            raise ValueError("Request budget must be positive")

        self.cache_dir = cache_dir
        self.timeout = timeout
        self.delay = delay
        self.offline = offline
        self.allowed_origins = allowed_origins or set()

        self.max_requests = max_requests
        self.request_count = 0
        self.cache_hits = 0
        self.access_log = []

        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": "HolidayPriceAnalysis/0.1 (Academic project)"}
        )

        self.last_request = None

    def _wait(self) -> None:
        if self.last_request is not None:
            elapsed = time.monotonic() - self.last_request
            remaining = self.delay - elapsed

            if remaining > 0:
                time.sleep(remaining)

        self.last_request = time.monotonic()

    def get(self, url: str, params: dict | None = None) -> bytes:
        request = requests.Request(
            "GET",
            url,
            params=params,
        ).prepare()

        full_url = request.url

        cache_key = hashlib.sha256(full_url.encode("utf-8")).hexdigest()

        cache_path = self.cache_dir / cache_key
        metadata_path = self.cache_dir / ".metadata" / f"{cache_key}.json"

        if cache_path.exists():
            content = cache_path.read_bytes()
            self.cache_hits += 1

            metadata = (
                json.loads(metadata_path.read_text(encoding="utf-8"))
                if metadata_path.exists()
                else {}
            )

            self.access_log.append(
                {
                    "url": full_url,
                    "cache_key": cache_key,
                    "fetched_at": metadata.get("fetched_at"),
                    "from_cache": True,
                }
            )

            return content

        if self.offline:
            raise FileNotFoundError(f"Resource not cached: {full_url}")

        parsed = urlsplit(full_url)
        origin = f"{parsed.scheme}://{parsed.netloc}"

        if origin not in self.allowed_origins:
            raise PermissionError(f"Source not enabled: {origin}")

        if self.request_count >= self.max_requests:
            raise RequestBudgetExceeded(
                f"Request budget exhausted: {self.max_requests}"
            )

        self._wait()
        self.request_count += 1

        response = self.session.get(
            full_url,
            timeout=self.timeout,
            allow_redirects=False,
        )

        response.raise_for_status()

        if response.status_code != 200:
            raise requests.HTTPError(
                f"Unexpected status: {response.status_code}",
                response=response,
            )

        metadata = {
            "url": full_url,
            "cache_key": cache_key,
            "fetched_at": datetime.now(UTC).isoformat(),
        }

        cache_path.write_bytes(response.content)

        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text(
            json.dumps(metadata, indent=2),
            encoding="utf-8",
        )

        self.access_log.append(
            {
                **metadata,
                "from_cache": False,
            }
        )

        return response.content

    def get_json(self, url: str, params: dict | None = None) -> dict:
        return json.loads(self.get(url, params))

    def get_html(self, url: str, params: dict | None = None) -> str:
        return self.get(url, params).decode("utf-8")

    def close(self) -> None:
        self.session.close()

"""Track Docker image download progress from WUD log records."""

from __future__ import annotations

import re
from typing import Any

_LAYER = re.compile(r"Layer (\S+): (.+)")
_SIZE = r"(\d+(?:\.\d+)?)\s*([kKMGTPE]?B)"
_BYTES = re.compile(rf"{_SIZE}\s*/\s*{_SIZE}(?:\s|$)")
_PERCENT = re.compile(r"\[(\d{1,3})%\]$")
_UNITS = {unit: 1000**index for index, unit in enumerate("BKMGTPE")}
_COMPLETE = {"Already exists", "Download complete", "Extracting", "Pull complete"}


class PullProgress:
    """Track one image pull for a particular trigger and container."""

    def __init__(self, component: str, container: str, since: float) -> None:
        self._component = component
        self._container = container
        self._since = since
        self._image: str | None = None
        self._layers: dict[str, tuple[float, float] | None] = {}
        self._completed: set[str] = set()
        self._fractions: dict[str, float] = {}

    def record(self, log: dict[str, Any]) -> int | None:
        """Return download progress mapped to 5–60 when data is available."""
        timestamp = log.get("time")
        if (
            log.get("component") != self._component
            or log.get("container") != self._container
            or not isinstance(timestamp, (int, float))
            or timestamp < self._since
        ):
            return None

        message = log.get("msg")
        if not isinstance(message, str):
            return None
        if message.startswith("Pull image "):
            self._image = message.removeprefix("Pull image ")
            self._layers.clear()
            self._completed.clear()
            self._fractions.clear()
            return None
        if self._image is None:
            return None
        if message == f"Image {self._image} pulled with success":
            self._image = None
            return 60

        match = _LAYER.fullmatch(message)
        if not match:
            return None
        layer, detail = match.groups()
        status = detail.split(" [", 1)[0]
        self._layers.setdefault(layer, None)
        if status in _COMPLETE:
            self._completed.add(layer)
        elif status == "Downloading":
            if sizes := _BYTES.search(detail):
                current, current_unit, total, total_unit = sizes.groups()
                received = float(current) * _UNITS[current_unit[0].upper()]
                size = float(total) * _UNITS[total_unit[0].upper()]
                if size > 0:
                    self._layers[layer] = (min(received, size), size)
            elif percent := _PERCENT.search(detail):
                self._fractions[layer] = min(int(percent[1]), 100) / 100

        received = total = 0.0
        unknown = []
        for layer, sizes in self._layers.items():
            if sizes is not None:
                current, size = sizes
                received += size if layer in self._completed else current
                total += size
            elif layer not in self._completed:
                unknown.append(layer)
        if total and not unknown:
            return min(59, 5 + int(55 * received / total))
        if not total and len(unknown) == 1 and unknown[0] in self._fractions:
            return min(59, 5 + int(55 * self._fractions[unknown[0]]))
        return None

"""Track Docker image download progress from WUD log records."""

from __future__ import annotations

import re
from typing import Any

_LAYER = re.compile(r"Layer (\S+): (.+)")
_SIZE = r"(\d+(?:\.\d+)?)\s*([kKMGTPE]?B)"
_BYTES = re.compile(rf"{_SIZE}\s*/\s*{_SIZE}(?:\s|$)")
_PERCENT = re.compile(r"\[(\d{1,3})%\]$")
_UNITS = {unit: 1000**index for index, unit in enumerate("BKMGTPE")}
_COMPLETE = {"Download complete", "Extracting", "Pull complete"}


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
            return 5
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
        if status == "Already exists":
            self._layers.pop(layer, None)
            return None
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

        if all(sizes is not None for sizes in self._layers.values()):
            known = {layer: sizes for layer, sizes in self._layers.items() if sizes}
            received = sum(
                size if layer in self._completed else current
                for layer, (current, size) in known.items()
            )
            fraction = received / sum(size for _, size in known.values())
        else:
            # Docker sometimes only reports a per-layer percentage. Count
            # waiting layers as zero and give each non-cached layer equal weight.
            fraction = sum(self._layer_fraction(layer) for layer in self._layers)
            fraction /= len(self._layers)

        return min(59, 5 + int(55 * fraction))

    def _layer_fraction(self, layer: str) -> float:
        if layer in self._completed:
            return 1.0
        if sizes := self._layers[layer]:
            current, total = sizes
            return current / total
        return self._fractions.get(layer, 0.0)

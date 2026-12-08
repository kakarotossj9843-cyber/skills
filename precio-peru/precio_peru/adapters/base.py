"""Contrato de los adaptadores de fuente.

Un adaptador lee una fuente (API oficial, catálogo público autorizado...) y devuelve RawPrice.
No guarda nada por sí mismo: el paso de ingesta valida y guarda.

Reglas que todo adaptador debe cumplir:
  * Sólo se usa si la fuente está marcada allowed=True y terms_reviewed=True.
  * No evade CAPTCHA, login, límites de acceso ni protecciones técnicas.
  * Si la fuente no responde, lanza SourceUnavailable: nunca devuelve datos de relleno.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from ..services.ingest import RawPrice


class SourceUnavailable(RuntimeError):
    """La fuente no responde o bloquea el acceso. Se registra y no se inventa nada."""


class Adapter(ABC):
    name: str = "base"

    @abstractmethod
    def fetch(self, query: str) -> Iterable[RawPrice]:
        """Devuelve precios encontrados para `query`. Puede devolver lista vacía."""


REGISTRY: dict[str, type[Adapter]] = {}


def register(cls: type[Adapter]) -> type[Adapter]:
    REGISTRY[cls.name] = cls
    return cls


class PendingAdapter(Adapter):
    """Marcador para fuentes identificadas pero aún no integradas o bloqueadas en este entorno."""
    reason = "pendiente"

    def fetch(self, query: str) -> Iterable[RawPrice]:
        raise SourceUnavailable(f"{self.name}: {self.reason}")

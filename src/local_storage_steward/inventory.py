from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from uuid import UUID

from .domain import StorageItem


@dataclass(slots=True)
class InMemoryInventoryStore:
    _items: dict[UUID, StorageItem] = field(default_factory=dict)

    def upsert(self, items: Iterable[StorageItem]) -> None:
        for item in items:
            self._items[item.stable_id] = item

    def get(self, item_id: UUID) -> StorageItem | None:
        return self._items.get(item_id)

    def list_all(self) -> list[StorageItem]:
        return list(self._items.values())

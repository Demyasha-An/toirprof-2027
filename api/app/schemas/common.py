"""Общие схемы: конверт ответа, страница, пагинация."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    """Единый конверт любого ответа API."""

    success: bool = True
    data: T | None = None
    message: str | None = None
    error_code: str | None = None

    model_config = ConfigDict(populate_by_name=True)


class Page(BaseModel, Generic[T]):
    """Постраничная выдача с полями для кнопок «вперёд/назад»."""

    items: list[T]
    total: int
    page: int
    page_size: int = Field(alias="pageSize")
    total_pages: int = Field(default=0, alias="totalPages")

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="after")
    def _compute_total_pages(self) -> "Page[T]":
        if not self.total_pages and self.page_size:
            self.total_pages = (self.total + self.page_size - 1) // self.page_size
        return self

"""Structured UI elements returned by VLM / vision pipelines."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class UIRole(StrEnum):
    BUTTON = "button"
    TEXT_FIELD = "text_field"
    ADDRESS_BAR = "address_bar"
    SEARCH_BOX = "search_box"
    LINK = "link"
    CHECKBOX = "checkbox"
    DROPDOWN = "dropdown"
    TAB = "tab"
    ICON = "icon"
    TEXT = "text"
    UNKNOWN = "unknown"


class ElementBounds(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class DetectedUIElement(BaseModel):
    role: UIRole = UIRole.UNKNOWN
    description: str = ""
    text: str = ""
    bounds: ElementBounds
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)

    @field_validator("role", mode="before")
    @classmethod
    def _coerce_role(cls, value: Any) -> Any:
        if value is None or value == "":
            return UIRole.UNKNOWN
        if isinstance(value, UIRole):
            return value
        raw = str(value).strip().lower().replace(" ", "_").replace("-", "_")
        aliases = {
            "search_field": UIRole.SEARCH_BOX,
            "url_bar": UIRole.ADDRESS_BAR,
            "url_field": UIRole.ADDRESS_BAR,
            "input": UIRole.TEXT_FIELD,
            "textfield": UIRole.TEXT_FIELD,
            "text_box": UIRole.TEXT_FIELD,
        }
        if raw in aliases:
            return aliases[raw]
        try:
            return UIRole(raw)
        except ValueError:
            return UIRole.UNKNOWN

    def to_element_dict(self) -> dict[str, Any]:
        label = self.text.strip() or self.description.strip() or self.role.value
        return {
            "role": self.role.value,
            "label": label,
            "description": self.description,
            "text": self.text,
            "bounds": {
                "x": self.bounds.x,
                "y": self.bounds.y,
                "width": self.bounds.width,
                "height": self.bounds.height,
            },
            "confidence": self.confidence,
        }


class VlmPageContext(BaseModel):
    visible_site_or_url_hint: str = ""
    is_google_search_homepage: bool | None = None
    summary: str = ""


class VlmAnalysisResult(BaseModel):
    page: VlmPageContext | None = None
    elements: list[DetectedUIElement] = Field(default_factory=list)

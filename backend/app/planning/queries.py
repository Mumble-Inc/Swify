"""Reusable semantic descriptions of common controls.

These describe controls by *role and meaning*, never by position, so one definition
covers Safari and Chrome and survives a window resize or a toolbar customisation.
"""

from __future__ import annotations

from app.domain.plan import Region, TargetQuery

#: A browser's URL bar.
#:
#: Safari labels it `smart search field`, Chrome `Address and search bar`, Firefox
#: `Search with Google or enter address`. Matching on role plus any of those phrases,
#: restricted to window chrome, identifies it without hardcoding any of them as *the*
#: answer — and `prefer_shallow` keeps the highlight on the field rather than on the
#: toolbar group that contains it.
BROWSER_ADDRESS_FIELD = TargetQuery(
    semantic="browser_address_field",
    roles=["AXTextField", "AXComboBox", "AXSearchField"],
    text_any=[
        "address",
        "smart search",
        "search field",
        "search bar",
        "search or enter",
        "search with google or enter",
        "url",
        "location",
    ],
    region=Region.CHROME,
    prefer_shallow=True,
    vlm_hint="the browser's address bar (URL field) in the toolbar at the top of the window",
)

#: The primary search input on a web page, e.g. Google's search box.
JOURNEY_ORIGIN_FIELD = TargetQuery(
    semantic="journey_origin_field",
    roles=["AXTextField", "AXComboBox", "AXSearchField"],
    text_any=["from", "origin", "source", "depart", "start"],
    text_none=["to", "destination", "dest"],
    region=Region.CONTENT,
    vlm_hint="the departure / From station field on a journey booking form",
)

JOURNEY_DESTINATION_FIELD = TargetQuery(
    semantic="journey_destination_field",
    roles=["AXTextField", "AXComboBox", "AXSearchField"],
    text_any=["to", "destination", "dest", "arriv"],
    text_none=["from", "origin", "source"],
    region=Region.CONTENT,
    vlm_hint="the destination / To station field on a journey booking form",
)

JOURNEY_DATE_FIELD = TargetQuery(
    semantic="journey_date_field",
    roles=["AXTextField", "AXComboBox", "AXButton", "AXPopUpButton"],
    text_any=["date", "journey", "travel", "dd/mm", "dd-mm"],
    region=Region.CONTENT,
    vlm_hint="the journey date field or date picker on a booking form",
)

FIND_TRAINS_CONTROL = TargetQuery(
    semantic="find_trains_control",
    roles=["AXButton", "AXLink"],
    text_any=["search", "find train", "find trains", "show trains", "submit"],
    text_none=["from", "to"],
    region=Region.CONTENT,
    vlm_hint="the button that searches or lists trains after stations are entered",
)

PAGE_SEARCH_INPUT = TargetQuery(
    semantic="page_search_input",
    roles=["AXTextField", "AXComboBox", "AXSearchField", "AXTextArea"],
    text_any=["search", "query", "find"],
    text_none=["address", "smart search"],
    region=Region.CONTENT,
    vlm_hint="the main search input box in the middle of the page",
)


def named_control(label: str, *, region: Region = Region.ANY) -> TargetQuery:
    """A control identified by a label observed on screen.

    Used by LLM-authored plans: the model may only name labels that Accessibility
    actually reported, and grounding re-resolves the label to exact bounds. The model
    never supplies coordinates.
    """
    cleaned = label.strip()
    return TargetQuery(
        semantic=f"named:{cleaned.lower()}",
        roles=[
            "AXButton",
            "AXMenuButton",
            "AXPopUpButton",
            "AXLink",
            "AXTextField",
            "AXTextArea",
            "AXComboBox",
            "AXSearchField",
            "AXCheckBox",
            "AXRadioButton",
        ],
        text_any=[cleaned.lower()],
        region=region,
        vlm_hint=f"the control labelled '{cleaned}'",
    )

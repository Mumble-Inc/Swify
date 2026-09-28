"""The coordinate contract. Every transform, on Retina and non-Retina, at non-zero origins."""

from __future__ import annotations

import pytest

from app.domain.coordinates import (
    covers_nearly_everything,
    is_within,
    logical_global_to_overlay,
    logical_global_to_screenshot,
    screenshot_to_logical_global,
)
from app.domain.observation import CapturedFrame, DisplayInfo
from app.schemas.common import TargetBounds


def frame(**kwargs) -> CapturedFrame:
    base = dict(
        frame_id="f1",
        path="/tmp/f1.png",
        width=2940,
        height=1912,
        scale_factor=2.0,
        logical_width=1470,
        logical_height=956,
        origin_x=0,
        origin_y=0,
    )
    base.update(kwargs)
    return CapturedFrame(**base)


class TestScreenshotToLogicalGlobal:
    def test_retina_halves_coordinates(self):
        # The address bar as a VLM would report it on a 2x capture.
        out = screenshot_to_logical_global(
            TargetBounds(x=920, y=110, width=1082, height=62), frame()
        )
        assert out == TargetBounds(x=460, y=55, width=541, height=31)

    def test_non_retina_is_identity(self):
        out = screenshot_to_logical_global(
            TargetBounds(x=460, y=55, width=541, height=31),
            frame(width=1470, height=956, scale_factor=1.0),
        )
        assert out == TargetBounds(x=460, y=55, width=541, height=31)

    def test_secondary_display_origin_is_converted_to_logical(self):
        # A 2x display placed to the right of a 1470-point primary: its physical
        # origin is 2940. Offsetting by the physical origin would land the highlight
        # 1470 points too far right, which is the bug a bare `/2` leaves behind.
        out = screenshot_to_logical_global(
            TargetBounds(x=200, y=100, width=400, height=60),
            frame(origin_x=2940, origin_y=0),
        )
        assert out == TargetBounds(x=1570, y=50, width=200, height=30)

    def test_negative_display_origin(self):
        out = screenshot_to_logical_global(
            TargetBounds(x=0, y=0, width=200, height=100),
            frame(origin_x=-2940, origin_y=-200),
        )
        assert out == TargetBounds(x=-1470, y=-100, width=100, height=50)

    def test_three_times_scaling(self):
        out = screenshot_to_logical_global(
            TargetBounds(x=300, y=600, width=900, height=90),
            frame(scale_factor=3.0),
        )
        assert out == TargetBounds(x=100, y=200, width=300, height=30)

    def test_zero_scale_factor_does_not_divide_by_zero(self):
        out = screenshot_to_logical_global(
            TargetBounds(x=10, y=20, width=30, height=40), frame(scale_factor=0.0)
        )
        assert out == TargetBounds(x=10, y=20, width=30, height=40)

    def test_round_trips_with_inverse(self):
        f = frame(origin_x=2940, origin_y=-200)
        original = TargetBounds(x=920, y=110, width=1082, height=62)
        logical = screenshot_to_logical_global(original, f)
        assert logical_global_to_screenshot(logical, f) == original


class TestLogicalGlobalToOverlay:
    def test_primary_display_is_identity(self):
        display = DisplayInfo(
            logical_x=0, logical_y=0, logical_width=1470, logical_height=956
        )
        bounds = TargetBounds(x=460, y=55, width=541, height=31)
        assert logical_global_to_overlay(bounds, display) == bounds

    def test_offsets_by_display_origin(self):
        display = DisplayInfo(
            logical_x=1470, logical_y=-120, logical_width=1920, logical_height=1080
        )
        out = logical_global_to_overlay(
            TargetBounds(x=1570, y=-60, width=200, height=30), display
        )
        assert out == TargetBounds(x=100, y=60, width=200, height=30)

    def test_size_is_never_scaled(self):
        display = DisplayInfo(
            logical_x=500, logical_y=500, logical_width=1000, logical_height=1000
        )
        out = logical_global_to_overlay(
            TargetBounds(x=600, y=700, width=333, height=17), display
        )
        assert (out.width, out.height) == (333, 17)


class TestCoversNearlyEverything:
    def test_full_screen_target_is_rejected(self):
        assert covers_nearly_everything(
            TargetBounds(x=0, y=0, width=1470, height=956), width=1470, height=956
        )

    def test_address_bar_is_not_full_screen(self):
        assert not covers_nearly_everything(
            TargetBounds(x=460, y=55, width=541, height=31), width=1470, height=956
        )

    def test_wide_but_short_band_is_allowed(self):
        # A full-width toolbar is a legitimate target for some steps; only rects that
        # are large in *both* axes are meaningless.
        assert not covers_nearly_everything(
            TargetBounds(x=0, y=37, width=1470, height=52), width=1470, height=956
        )

    def test_unknown_display_size_does_not_reject(self):
        assert not covers_nearly_everything(
            TargetBounds(x=0, y=0, width=100, height=100), width=0, height=0
        )


class TestIsWithin:
    RECT = dict(x=0.0, y=37.0, width=1470.0, height=839.0)

    def test_contained(self):
        assert is_within(TargetBounds(x=460, y=55, width=541, height=31), **self.RECT)

    def test_fully_outside(self):
        assert not is_within(TargetBounds(x=6, y=1046, width=248, height=36), **self.RECT)

    def test_half_in_fails_default_threshold(self):
        assert not is_within(
            TargetBounds(x=-50, y=100, width=100, height=100), **self.RECT
        )

    def test_half_in_passes_lower_threshold(self):
        assert is_within(
            TargetBounds(x=-50, y=100, width=100, height=100),
            **self.RECT,
            min_fraction=0.5,
        )

    @pytest.mark.parametrize("width,height", [(0, 10), (10, 0)])
    def test_degenerate_bounds_are_not_within(self, width, height):
        assert not is_within(
            TargetBounds(x=100, y=100, width=width, height=height), **self.RECT
        )

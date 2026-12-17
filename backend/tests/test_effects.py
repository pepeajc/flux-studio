"""Effects: gradient-map palettes and on-demand rendering of an uploaded photo."""

import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.services.effects import focus as focus_module
from app.services.effects.focus import (
    MAX_CANDIDATES,
    Box,
    Face,
    FocusCandidate,
    FocusPoint,
    choose_focus,
    detect_focus,
)
from app.services.effects.gradient_map import (
    PALETTES,
    Focus,
    _overlay_luts,
    apply_gradient_map,
    custom_stops,
)
from tests.conftest import make_settings
from tests.images import image_bytes

URL = "/api/v1/effects"


def _ramp() -> bytes:
    """Left-to-right grey ramp, so every brightness level is present."""
    image = Image.new("L", (256, 64))
    image.putdata([x for _ in range(64) for x in range(256)])
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    return buffer.getvalue()


def _pixel(png: bytes, x: int) -> tuple[int, int, int]:
    pixel = Image.open(io.BytesIO(png)).convert("RGB").getpixel((x, 0))
    assert isinstance(pixel, tuple)
    return int(pixel[0]), int(pixel[1]), int(pixel[2])


def test_palettes_are_listed_with_stops_and_defaults(client: TestClient) -> None:
    body = client.get(f"{URL}/palettes").json()

    assert [p["id"] for p in body["palettes"]] == [p.id for p in PALETTES]
    assert body["palettes"][0]["stops"][0] == {"position": 0.0, "color": "#123303"}
    assert 0 < body["default_intensity"] <= 1
    assert all(0 <= p["intensity"] <= 1 for p in body["palettes"])


def test_full_intensity_maps_black_and_white_to_the_end_colors() -> None:
    png = apply_gradient_map(_ramp(), custom_stops("#102030", "#808080", "#f0e0d0"), 1.0)

    assert _pixel(png, 0) == (0x10, 0x20, 0x30)
    assert _pixel(png, 255) == (0xF0, 0xE0, 0xD0)


def test_zero_intensity_keeps_the_photo() -> None:
    source = _ramp()
    png = apply_gradient_map(source, custom_stops("#ff0000", "#00ff00", "#0000ff"), 0.0)

    assert _pixel(png, 100) == _pixel(source, 100)


def test_render_is_deterministic_and_keeps_the_size(client: TestClient) -> None:
    def render() -> bytes:
        response = client.post(
            f"{URL}/render",
            files={"image": ("foto.png", image_bytes(size=(320, 200)), "image/png")},
            data={"palette": "ambar", "intensity": "0.66"},
        )
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"
        return response.content

    first = render()
    assert first == render()
    assert Image.open(io.BytesIO(first)).size == (320, 200)


def test_render_accepts_three_custom_colors(client: TestClient) -> None:
    response = client.post(
        f"{URL}/render",
        files={"image": ("foto.png", _ramp(), "image/png")},
        data={
            "shadows": "#000000",
            "midtones": "#ff0000",
            "highlights": "#ffffff",
            "intensity": "1",
        },
    )

    assert response.status_code == 200
    assert _pixel(response.content, 255) == (255, 255, 255)


@pytest.mark.parametrize(
    ("data", "status", "kind"),
    [
        ({"palette": "no-existe"}, 404, "not_found"),
        ({}, 422, "invalid_input"),
        ({"shadows": "#000000"}, 422, "invalid_input"),
        ({"shadows": "rojo", "midtones": "#ff0000", "highlights": "#ffffff"}, 422, "invalid_input"),
        ({"palette": "ambar", "intensity": "1.5"}, 422, None),
    ],
)
def test_render_rejects_bad_requests(
    client: TestClient, data: dict[str, str], status: int, kind: str | None
) -> None:
    response = client.post(
        f"{URL}/render",
        files={"image": ("foto.png", image_bytes(), "image/png")},
        data=data,
    )

    assert response.status_code == status
    if kind is not None:
        assert response.json()["error"]["kind"] == kind


def test_render_rejects_a_file_that_is_not_an_image(client: TestClient) -> None:
    response = client.post(
        f"{URL}/render",
        files={"image": ("foto.png", b"no soy una imagen", "image/png")},
        data={"palette": "ambar"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


# ---- Spotlight ("foco")


def _grey(size: tuple[int, int] = (200, 100), level: int = 60) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (level, level, level)).save(buffer, format="PNG")
    return buffer.getvalue()


def _brightness(png: bytes, point: tuple[int, int]) -> int:
    pixel = Image.open(io.BytesIO(png)).convert("RGB").getpixel(point)
    assert isinstance(pixel, tuple)
    return int(pixel[0])


def test_spotlight_lights_its_centre_and_fades_with_distance() -> None:
    stops = custom_stops("#3c3c3c", "#3c3c3c", "#3c3c3c")  # keeps the grey flat
    plain = apply_gradient_map(_grey(), stops, 0.0)
    lit = apply_gradient_map(_grey(), stops, 0.0, [Focus(x=0.25, y=0.5, size=0.1, strength=1.0)])

    assert _brightness(plain, (50, 50)) == 60
    assert _brightness(lit, (50, 50)) == 120  # Overlay with white doubles a dark pixel.
    middle = _brightness(lit, (70, 50))
    assert 60 < middle < 120
    assert _brightness(lit, (190, 50)) == 60  # far away: untouched.


def test_spotlight_strength_zero_changes_nothing() -> None:
    stops = custom_stops("#3c3c3c", "#3c3c3c", "#3c3c3c")
    plain = apply_gradient_map(_grey(), stops, 0.0)

    assert apply_gradient_map(_grey(), stops, 0.0, [Focus(0.5, 0.5, 0.3, 0.0)]) == plain


def test_spotlight_can_sit_on_the_border_without_failing() -> None:
    for x, y in ((0.0, 0.0), (1.0, 1.0), (0.0, 1.0)):
        png = apply_gradient_map(
            _grey(), custom_stops("#000000", "#808080", "#ffffff"), 0.5, [Focus(x, y)]
        )
        assert Image.open(io.BytesIO(png)).size == (200, 100)


def test_render_with_a_spotlight_is_brighter_there(client: TestClient) -> None:
    def render(extra: dict[str, str]) -> bytes:
        response = client.post(
            f"{URL}/render",
            files={"image": ("foto.png", _grey((320, 200)), "image/png")},
            data={"shadows": "#3c3c3c", "midtones": "#3c3c3c", "highlights": "#3c3c3c", **extra},
        )
        assert response.status_code == 200
        return response.content

    plain = render({"intensity": "0"})
    lit = render({"intensity": "0", "foci": json.dumps([{"x": 0.5, "y": 0.5, "size": 0.1}])})

    assert _brightness(lit, (160, 100)) > _brightness(plain, (160, 100))
    assert _brightness(lit, (5, 5)) == _brightness(plain, (5, 5))


@pytest.mark.parametrize(
    "extra",
    [
        {"foci": json.dumps([{"x": 0.5}])},
        {"foci": json.dumps([{"y": 0.5}])},
        {"foci": json.dumps([{"size": 0.2}])},  # no position: only the editor finds the face
        {"foci": json.dumps([{"x": 2, "y": 0.5}])},
        {"foci": json.dumps([{"x": 0.5, "y": 0.5, "ratio": 9}])},
        {"foci": json.dumps([{"x": 0.5, "y": 0.5}] * 6)},
        {"foci": "no es json"},
    ],
)
def test_render_rejects_an_incomplete_or_out_of_range_spotlight(
    client: TestClient, extra: dict[str, str]
) -> None:
    response = client.post(
        f"{URL}/render",
        files={"image": ("foto.png", image_bytes(), "image/png")},
        data={"palette": "ambar", **extra},
    )

    assert response.status_code == 422


def _level(png: bytes, point: tuple[int, int]) -> int:
    """Grey level of a pixel (the test photos are flat grey)."""
    return _brightness(png, point)


def test_an_elliptical_spotlight_reaches_further_along_its_long_side() -> None:
    stops = custom_stops("#3c3c3c", "#3c3c3c", "#3c3c3c")
    wide = apply_gradient_map(
        _grey((400, 400)), stops, 0.0, [Focus(0.5, 0.5, 0.15, 1.0, ratio=3.0)]
    )
    round_ = apply_gradient_map(_grey((400, 400)), stops, 0.0, [Focus(0.5, 0.5, 0.15, 1.0)])

    # Far along the horizontal axis only the stretched glow still lights the pixel.
    assert _level(wide, (330, 200)) > _level(round_, (330, 200)) == 60
    # A little above the centre the circle lights it and the flattened ellipse does not.
    assert _level(wide, (200, 130)) == 60 < _level(round_, (200, 130))
    assert _level(wide, (200, 200)) == _level(round_, (200, 200)) == 120


def test_several_spotlights_light_each_centre_without_adding_up() -> None:
    stops = custom_stops("#3c3c3c", "#3c3c3c", "#3c3c3c")
    spots = [Focus(0.2, 0.5, 0.08, 1.0), Focus(0.8, 0.5, 0.08, 1.0)]
    both = apply_gradient_map(_grey((400, 200)), stops, 0.0, spots)
    one = apply_gradient_map(_grey((400, 200)), stops, 0.0, spots[:1])

    assert _level(both, (80, 100)) == 120
    assert _level(both, (320, 100)) == 120
    assert _level(one, (320, 100)) == 60
    assert _level(both, (200, 100)) == 60  # between them: untouched.


def test_render_with_two_spotlights(client: TestClient) -> None:
    foci = [
        {"x": 0.2, "y": 0.5, "size": 0.08, "strength": 1},
        {"x": 0.8, "y": 0.5, "size": 0.08, "strength": 1, "ratio": 2},
    ]
    response = client.post(
        f"{URL}/render",
        files={"image": ("foto.png", _grey((400, 200)), "image/png")},
        data={
            "shadows": "#3c3c3c",
            "midtones": "#3c3c3c",
            "highlights": "#3c3c3c",
            "intensity": "0",
            "foci": json.dumps(foci),
        },
    )

    assert response.status_code == 200
    assert _brightness(response.content, (80, 100)) == 120
    assert _brightness(response.content, (320, 100)) == 120


def test_palettes_publish_the_spotlight_defaults(client: TestClient) -> None:
    body = client.get(f"{URL}/palettes").json()

    assert 0 < body["default_focus_size"] <= 1
    assert 0 < body["default_focus_strength"] <= 1


def _face(x: float, y: float, size: float, sharpness: float = 50.0) -> Face:
    return Face(Box(x - size / 2, y - size / 2, size, size), sharpness)


def test_choose_focus_prefers_the_sharp_face_over_a_bigger_blurred_one() -> None:
    player = _face(0.38, 0.2, 0.12, sharpness=67.0)
    spectator = _face(0.6, 0.8, 0.13, sharpness=36.0)

    point = choose_focus([spectator, player], None)

    assert (point.x, point.y, point.source, point.faces) == (0.38, 0.2, "face", 2)


def test_choose_focus_lists_every_face_best_first_with_the_main_one_on_top() -> None:
    player = _face(0.38, 0.2, 0.12, sharpness=67.0)
    spectator = _face(0.6, 0.8, 0.13, sharpness=36.0)

    point = choose_focus([spectator, player], None)

    assert [c.x for c in point.candidates] == pytest.approx([0.38, 0.6])
    assert [c.y for c in point.candidates] == pytest.approx([0.2, 0.8])
    assert (point.candidates[0].x, point.candidates[0].y) == (point.x, point.y)
    assert point.candidates[0].size == 0.12


def test_choose_focus_caps_the_candidates_in_a_crowd() -> None:
    crowd = [_face(0.05 + 0.04 * i, 0.5, 0.05) for i in range(MAX_CANDIDATES + 5)]

    point = choose_focus(crowd, None)

    assert point.faces == MAX_CANDIDATES + 5
    assert len(point.candidates) == MAX_CANDIDATES


def test_choose_focus_without_faces_has_no_candidates() -> None:
    assert choose_focus([], Box(0.2, 0.2, 0.4, 0.2)).candidates == ()


def test_choose_focus_favours_faces_inside_the_salient_region() -> None:
    inside = _face(0.5, 0.4, 0.1)
    outside = _face(0.05, 0.4, 0.11)

    assert choose_focus([outside, inside], Box(0.3, 0.1, 0.5, 0.6)).x == 0.5


def test_choose_focus_without_faces_uses_the_salient_centre_then_a_fixed_point() -> None:
    saliency = choose_focus([], Box(0.2, 0.2, 0.4, 0.2))
    assert (saliency.x, saliency.y) == pytest.approx((0.4, 0.3))
    assert (saliency.source, saliency.faces) == ("saliency", 0)
    fallback = choose_focus([], None)
    assert (fallback.source, fallback.faces) == ("center", 0)


def test_detect_focus_degrades_to_a_fixed_point_when_vision_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(focus_module, "_vision_scan", lambda _jpeg: None)

    assert detect_focus(image_bytes()).source == "center"


def test_detect_focus_survives_a_vision_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_jpeg: bytes) -> None:
        raise RuntimeError("Vision falló")

    monkeypatch.setattr(focus_module, "_vision_scan", boom)

    assert detect_focus(image_bytes()).source == "center"


def test_focus_endpoint_returns_the_detected_point(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.api.v1.effects.detect_focus",
        lambda _data: FocusPoint(
            0.4, 0.25, "face", 3, (FocusCandidate(0.4, 0.25, 0.12), FocusCandidate(0.7, 0.3, 0.1))
        ),
    )

    response = client.post(
        f"{URL}/focus", files={"image": ("foto.png", image_bytes(), "image/png")}
    )

    assert response.status_code == 200
    assert response.json() == {
        "x": 0.4,
        "y": 0.25,
        "source": "face",
        "faces": 3,
        "candidates": [
            {"x": 0.4, "y": 0.25, "size": 0.12},
            {"x": 0.7, "y": 0.3, "size": 0.1},
        ],
    }


def test_focus_endpoint_rejects_a_file_that_is_not_an_image(client: TestClient) -> None:
    response = client.post(
        f"{URL}/focus", files={"image": ("foto.png", b"no soy una imagen", "image/png")}
    )

    assert response.status_code == 422


# ---- Saved palettes (B-39)

SAVED = f"{URL}/saved-palettes"
MINE = {
    "name": "  Atardecer  ",
    "colors": {"shadows": "#112233", "midtones": "#AA5500", "highlights": "#FFEEDD"},
    "intensity": 0.55,
}


def test_saved_palettes_start_empty(client: TestClient) -> None:
    assert client.get(SAVED).json() == []


def test_a_saved_palette_is_listed_in_order_and_survives_a_restart(tmp_path: Path) -> None:
    settings = make_settings(tmp_path / "storage")
    with TestClient(create_app(settings)) as client:
        created = client.post(SAVED, json=MINE)
        client.post(SAVED, json={**MINE, "name": "Otra"})

        assert created.status_code == 201
        assert created.json()["name"] == "Atardecer"
        assert created.json()["colors"]["midtones"] == "#aa5500"
    with TestClient(create_app(settings)) as client:
        listed = client.get(SAVED).json()

    assert [p["name"] for p in listed] == ["Atardecer", "Otra"]
    assert listed[0]["intensity"] == 0.55


def test_a_saved_palette_can_be_deleted_once(client: TestClient) -> None:
    palette_id = client.post(SAVED, json=MINE).json()["id"]

    assert client.delete(f"{SAVED}/{palette_id}").status_code == 204
    assert client.get(SAVED).json() == []
    assert client.delete(f"{SAVED}/{palette_id}").status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"name": "   "},
        {"name": ""},
        {"name": "x" * 41},
        {"intensity": 1.5},
        {"colors": {"shadows": "rojo", "midtones": "#aa5500", "highlights": "#ffffff"}},
    ],
)
def test_an_invalid_saved_palette_is_refused(client: TestClient, change: dict[str, object]) -> None:
    assert client.post(SAVED, json={**MINE, **change}).status_code == 422
    assert client.get(SAVED).json() == []


def _zip_names(content: bytes) -> list[str]:
    import zipfile

    return zipfile.ZipFile(io.BytesIO(content)).namelist()


def test_render_batch_returns_a_zip_with_one_png_per_photo(client: TestClient) -> None:
    import zipfile

    files = [
        ("images", ("a.png", image_bytes(size=(320, 200)), "image/png")),
        ("images", ("a.png", image_bytes(size=(200, 320)), "image/png")),
    ]
    response = client.post(
        f"{URL}/render-batch", files=files, data={"palette": "ambar", "intensity": "0.66"}
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert _zip_names(response.content) == ["a-efecto-ambar.png", "a-efecto-ambar-2.png"]
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    sizes = [Image.open(io.BytesIO(archive.read(name))).size for name in archive.namelist()]
    assert sizes == [(320, 200), (200, 320)]


def test_render_batch_puts_the_spotlight_on_each_photo_without_positions(
    client: TestClient,
) -> None:
    response = client.post(
        f"{URL}/render-batch",
        files=[("images", ("a.png", image_bytes(), "image/png"))],
        data={
            "shadows": "#000000",
            "midtones": "#808080",
            "highlights": "#ffffff",
            "foci": json.dumps([{"size": 0.3, "strength": 1.0, "ratio": 1.0}]),
        },
    )

    assert response.status_code == 200
    assert _zip_names(response.content) == ["a-efecto-color.png"]


@pytest.mark.parametrize(
    ("data", "count", "status"),
    [
        ({"palette": "no-existe"}, 1, 404),
        ({}, 1, 422),
        ({"palette": "ambar", "foci": "no es json"}, 1, 422),
        ({"palette": "ambar"}, 31, 422),
    ],
)
def test_render_batch_rejects_bad_requests(
    client: TestClient, data: dict[str, str], count: int, status: int
) -> None:
    files = [("images", ("a.png", image_bytes(), "image/png"))] * count

    assert client.post(f"{URL}/render-batch", files=files, data=data).status_code == status


def test_render_batch_names_the_photo_that_is_not_an_image(client: TestClient) -> None:
    response = client.post(
        f"{URL}/render-batch",
        files=[("images", ("rota.png", b"no soy una imagen", "image/png"))],
        data={"palette": "ambar"},
    )

    assert response.status_code == 422
    assert "rota.png" in response.json()["error"]["message"]


def _rgb_at(png: bytes, point: tuple[int, int]) -> tuple[int, int, int]:
    pixel = Image.open(io.BytesIO(png)).convert("RGB").getpixel(point)
    assert isinstance(pixel, tuple)
    return int(pixel[0]), int(pixel[1]), int(pixel[2])


def test_a_white_spotlight_is_the_classic_soft_light_for_every_level() -> None:
    red, green, blue = (_overlay_luts("#FFFFFF")[i * 256 : (i + 1) * 256] for i in range(3))
    expected = [min(255, 2 * level) for level in range(256)]

    assert red == green == blue == expected


def test_a_coloured_spotlight_tints_its_centre_and_leaves_the_rest() -> None:
    stops = custom_stops("#3c3c3c", "#3c3c3c", "#3c3c3c")
    red = Focus(x=0.25, y=0.5, size=0.1, strength=1.0, color="#ff0000")
    lit = apply_gradient_map(_grey(), stops, 0.0, [red])

    # Overlay on a dark pixel is 2 * base * source: red doubles, green and blue go to black.
    assert _rgb_at(lit, (50, 50)) == (120, 0, 0)
    assert _rgb_at(lit, (190, 50)) == (60, 60, 60)


def test_spotlights_of_different_colours_each_keep_their_own() -> None:
    stops = custom_stops("#3c3c3c", "#3c3c3c", "#3c3c3c")
    spots = [
        Focus(0.2, 0.5, 0.08, 1.0, color="#ff0000"),
        Focus(0.8, 0.5, 0.08, 1.0, color="#0000ff"),
    ]
    both = apply_gradient_map(_grey((400, 200)), stops, 0.0, spots)

    assert _rgb_at(both, (80, 100)) == (120, 0, 0)
    assert _rgb_at(both, (320, 100)) == (0, 0, 120)
    assert _rgb_at(both, (200, 100)) == (60, 60, 60)


def test_render_accepts_a_spotlight_colour_and_rejects_a_bad_one(client: TestClient) -> None:
    def render(color: str) -> int:
        spot = {"x": 0.5, "y": 0.5, "size": 0.1, "strength": 1.0, "color": color}
        response = client.post(
            f"{URL}/render",
            files={"image": ("foto.png", _grey((320, 200)), "image/png")},
            data={
                "shadows": "#3c3c3c",
                "midtones": "#3c3c3c",
                "highlights": "#3c3c3c",
                "intensity": "0",
                "foci": json.dumps([spot]),
            },
        )
        if response.status_code == 200:
            assert _rgb_at(response.content, (160, 100)) == (0, 120, 0)
        return response.status_code

    assert render("#00ff00") == 200
    assert render("verde") == 422


def _left_half_mask(size: tuple[int, int]) -> Image.Image:
    mask = Image.new("L", size, 0)
    mask.paste(255, (0, 0, size[0] // 2, size[1]))
    return mask


def test_protecting_the_subject_gives_its_original_colours_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.services.effects.gradient_map.main_subject_mask",
        lambda data: _left_half_mask((200, 100)),
    )
    stops = custom_stops("#ff0000", "#ff0000", "#ff0000")  # everything turns red
    photo = _grey(level=90)

    plain = apply_gradient_map(photo, stops, 1.0)
    full = apply_gradient_map(photo, stops, 1.0, protect_subject=1.0)
    half = apply_gradient_map(photo, stops, 1.0, protect_subject=0.5)

    assert _rgb_at(plain, (50, 50)) == _rgb_at(plain, (150, 50)) == (255, 0, 0)
    assert _rgb_at(full, (50, 50)) == (90, 90, 90)  # the subject keeps its colours
    assert _rgb_at(full, (150, 50)) == (255, 0, 0)  # the background still gets the effect
    red, green, blue = _rgb_at(half, (50, 50))
    assert 160 < red < 180 and 40 < green < 50 and green == blue  # half way


def test_without_a_subject_or_without_protection_the_effect_covers_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stops = custom_stops("#ff0000", "#ff0000", "#ff0000")
    photo = _grey(level=90)
    plain = apply_gradient_map(photo, stops, 1.0)

    def never(_: bytes) -> Image.Image:
        raise AssertionError("the segmentation must not run with protection off")

    monkeypatch.setattr("app.services.effects.gradient_map.main_subject_mask", never)
    assert apply_gradient_map(photo, stops, 1.0, protect_subject=0.0) == plain

    monkeypatch.setattr("app.services.effects.gradient_map.main_subject_mask", lambda data: None)
    assert apply_gradient_map(photo, stops, 1.0, protect_subject=1.0) == plain


def test_a_spotlight_still_lights_the_protected_subject(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.services.effects.gradient_map.main_subject_mask",
        lambda data: _left_half_mask((200, 100)),
    )
    stops = custom_stops("#3c3c3c", "#3c3c3c", "#3c3c3c")
    spot = Focus(x=0.25, y=0.5, size=0.1, strength=1.0)
    lit = apply_gradient_map(_grey(), stops, 0.0, [spot], protect_subject=1.0)

    assert _brightness(lit, (50, 50)) == 120


def test_render_protects_the_subject_and_validates_the_amount(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.services.effects.gradient_map.main_subject_mask",
        lambda data: _left_half_mask((200, 100)),
    )

    def render(amount: str) -> tuple[int, bytes]:
        response = client.post(
            f"{URL}/render",
            files={"image": ("foto.png", _grey(level=90), "image/png")},
            data={
                "shadows": "#ff0000",
                "midtones": "#ff0000",
                "highlights": "#ff0000",
                "intensity": "1",
                "protect_subject": amount,
            },
        )
        return response.status_code, response.content

    status, png = render("1")
    assert status == 200
    assert _rgb_at(png, (50, 50)) == (90, 90, 90)
    assert _rgb_at(png, (150, 50)) == (255, 0, 0)
    assert render("1.5")[0] == 422


def test_render_batch_accepts_the_protection(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import zipfile

    monkeypatch.setattr(
        "app.services.effects.gradient_map.main_subject_mask",
        lambda data: _left_half_mask((200, 100)),
    )
    response = client.post(
        f"{URL}/render-batch",
        files=[("images", ("a.png", _grey(level=90), "image/png"))],
        data={
            "shadows": "#ff0000",
            "midtones": "#ff0000",
            "highlights": "#ff0000",
            "intensity": "1",
            "protect_subject": "1",
        },
    )

    assert response.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    assert _rgb_at(archive.read(archive.namelist()[0]), (50, 50)) == (90, 90, 90)

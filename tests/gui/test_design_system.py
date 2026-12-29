"""Design system (E0.1 §1-3): tokens meet contrast, icons draw, the orb only moves when it
should, and a theme change reaches every surface."""

from __future__ import annotations

import ast
import inspect
from collections.abc import Iterator

import pytest
from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPalette
from PySide6.QtWidgets import QApplication, QFrame, QWidget
from pytestqt.qtbot import QtBot

from eva.desktop.ui import controller as controller_module
from eva.desktop.ui.brand import app_icon, logo_pixmap, mark_pixmap
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.icons import ICON_NAMES, icon
from eva.desktop.ui.orb import FUTURE_STATES, Orb, OrbState
from eva.desktop.ui.theme import ThemeManager, install_theme, stylesheet
from eva.desktop.ui.tokens import DARK, LIGHT, VIOLET, Tokens, contrast
from eva.desktop.ui.widgets import (
    IconButton,
    IconLabel,
    SegmentedControl,
    Toggle,
    WrappedLabel,
    shadow,
    shadow_images_made,
)
from tests.gui.conftest import Ui

THEMES = [DARK, VIOLET, LIGHT]
BACKGROUNDS = ("bg", "bg_alt", "surface")


@pytest.fixture(autouse=True)
def _qt_app(qapp: QApplication) -> QApplication:
    """Pixmaps need a running QApplication, even in tests that never show a widget."""
    return qapp


def _app() -> QApplication:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    return app


@pytest.fixture
def manager() -> Iterator[ThemeManager]:
    scheme = {"value": Qt.ColorScheme.Dark}
    theme = install_theme(_app(), load_fonts(), scheme_source=lambda: scheme["value"])
    theme.test_scheme = scheme  # type: ignore[attr-defined]
    yield theme
    install_theme(_app(), load_fonts(), mode="dark")


# --- tokens ---------------------------------------------------------------------------


@pytest.mark.parametrize("tokens", THEMES, ids=lambda t: t.name)
@pytest.mark.parametrize(
    "role", ["text", "text_muted", "accent_text", "cyan_text", "success", "warning", "error"]
)
@pytest.mark.parametrize("background", BACKGROUNDS)
def test_text_tokens_meet_aa_contrast(tokens: Tokens, role: str, background: str) -> None:
    ratio = contrast(getattr(tokens, role), getattr(tokens, background))
    assert ratio >= 4.5, f"{tokens.name} {role} on {background}: {ratio:.2f}"


@pytest.mark.parametrize("tokens", THEMES, ids=lambda t: t.name)
def test_primary_button_text_meets_aa_contrast(tokens: Tokens) -> None:
    assert contrast(tokens.on_accent, tokens.accent_strong) >= 4.5


@pytest.mark.parametrize("tokens", THEMES, ids=lambda t: t.name)
@pytest.mark.parametrize("role", ["focus", "control_border", "text_muted"])
@pytest.mark.parametrize("background", BACKGROUNDS)
def test_focus_controls_and_icons_meet_3_to_1(tokens: Tokens, role: str, background: str) -> None:
    assert contrast(getattr(tokens, role), getattr(tokens, background)) >= 3.0


def test_dark_theme_keeps_the_briefed_palette() -> None:
    assert (DARK.bg, DARK.bg_alt, DARK.surface) == ("#030609", "#080F18", "#0D1722")
    assert (DARK.accent, DARK.cyan, DARK.text, DARK.text_muted) == (
        "#00D9FF",
        "#2979FF",
        "#EAF7FF",
        "#9DB3C2",
    )
    assert (DARK.success, DARK.warning, DARK.error) == ("#20E6A1", "#FFB547", "#FF6B7A")


def test_type_scale_and_spacing_are_shared() -> None:
    assert DARK.type == LIGHT.type and DARK.space == LIGHT.space and DARK.radius == LIGHT.radius
    assert DARK.type.body == 15 and DARK.radius.medium == 12


# --- icons and brand ------------------------------------------------------------------


def _drawn(image: QImage) -> int:
    return sum(
        1
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha() > 40
    )


@pytest.mark.parametrize("name", ICON_NAMES)
def test_every_icon_draws(name: str) -> None:
    image = icon(name, "#FFFFFF", 24).pixmap(24, 24).toImage()
    assert _drawn(image) >= 12, name


def test_icons_stay_sharp_at_200_percent() -> None:
    pixmap = icon("home", "#FFFFFF", 24).pixmap(QSize(24, 24), 2.0)
    assert pixmap.width() == 48 and pixmap.devicePixelRatio() == 2.0


def test_unknown_icon_is_an_error() -> None:
    with pytest.raises(KeyError):
        icon("kolam", "#FFFFFF", 24)


def test_disabled_icon_is_dimmer() -> None:
    shape = icon("lock", "#FFFFFF", 24)
    normal = shape.pixmap(24, 24, QIcon.Mode.Normal).toImage()
    disabled = shape.pixmap(24, 24, QIcon.Mode.Disabled).toImage()
    assert max(disabled.pixelColor(x, y).alpha() for x in range(24) for y in range(24)) < max(
        normal.pixelColor(x, y).alpha() for x in range(24) for y in range(24)
    )


def test_app_icon_has_every_shell_size() -> None:
    sizes = {(s.width(), s.height()) for s in app_icon().availableSizes()}
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= sizes
    assert _drawn(logo_pixmap(64).toImage()) > 600


# --- orb ------------------------------------------------------------------------------


def test_orb_states_have_text_labels() -> None:
    for state in OrbState:
        assert state.label


def test_future_states_are_declared_but_only_for_later() -> None:
    assert {s.name for s in FUTURE_STATES} == {"VOICE_VERIFICATION"}


def test_controller_never_names_a_future_state() -> None:
    tree = ast.parse(inspect.getsource(controller_module))
    named = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    assert not named & {s.name for s in FUTURE_STATES}


def test_controller_flows_produce_only_current_states(ui: Ui, qtbot: QtBot) -> None:
    seen: list[OrbState] = [ui.controller.presence]
    ui.controller.presence_changed.connect(seen.append)
    ui.say(qtbot, "remind me to stretch in 10 minutes")
    view = ui.core.pending()[0]
    ui.controller.approve(view.id, view.digest)
    ui.say(qtbot, "remind me to call the bank at 5 pm")
    ui.controller.deny(ui.core.pending()[0].id)
    ui.controller.toggle_pause()
    ui.controller.toggle_pause()
    ui.controller.lock()
    ui.controller.unlock()
    assert seen and not set(seen) & FUTURE_STATES
    assert {OrbState.PROCESSING, OrbState.WAITING, OrbState.SUCCESS} <= set(seen)
    assert {OrbState.PAUSED, OrbState.LOCKED} <= set(seen)


def _shown_orb(qtbot: QtBot, state: OrbState, *, reduce_motion: bool = False) -> Orb:
    host = QWidget()
    qtbot.addWidget(host)
    orb = Orb(96, host, reduce_motion=reduce_motion)
    orb.set_state(state)
    host.show()
    qtbot.waitExposed(host)
    return orb


@pytest.mark.parametrize("state", [OrbState.PROCESSING, OrbState.WAITING, OrbState.SUCCESS])
def test_orb_animates_only_busy_states(qtbot: QtBot, state: OrbState) -> None:
    assert _shown_orb(qtbot, state).is_animating()


@pytest.mark.parametrize(
    "state", [OrbState.IDLE, OrbState.READY, OrbState.ERROR, OrbState.PAUSED, OrbState.LOCKED]
)
def test_orb_is_still_when_nothing_happens(qtbot: QtBot, state: OrbState) -> None:
    orb = _shown_orb(qtbot, state)
    qtbot.waitUntil(lambda: not orb.is_animating(), timeout=8000)  # it settles, then draws nothing


def test_orb_stops_when_hidden_and_resumes_when_shown(qtbot: QtBot) -> None:
    orb = _shown_orb(qtbot, OrbState.PROCESSING)
    orb.window().hide()
    assert not orb.is_animating()
    orb.window().show()
    assert orb.is_animating()


def test_orb_stops_when_minimised(qtbot: QtBot) -> None:
    orb = _shown_orb(qtbot, OrbState.PROCESSING)
    orb.window().setWindowState(Qt.WindowState.WindowMinimized)
    qtbot.waitUntil(lambda: not orb.is_animating(), timeout=1000)
    orb.window().setWindowState(Qt.WindowState.WindowNoState)
    qtbot.waitUntil(orb.is_animating, timeout=1000)


def test_orb_deleted_before_its_queued_check_runs(qtbot: QtBot) -> None:
    # A window change queues a motion check; the orb may be gone by the time it runs.
    orb = _shown_orb(qtbot, OrbState.PROCESSING)
    window = orb.window()
    window.setWindowState(Qt.WindowState.WindowMinimized)
    orb.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qtbot.wait(20)
    window.setWindowState(Qt.WindowState.WindowNoState)


def test_orb_respects_reduced_motion(qtbot: QtBot) -> None:
    orb = _shown_orb(qtbot, OrbState.PROCESSING, reduce_motion=True)
    assert not orb.is_animating()
    orb.set_reduce_motion(False)
    assert orb.is_animating()


def test_orb_success_glow_ends_by_itself(qtbot: QtBot) -> None:
    orb = _shown_orb(qtbot, OrbState.SUCCESS)
    # The solid core takes 2.7 s of its own time; test_core3d.py holds it to 3 s without a clock.
    qtbot.waitUntil(lambda: not orb.is_animating(), timeout=6000)
    assert orb.state is OrbState.SUCCESS


def test_orb_draws_every_state_in_both_themes(manager: ThemeManager) -> None:
    for mode in ("dark", "violet", "light"):
        manager.apply(mode)
        for state in OrbState:
            image = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            Orb.paint_state(painter, 64, state, 0.0, manager.tokens)
            painter.end()
            assert _drawn(image) > 400, (mode, state)


# --- theme manager --------------------------------------------------------------------


def test_switching_theme_restyles_the_app(manager: ThemeManager, qtbot: QtBot) -> None:
    with qtbot.waitSignal(manager.changed):
        manager.apply("light")
    assert manager.tokens is LIGHT and manager.mode == "light"
    assert LIGHT.bg.lower() in _app().styleSheet().lower()
    assert _app().palette().color(QPalette.ColorRole.Window) == QColor(LIGHT.bg)
    manager.apply("dark")
    assert DARK.bg.lower() in _app().styleSheet().lower()


def test_theme_change_after_a_shadowed_widget_is_gone(manager: ThemeManager) -> None:
    # The theme manager outlives every window: a hook left behind by a deleted widget must
    # not run (it raised "Internal C++ object already deleted").
    holder = QWidget()
    frame = QFrame(holder)
    shadow(frame)
    holder.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    manager.apply("light")
    manager.apply("dark")


def test_disabled_icon_button_draws_in_the_faint_colour(manager: ThemeManager) -> None:
    # A disabled send button drew its white icon on a white button in the light theme.
    manager.apply("light")
    button = IconButton("send", "Send", kind="primary", role="on_accent")
    image = button.icon().pixmap(QSize(24, 24), QIcon.Mode.Disabled).toImage()
    solid = {
        image.pixelColor(x, y).name()
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha() == 255
    }
    assert solid == {QColor(LIGHT.text_faint).name()}


@pytest.mark.parametrize("tokens", [DARK, LIGHT], ids=["dark", "light"])
def test_scroll_handles_stand_out(tokens: Tokens) -> None:
    # The handle was surface_hi: 1.1 to 1.3:1, invisible on the approval window's surface.
    sheet = stylesheet(tokens, load_fonts(), 100)
    assert f"QScrollBar::handle {{ background: {tokens.control_border};" in sheet
    assert contrast(tokens.control_border, tokens.bg) >= 3
    assert contrast(tokens.control_border, tokens.surface) >= 3


def test_shadow_follows_its_surface_and_is_drawn_from_a_cache(qtbot: QtBot) -> None:
    # A QGraphicsDropShadowEffect re-blurred the whole composer on every caret blink: about
    # 1 % of a core while Eva sat idle. The shadow is now an image made once per size.
    parent = QWidget()
    qtbot.addWidget(parent)
    parent.resize(400, 300)
    surface = QFrame(parent)
    surface.setGeometry(50, 60, 200, 100)
    shadow(surface, blur=30, offset=8)
    before = shadow_images_made()
    parent.show()
    qtbot.waitExposed(parent)
    assert surface.graphicsEffect() is None
    underlay = surface.property("shadowUnderlay")
    assert isinstance(underlay, QWidget) and underlay.parentWidget() is parent
    assert underlay.geometry().contains(surface.geometry())
    surface.move(80, 90)
    qtbot.waitUntil(lambda: underlay.geometry().contains(surface.geometry()), timeout=500)
    # This size is used nowhere else, so the first paint makes exactly one new image.
    qtbot.waitUntil(lambda: shadow_images_made() == before + 1, timeout=1000)
    made = shadow_images_made()
    for _ in range(5):
        surface.update()
        qtbot.wait(5)
    assert shadow_images_made() == made  # repaints reuse the cached image
    surface.hide()
    assert not underlay.isVisible()


def test_follow_system_tracks_windows(manager: ThemeManager, qtbot: QtBot) -> None:
    scheme = manager.test_scheme  # type: ignore[attr-defined]
    scheme["value"] = Qt.ColorScheme.Light
    manager.apply("system")
    assert manager.tokens is LIGHT
    scheme["value"] = Qt.ColorScheme.Dark
    with qtbot.waitSignal(manager.changed):
        manager.system_scheme_changed()
    assert manager.tokens is DARK and manager.mode == "system"


def test_system_change_is_ignored_with_a_fixed_theme(manager: ThemeManager) -> None:
    scheme = manager.test_scheme  # type: ignore[attr-defined]
    manager.apply("light")
    scheme["value"] = Qt.ColorScheme.Dark
    manager.system_scheme_changed()
    assert manager.tokens is LIGHT


def test_unknown_theme_is_refused(manager: ThemeManager) -> None:
    with pytest.raises(ValueError):
        manager.apply("neon")


def test_text_size_scales_the_style_sheet(manager: ThemeManager) -> None:
    manager.apply("dark", text_scale=125)
    assert "font-size: 19px" in _app().styleSheet()  # 15 px body x 1.25
    manager.apply("dark", text_scale=100)
    assert "font-size: 15px" in _app().styleSheet()


def test_high_contrast_keeps_system_colours_and_wins_over_theme() -> None:
    app = _app()
    try:
        theme = install_theme(app, load_fonts(), high_contrast=True, mode="light")
        assert app.styleSheet() == ""
        assert app.palette().color(QPalette.ColorRole.Window) != QColor(LIGHT.bg)
        theme.apply("dark")
        assert app.styleSheet() == ""
    finally:
        install_theme(app, load_fonts(), mode="dark")


def test_custom_painted_widgets_follow_the_theme(manager: ThemeManager, qtbot: QtBot) -> None:
    toggle = Toggle("Reduce motion")
    qtbot.addWidget(toggle)
    manager.apply("dark")
    dark = toggle.grab().toImage()
    manager.apply("light")
    light = toggle.grab().toImage()
    assert dark != light


# --- Windows high contrast ------------------------------------------------------------


@pytest.fixture
def high_contrast(manager: ThemeManager) -> Iterator[QPalette]:
    """Windows high contrast on; yields the system palette Eva must paint with."""
    install_theme(_app(), load_fonts(), high_contrast=True)
    yield _app().palette()
    install_theme(_app(), load_fonts(), mode="dark")


def _opaque_colours(image: QImage) -> set[str]:
    return {
        image.pixelColor(x, y).name()
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha() == 255
    }


def _ink(palette: QPalette, role: QPalette.ColorRole) -> str:
    return palette.color(role).name()


def test_high_contrast_icons_take_the_system_text_colour(
    manager: ThemeManager, qtbot: QtBot
) -> None:
    before = IconButton("trash", "Delete")  # made first: it must follow the switch
    qtbot.addWidget(before)
    install_theme(_app(), load_fonts(), high_contrast=True)
    try:
        text = _ink(_app().palette(), QPalette.ColorRole.WindowText)
        after = IconLabel("lock")
        qtbot.addWidget(after)
        for image in (before.icon().pixmap(40, 40).toImage(), after.pixmap().toImage()):
            colours = _opaque_colours(image)
            assert text in colours
            assert DARK.text_muted.lower() not in colours
    finally:
        install_theme(_app(), load_fonts(), mode="dark")


def test_high_contrast_toggle_uses_system_colours(high_contrast: QPalette, qtbot: QtBot) -> None:
    toggle = Toggle("Reduce motion")
    qtbot.addWidget(toggle)
    toggle.setChecked(True)
    colours = _opaque_colours(toggle.grab().toImage())
    assert _ink(high_contrast, QPalette.ColorRole.Highlight) in colours
    assert DARK.accent_strong.lower() not in colours


def test_high_contrast_draws_no_shadows(manager: ThemeManager, qtbot: QtBot) -> None:
    window = QWidget()
    qtbot.addWidget(window)
    panel = QFrame(window)
    panel.setGeometry(40, 40, 120, 80)
    shadow(panel)
    window.resize(240, 200)
    window.show()
    underlay = panel.property("shadowUnderlay")
    assert isinstance(underlay, QWidget) and underlay.isVisible()
    install_theme(_app(), load_fonts(), high_contrast=True)
    try:
        assert not underlay.isVisible()
    finally:
        install_theme(_app(), load_fonts(), mode="dark")
    assert underlay.isVisible()


def test_high_contrast_marks_are_flat_system_discs(high_contrast: QPalette) -> None:
    colours = _opaque_colours(mark_pixmap(26, dpr=2.0).toImage())
    assert _ink(high_contrast, QPalette.ColorRole.Highlight) in colours


def test_theme_follows_windows_high_contrast_while_running(manager: ThemeManager) -> None:
    hints = _app().styleHints().accessibility()
    hints.contrastPreferenceChanged.emit(Qt.ContrastPreference.HighContrast)
    try:
        assert manager.high_contrast
        assert _app().styleSheet() == ""
    finally:
        hints.contrastPreferenceChanged.emit(Qt.ContrastPreference.NoPreference)
    assert not manager.high_contrast
    assert _app().styleSheet() != ""


# --- controls -------------------------------------------------------------------------


def test_toggle_works_from_the_keyboard(qtbot: QtBot) -> None:
    toggle = Toggle("Reduce motion")
    qtbot.addWidget(toggle)
    toggle.show()
    toggle.setFocus()
    with qtbot.waitSignal(toggle.toggled):
        qtbot.keyClick(toggle, Qt.Key.Key_Space)
    assert toggle.isChecked() and toggle.accessibleName() == "Reduce motion"
    assert toggle.focusPolicy() & Qt.FocusPolicy.TabFocus


def test_segmented_control_selects_one(qtbot: QtBot) -> None:
    control = SegmentedControl([("dark", "Dark"), ("light", "Light"), ("system", "System")])
    qtbot.addWidget(control)
    picked: list[str] = []
    control.selected.connect(picked.append)
    control.set_value("light")
    assert control.value() == "light" and picked == []  # programmatic changes stay quiet
    control.button("system").click()
    assert control.value() == "system" and picked == ["system"]


def test_failed_approval_shows_error_then_settles(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to stretch in 10 minutes")
    view = ui.core.pending()[0]
    outcome = ui.controller.approve(view.id, b"\x00" * len(view.digest))
    assert not outcome.ok
    assert ui.controller.presence is OrbState.ERROR
    qtbot.waitUntil(lambda: ui.controller.presence is not OrbState.ERROR, timeout=6000)


def test_unexpected_error_shows_error_state(ui: Ui, qtbot: QtBot) -> None:
    with qtbot.waitSignal(ui.controller.error_reported):
        ui.controller.report_error()
    assert ui.controller.presence is OrbState.ERROR


def test_a_label_measures_its_longest_word_again_when_text_or_font_changes(qtbot: QtBot) -> None:
    text = WrappedLabel("reminder")
    qtbot.addWidget(text)
    first = text._longest_word()
    assert text._longest_word() == first == text.fontMetrics().horizontalAdvance("reminder")
    text.setText("a much longerreminder")
    longer = text._longest_word()
    assert longer == text.fontMetrics().horizontalAdvance("longerreminder") > first
    joined = "\u00a0".join(["word"] * 40)  # Qt doesn't break a line at these spaces
    text.setText(joined)
    assert text._longest_word() == text.fontMetrics().horizontalAdvance(joined)
    assert text.heightForWidth(300) > 3 * text.fontMetrics().height()
    text.setText("a much longerreminder")
    text.setStyleSheet("font-size: 40px")
    assert text._longest_word() == text.fontMetrics().horizontalAdvance("longerreminder") > longer

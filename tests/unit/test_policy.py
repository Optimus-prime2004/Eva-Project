from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eva.core.domain.models import ActionProposal, Origin
from eva.core.policy.decisions import Clarify, Deny, Offer, PolicyContext
from eva.core.policy.engine import PolicyEngine
from eva.core.policy.registry import default_registry
from eva.core.timeutil import utc_iso

NOW = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)  # 11:30 in Asia/Kolkata
ZONE = "Asia/Kolkata"
ENGINE = PolicyEngine(default_registry())


def ctx(**kw: object) -> PolicyContext:
    base: dict[str, object] = {
        "origin": Origin.LOCAL_UI,
        "paused": False,
        "locked": False,
        "now": NOW,
        "zone": ZONE,
    }
    base.update(kw)
    return PolicyContext(**base)  # type: ignore[arg-type]


def reminder(
    text: str = "Call the bank", due: datetime | None = None, **extra: object
) -> ActionProposal:
    params: dict[str, object] = {
        "text": text,
        "due_at_utc": utc_iso(due or NOW + timedelta(hours=5, minutes=30)),
        "zone": ZONE,
    }
    params.update(extra.pop("params", {}))  # type: ignore[arg-type]
    return ActionProposal("reminder.create", 1, params, **extra)  # type: ignore[arg-type]


def deny_code(result: object) -> str:
    assert isinstance(result, Deny), result
    return result.code


def test_valid_reminder_is_offered_with_exact_preview() -> None:
    result = ENGINE.evaluate(reminder(), ctx())
    assert isinstance(result, Offer)
    assert result.destination == "this_pc"
    assert result.disclosure == ()
    assert result.cost is None
    assert result.preview.title == "Create a reminder?"
    assert result.preview.rows == (
        ("Reminder", "Call the bank"),
        ("When", "Today, 21 Dec 2026, 5:00 PM (Asia/Kolkata)"),
        ("Target", "Eva's reminder list on this PC"),
        ("Repeats", "No"),
        ("Where it shows", "In Eva on this PC, while Eva is running"),
        ("Data shared", "Nothing leaves this PC"),
        ("Cost", "None"),
        ("Requested from", "Typed on this PC"),
    )
    assert result.params == {
        "text": "Call the bank",
        "due_at_utc": "2026-12-21T11:30:00.000000Z",
        "zone": ZONE,
    }


def test_tomorrow_and_later_dates_are_labelled() -> None:
    tomorrow = ENGINE.evaluate(reminder(due=NOW + timedelta(days=1)), ctx())
    later = ENGINE.evaluate(reminder(due=datetime(2027, 1, 5, 3, 30, tzinfo=UTC)), ctx())
    assert isinstance(tomorrow, Offer) and isinstance(later, Offer)
    assert dict(tomorrow.preview.rows)["When"] == "Tomorrow, 22 Dec 2026, 11:30 AM (Asia/Kolkata)"
    assert dict(later.preview.rows)["When"] == "Tue, 5 Jan 2027, 9:00 AM (Asia/Kolkata)"


def test_unknown_action_denied() -> None:
    assert (
        deny_code(ENGINE.evaluate(ActionProposal("teleport.now", 1, {}), ctx())) == "unknown_action"
    )


def test_cloud_fallback_denied() -> None:
    assert (
        deny_code(ENGINE.evaluate(ActionProposal("cloud.fallback", 1, {}), ctx())) == "cloud_route"
    )


def test_cloud_route_on_reminder_denied() -> None:
    assert deny_code(ENGINE.evaluate(reminder(route="cloud"), ctx())) == "cloud_route"


def test_company_context_denied() -> None:
    result = ENGINE.evaluate(reminder(markers=frozenset({"company_context"})), ctx())
    assert deny_code(result) == "company_context"


def test_personal_sync_of_work_data_denied() -> None:
    p = ActionProposal("sync.push", 1, {"target": "phone"}, data_classes=frozenset({"work"}))
    assert deny_code(ENGINE.evaluate(p, ctx())) == "work_data_sync"


def test_work_data_in_any_other_action_denied_as_company_context() -> None:
    assert (
        deny_code(ENGINE.evaluate(reminder(data_classes=frozenset({"work"})), ctx()))
        == "company_context"
    )


def test_unknown_marker_denied() -> None:
    assert (
        deny_code(ENGINE.evaluate(reminder(markers=frozenset({"vip"})), ctx())) == "invalid_params"
    )


def test_paused_denies() -> None:
    assert deny_code(ENGINE.evaluate(reminder(), ctx(paused=True))) == "paused"


def test_locked_denies() -> None:
    assert deny_code(ENGINE.evaluate(reminder(), ctx(locked=True))) == "locked"


@pytest.mark.parametrize("origin", [Origin.PAIRED_DEVICE, Origin.REMOTE_CALL, Origin.LOCAL_VOICE])
def test_non_local_origins_denied_in_e0(origin: Origin) -> None:
    assert deny_code(ENGINE.evaluate(reminder(), ctx(origin=origin))) == "origin_not_allowed"


@pytest.mark.parametrize(
    "action",
    [
        "file.read",
        "screen.capture",
        "audio.listen",
        "contacts.read",
        "message.send",
        "call.place",
        "network.fetch",
        "booking.buy",
    ],
)
def test_future_capabilities_not_available(action: str) -> None:
    assert deny_code(ENGINE.evaluate(ActionProposal(action, 1, {}), ctx())) == "not_available"


@pytest.mark.parametrize("action", ["settings.permission.grant", "data.delete", "software.install"])
def test_privileged_changes_only_via_local_controls(action: str) -> None:
    assert deny_code(ENGINE.evaluate(ActionProposal(action, 1, {}), ctx())) == "local_controls_only"


def test_wrong_action_version_denied() -> None:
    p = ActionProposal("reminder.create", 2, reminder().params)
    assert deny_code(ENGINE.evaluate(p, ctx())) == "unsupported_version"


def test_past_due_time_asks_for_clarification() -> None:
    result = ENGINE.evaluate(reminder(due=NOW - timedelta(minutes=1)), ctx())
    assert isinstance(result, Clarify)
    assert "passed" in result.question


def test_due_exactly_now_is_past() -> None:
    assert isinstance(ENGINE.evaluate(reminder(due=NOW), ctx()), Clarify)


def test_more_than_366_days_ahead_denied() -> None:
    result = ENGINE.evaluate(reminder(due=NOW + timedelta(days=366, seconds=1)), ctx())
    assert deny_code(result) == "invalid_params"
    assert isinstance(ENGINE.evaluate(reminder(due=NOW + timedelta(days=366)), ctx()), Offer)


@pytest.mark.parametrize(
    "text", ["", "   ", "x" * 201, "bad\x07bell", "rtl\u202eoverride", "isolate\u2067x"]
)
def test_bad_reminder_text_denied(text: str) -> None:
    assert deny_code(ENGINE.evaluate(reminder(text=text), ctx())) == "invalid_params"


@pytest.mark.parametrize(
    "text",
    [
        "Call the bank\u2028Data shared: Nothing",  # line separator (Zl) could fake a row
        "Call the bank\u2029Cost: None",  # paragraph separator (Zp)
        "private\ue000use",  # private-use character (Co)
        "unassigned\U000e0080x",  # unassigned code point (Cn)
        "tab\tinside",
    ],
)
def test_layout_and_unassigned_characters_denied(text: str) -> None:
    assert deny_code(ENGINE.evaluate(reminder(text=text), ctx())) == "invalid_params"


@pytest.mark.parametrize(
    "text",
    [
        "Call\u034fthe bank",  # combining grapheme joiner (default-ignorable, Mn)
        "Call the bank\u3164",  # Hangul filler (default-ignorable, Lo)
        "Call\u2800the bank",  # braille blank renders as empty space
        "a\ufe00b",  # variation selector after a letter
        "Call\u17b4bank",  # Khmer inherent vowel (default-ignorable)
        "a\u0301\u0302\u0303\u0304 stack",  # four combining marks on one base
    ],
)
def test_invisible_and_stacked_characters_denied(text: str) -> None:
    assert deny_code(ENGINE.evaluate(reminder(text=text), ctx())) == "invalid_params"


@pytest.mark.parametrize(
    "text",
    [
        "a\u0301\u0302\u0303\u200d\u0304\u0305\u0306 x",  # joiner must not reset the mark count
        "a\u0301\u0302\u200c\u0303\u0304 x",
        "\u0301abc",  # mark with no base character
        "call \u0301bank",  # mark after a space has no visible base
    ],
)
def test_mark_stacking_tricks_denied(text: str) -> None:
    assert deny_code(ENGINE.evaluate(reminder(text=text), ctx())) == "invalid_params"


@pytest.mark.parametrize("text", ["Call mom \u2764\ufe0f", "ஸ்ரீ கோவில்", "Tiếng Việt"])
def test_emoji_presentation_tamil_and_diacritics_allowed(text: str) -> None:
    assert isinstance(ENGINE.evaluate(reminder(text=text), ctx()), Offer)


def test_text_is_nfc_normalised() -> None:
    result = ENGINE.evaluate(reminder(text="Cafe\u0301 visit"), ctx())
    assert isinstance(result, Offer)
    assert result.params["text"] == "Caf\u00e9 visit"


def test_tamil_and_joiners_allowed() -> None:
    result = ENGINE.evaluate(reminder(text="அம்மாவை அழை\u200d"), ctx())
    assert isinstance(result, Offer)


def test_text_is_trimmed() -> None:
    result = ENGINE.evaluate(reminder(text="  Call the bank  "), ctx())
    assert isinstance(result, Offer) and result.params["text"] == "Call the bank"


@pytest.mark.parametrize(
    "params",
    [
        {"text": "a", "due_at_utc": "2026-12-21T12:00:00.000000Z"},
        {"text": "a", "due_at_utc": "2026-12-21T12:00:00.000000Z", "zone": ZONE, "extra": 1},
        {"text": 5, "due_at_utc": "2026-12-21T12:00:00.000000Z", "zone": ZONE},
        {"text": "a", "due_at_utc": "tomorrow", "zone": ZONE},
        {"text": "a", "due_at_utc": "2026-12-21T12:00:00.000000Z", "zone": "Mars/Olympus"},
        {"text": "a", "due_at_utc": "2026-12-21T12:00:00.000000Z", "zone": "../../etc/passwd"},
    ],
)
def test_malformed_reminder_params_denied(params: dict[str, object]) -> None:
    p = ActionProposal("reminder.create", 1, params)  # type: ignore[arg-type]
    assert deny_code(ENGINE.evaluate(p, ctx())) == "invalid_params"


def test_reminder_cancel_offered_with_preview() -> None:
    p = ActionProposal(
        "reminder.cancel",
        1,
        {
            "reminder_id": "A" * 26,
            "title": "Call the bank",
            "due_at_utc": "2026-12-21T11:30:00.000000Z",
            "zone": ZONE,
        },
    )
    result = ENGINE.evaluate(p, ctx())
    assert isinstance(result, Offer)
    assert result.preview.title == "Cancel a reminder?"
    assert dict(result.preview.rows)["Reminder"] == "Call the bank"
    assert dict(result.preview.rows)["Target"] == "This reminder in Eva on this PC"


def test_reminder_cancel_bad_id_denied() -> None:
    p = ActionProposal(
        "reminder.cancel",
        1,
        {
            "reminder_id": "../x",
            "title": "t",
            "due_at_utc": "2026-12-21T11:30:00.000000Z",
            "zone": ZONE,
        },
    )
    assert deny_code(ENGINE.evaluate(p, ctx())) == "invalid_params"


json_leaf = st.one_of(st.none(), st.booleans(), st.integers(-1000, 1000), st.text(max_size=30))
json_values = st.recursive(
    json_leaf,
    lambda c: st.lists(c, max_size=3) | st.dictionaries(st.text(max_size=8), c, max_size=3),
    max_leaves=8,
)


@settings(max_examples=300, deadline=None)
@given(
    action=st.one_of(
        st.sampled_from(
            [
                "reminder.create",
                "reminder.cancel",
                "cloud.x",
                "file.read",
                "sync.push",
                "company.code",
            ]
        ),
        st.text(max_size=20),
    ),
    version=st.integers(-2, 3),
    params=st.dictionaries(st.text(max_size=12), json_values, max_size=4),
    route=st.sampled_from(["local", "cloud", ""]),
    paused=st.booleans(),
)
def test_no_allow_outcome_exists(
    action: str, version: int, params: dict[str, object], route: str, paused: bool
) -> None:
    result = ENGINE.evaluate(
        ActionProposal(action, version, params, route=route),  # type: ignore[arg-type]
        ctx(paused=paused),
    )
    assert isinstance(result, (Offer, Deny, Clarify))
    if isinstance(result, Offer):
        assert action in {"reminder.create", "reminder.cancel"}
        assert not paused and route == "local" and version == 1


@pytest.mark.parametrize(
    ("action_type", "label"),
    [
        ("reminder.create", "reminder.create"),
        ("cloud.fallback", "cloud"),
        ("settings.permission.grant", "settings.permission"),
        ("Send Call the bank!", "unrecognised"),
        ("remind.me.to.call.the.bank", "unrecognised"),
        ("", "unrecognised"),
    ],
)
def test_activity_label_never_echoes_untrusted_text(action_type: str, label: str) -> None:
    assert ENGINE.activity_label(action_type) == label

import threading

from core import confirm
from core.computer_permissions import (
    application_rule_decision,
    normalize_computer_action,
    required_permissions_for_action,
)


def test_each_computer_action_maps_to_its_own_capabilities():
    assert required_permissions_for_action("computer_control", "screenshot") == (
        "observe_screen",
    )
    assert required_permissions_for_action("computer_control", "smart_type") == (
        "type",
    )
    assert required_permissions_for_action("computer_control", "drag") == (
        "move_mouse",
        "click",
    )
    assert normalize_computer_action("computer_control", "close_application") == (
        "close_app"
    )


def test_enabled_allowlist_blocks_unknown_application_targets():
    allowed, reason = application_rule_decision(
        None,
        {
            "application_rules_enabled": True,
            "application_rule_mode": "allowlist",
            "applications": ["notepad"],
        },
    )

    assert not allowed
    assert "identify" in reason


def test_action_waits_for_a_human_confirmation_and_runs_once():
    confirm.resolve(False)
    shown = []
    runs = []
    completed = threading.Event()
    confirm.bind(
        show=lambda title, detail: shown.append((title, detail)),
        hide=lambda: None,
        log=lambda _message: None,
    )

    response = confirm.request(
        "test-sensitive-action",
        "Send this message?",
        "Review the recipient and text.",
        lambda: (runs.append("done"), completed.set(), "Sent.")[-1],
    )

    assert "CONFIRMATION_PENDING" in response
    assert shown == [("Send this message?", "Review the recipient and text.")]
    assert confirm.pending_title() == "Send this message?"
    assert runs == []

    confirm.resolve(True, key="test-sensitive-action")

    assert completed.wait(1.0)
    assert runs == ["done"]
    assert confirm.pending_title() == ""

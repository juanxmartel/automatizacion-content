from types import SimpleNamespace

from automatizacion_content.api.routes import _derive_status


def _snap(*, next_=(), tasks=()):
    return SimpleNamespace(next=tuple(next_), tasks=tuple(tasks))


def test_interrupted_when_task_has_interrupts():
    task = SimpleNamespace(interrupts=[SimpleNamespace(value={"stage": "review_data"})])
    snap = _snap(next_=("review_data",), tasks=(task,))
    assert _derive_status(snap, {"status": "running"}, has_interrupt=True) == "interrupted"


def test_complete_when_no_next_and_no_terminal_status():
    snap = _snap(next_=(), tasks=())
    assert _derive_status(snap, {"status": "running"}, has_interrupt=False) == "complete"


def test_respects_explicit_failed():
    snap = _snap(next_=(), tasks=())
    assert _derive_status(snap, {"status": "failed"}, has_interrupt=False) == "failed"


def test_respects_explicit_cancelled():
    snap = _snap(next_=(), tasks=())
    assert _derive_status(snap, {"status": "cancelled"}, has_interrupt=False) == "cancelled"


def test_running_mid_flight():
    snap = _snap(next_=("writing",), tasks=())
    assert _derive_status(snap, {"status": "running"}, has_interrupt=False) == "running"


def test_running_default_when_no_state_status():
    snap = _snap(next_=("writing",), tasks=())
    assert _derive_status(snap, {}, has_interrupt=False) == "running"

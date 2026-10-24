"""Control-room polling must stop and log terminal errors once."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_terminal_build_polling_uses_status_fallback_and_no_render_side_effect():
    html = (ROOT / "genesis" / "ui" / "index.html").read_text(encoding="utf-8")

    assert "function isTerminalBuild(build)" in html
    assert 'build.status === "failed"' in html
    assert "if (isTerminalBuild(build))" in html
    assert 'if (b.error){\n      appendLog("Error: " + b.error, true);' not in html
    assert 'if (next.error) appendLog("Error: " + next.error, true);' in html

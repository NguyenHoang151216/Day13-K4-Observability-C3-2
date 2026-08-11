from __future__ import annotations

import inspect

from app.main import _handle_chat


def test_root_trace_disables_automatic_input_and_output_capture() -> None:
    """Ngăn request/response thô bị SDK tự động gửi lên Langfuse."""
    source = inspect.getsource(_handle_chat)

    assert "capture_input=False" in source
    assert "capture_output=False" in source

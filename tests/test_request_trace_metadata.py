from __future__ import annotations

from fastapi.testclient import TestClient

from app import main as main_module
from app.agent import LabAgent
from app.main import app


class RecordingLangfuseClient:
    def __init__(self) -> None:
        self.trace_updates: list[dict] = []

    def update_current_trace(self, **kwargs) -> None:
        self.trace_updates.append(kwargs)

    def update_current_generation(self, **kwargs) -> None:
        return None


def test_request_trace_carries_correlation_id_and_request_context(monkeypatch) -> None:
    client = RecordingLangfuseClient()
    monkeypatch.setattr(main_module, "get_langfuse_client", lambda: client)

    with TestClient(app) as http:
        response = http.post(
            "/chat",
            json={
                "user_id": "student-01",
                "session_id": "session-01",
                "feature": "qa",
                "message": "Explain observability",
            },
        )

    assert response.status_code == 200
    assert client.trace_updates, "Request phải cập nhật trace metadata ở tầng request"

    metadata = client.trace_updates[0]["metadata"]
    # Đây là khóa nối Traces -> Logs: trace phải mang đúng correlation_id trả về cho client.
    assert metadata["correlation_id"] == response.json()["correlation_id"]
    assert metadata["feature"] == "qa"
    assert metadata["model"] == main_module.agent.model
    assert metadata["env"]


def test_retrieval_runs_inside_its_own_observed_span() -> None:
    # Không có span riêng cho retrieval thì waterfall không chỉ ra được rag_slow.
    assert hasattr(LabAgent._retrieve, "__wrapped__")

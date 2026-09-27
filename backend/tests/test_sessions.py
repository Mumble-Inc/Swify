def test_session_create_get_delete(client):
    created = client.post("/api/v1/sessions", json={"metadata": {"client": "test"}})
    assert created.status_code == 201
    session_id = created.json()["id"]

    fetched = client.get(f"/api/v1/sessions/{session_id}")
    assert fetched.status_code == 200
    assert fetched.json()["metadata"]["client"] == "test"

    deleted = client.delete(f"/api/v1/sessions/{session_id}")
    assert deleted.status_code == 204

    missing = client.get(f"/api/v1/sessions/{session_id}")
    assert missing.status_code == 404


def test_session_not_found(client):
    assert client.get("/api/v1/sessions/does-not-exist").status_code == 404


def test_delete_session_removes_task_events(client):
    from app.deps import get_store

    session_id = client.post("/api/v1/sessions", json={}).json()["id"]
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Demo goal"},
    ).json()["task_id"]
    client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={"event": {"type": "click", "step_id": "step-1", "payload": {}}},
    )
    store = get_store()
    assert len(store.list_events(task_id)) == 1

    assert client.delete(f"/api/v1/sessions/{session_id}").status_code == 204
    assert store.list_events(task_id) == []

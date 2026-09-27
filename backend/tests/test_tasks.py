def _create_session(client) -> str:
    response = client.post("/api/v1/sessions", json={})
    return response.json()["id"]


def test_task_lifecycle(client):
    session_id = _create_session(client)
    created = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Show me how to search Google"},
    )
    assert created.status_code == 201
    task = created.json()
    task_id = task["task_id"]
    assert task["status"] == "created"

    started = client.post(f"/api/v1/tasks/{task_id}/start")
    assert started.status_code == 200
    state = started.json()
    assert state["status"] == "waiting_for_user"
    assert len(state["steps"]) >= 1
    step_id = state["current_step_id"]
    assert state["steps"][0]["guidance"] is not None
    assert state["steps"][0]["guidance"]["type"] == "guide"
    assert "target" in state["steps"][0]["guidance"]

    event = client.post(
        f"/api/v1/tasks/{task_id}/events",
        json={"event": {"type": "click", "step_id": step_id, "payload": {}}},
    )
    assert event.status_code == 200

    verify = client.post(
        f"/api/v1/tasks/{task_id}/verify",
        json={"verification": {"step_id": step_id, "context": {}}},
    )
    assert verify.status_code == 200
    assert verify.json()["status"] == "passed"

    advance = client.post(f"/api/v1/tasks/{task_id}/advance")
    assert advance.status_code == 200
    advanced = advance.json()
    assert advanced["status"] in {"waiting_for_user", "completed"}


def test_task_create_invalid_session(client):
    response = client.post(
        "/api/v1/tasks",
        json={"session_id": "missing", "goal": "test"},
    )
    assert response.status_code == 404


def test_task_not_found(client):
    assert client.get("/api/v1/tasks/missing").status_code == 404
    assert client.post("/api/v1/tasks/missing/start").status_code == 404


def test_advance_before_verify_fails(client):
    session_id = _create_session(client)
    task_id = client.post(
        "/api/v1/tasks",
        json={"session_id": session_id, "goal": "Demo"},
    ).json()["task_id"]
    client.post(f"/api/v1/tasks/{task_id}/start")
    response = client.post(f"/api/v1/tasks/{task_id}/advance")
    assert response.status_code == 400

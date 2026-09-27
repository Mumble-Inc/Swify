#!/usr/bin/env python3
"""Mirror frontend REST+WS flow for integration testing (no mocks)."""

import asyncio
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8000"
GOAL = "How do I search something on Google"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO_FRAME = REPO_ROOT / "backend" / "examples" / "_demo_screen.png"


def http_json(method: str, path: str, body: dict | None = None) -> dict:
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode()
    req = urllib.request.Request(f"{API}{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status == 204:
            return {}
        return json.loads(resp.read().decode())


async def run_flow() -> dict:
    import websockets

    session = http_json("POST", "/api/v1/sessions", {"metadata": {}})
    session_id = session["id"]
    url = f"ws://127.0.0.1:8000/ws/{session_id}"
    ws_guides: list[dict] = []

    async with websockets.connect(url) as ws:
        started_msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        if started_msg.get("type") != "session_started":
            raise RuntimeError(f"Expected session_started, got {started_msg}")

        created = http_json(
            "POST",
            "/api/v1/tasks",
            {"session_id": session_id, "goal": GOAL},
        )
        task_id = created["task_id"]
        if DEMO_FRAME.is_file():
            http_json(
                "POST",
                f"/api/v1/tasks/{task_id}/screen",
                {
                    "screen": {
                        "frame_ref": str(DEMO_FRAME.resolve()),
                        "display_width": 1920,
                        "display_height": 1080,
                        "scale_factor": 1.0,
                    }
                },
            )
        started = http_json("POST", f"/api/v1/tasks/{task_id}/start")

        while len(ws_guides) < 1:
            raw = await asyncio.wait_for(ws.recv(), timeout=15)
            msg = json.loads(raw)
            if msg.get("type") == "guide" and msg.get("task_id") == task_id:
                ws_guides.append(msg.get("payload") or {})

        step1 = started["current_step_id"]
        await ws.send(
            json.dumps(
                {
                    "type": "user_action",
                    "task_id": task_id,
                    "payload": {"step_id": step1, "action_type": "click"},
                }
            )
        )
        await ws.send(
            json.dumps(
                {
                    "type": "verification_request",
                    "task_id": task_id,
                    "payload": {"step_id": step1},
                }
            )
        )

        verify_status = None
        while verify_status is None:
            raw = await asyncio.wait_for(ws.recv(), timeout=15)
            msg = json.loads(raw)
            if msg.get("type") == "verification_result":
                payload = msg.get("payload") or {}
                if payload.get("step_id") == step1:
                    verify_status = payload.get("status")

        advanced = http_json("POST", f"/api/v1/tasks/{task_id}/advance")

        step2_guide = None
        deadline = asyncio.get_event_loop().time() + 15
        while asyncio.get_event_loop().time() < deadline and step2_guide is None:
            raw = await asyncio.wait_for(ws.recv(), timeout=15)
            msg = json.loads(raw)
            if msg.get("type") == "guide" and msg.get("task_id") == task_id:
                payload = msg.get("payload") or {}
                if payload.get("step_id") == "step-2":
                    step2_guide = payload
                    ws_guides.append(payload)

    return {
        "session_id": session_id,
        "created": created,
        "started": started,
        "ws_guides": ws_guides,
        "verify_status": verify_status,
        "advanced": advanced,
        "step2_guide": step2_guide,
    }


def main() -> int:
    steps: list[tuple[str, bool, str]] = []

    def record(name: str, ok: bool, detail: str = "") -> None:
        steps.append((name, ok, detail))
        mark = "OK" if ok else "FAIL"
        print(f"[{mark}] {name}" + (f" — {detail}" if detail else ""))

    try:
        health = http_json("GET", "/health")
        record("1 Backend health", health.get("status") == "ok", str(health))

        result = asyncio.run(run_flow())
        created = result["created"]
        started = result["started"]

        norm_goal = created.get("goal", "")
        scenario = created.get("scenario_id")
        tutor = created.get("tutor_response")
        record(
            "5-6 Tutor + Google scenario",
            scenario == "google_search"
            and "google" in norm_goal.lower()
            and "search" in norm_goal.lower(),
            f"goal={norm_goal!r} scenario={scenario!r} tutor={tutor!r}",
        )
        record(
            "7 Task started",
            started.get("status") == "waiting_for_user",
            started.get("status"),
        )

        g1 = result["ws_guides"][0] if result["ws_guides"] else {}
        record(
            "8-9 WS guide + target",
            bool(g1.get("instruction") and g1.get("target")),
            f"{g1.get('instruction')} target={g1.get('target')}",
        )
        record(
            "11 Verify step 1",
            result["verify_status"] == "passed",
            result["verify_status"],
        )
        record(
            "12 Second step",
            result["advanced"].get("current_step_id") == "step-2"
            and bool(result["step2_guide"]),
            str(result["step2_guide"].get("instruction") if result["step2_guide"] else None),
        )

    except urllib.error.HTTPError as e:
        body = e.read().decode()
        record("HTTP error", False, f"{e.code} {body}")
    except Exception as e:
        record("Unexpected error", False, repr(e))

    failed = [s for s in steps if not s[1]]
    print("\n=== SUMMARY ===")
    for name, ok, detail in steps:
        print(f"  {'PASS' if ok else 'FAIL'}: {name}")
    if failed:
        print(f"\nFirst failure: {failed[0][0]} — {failed[0][2]}")
        return 1
    print("\nAll backend integration steps passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

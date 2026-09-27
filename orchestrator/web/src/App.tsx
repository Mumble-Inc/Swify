import { useCallback, useEffect, useMemo, useState } from "react";
import type { ControlRun, Mission, RunSummary } from "./types";

const API = "";

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, init);
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<T>;
}

function elapsed(start?: string | null) {
  if (!start) return "—";
  const ms = Date.now() - new Date(start).getTime();
  const s = Math.floor(ms / 1000);
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

function MissionCard({
  mission,
  onOpen,
}: {
  mission: Mission;
  onOpen: (m: Mission) => void;
}) {
  const files =
    (mission.changed_files?.added?.length || 0) +
    (mission.changed_files?.modified?.length || 0) +
    (mission.changed_files?.deleted?.length || 0);
  const tests = mission.test_status
    ? mission.test_status.passed
      ? mission.test_status.tests_run != null
        ? `${mission.test_status.tests_run} passed (${mission.test_status.duration_seconds.toFixed(1)}s)`
        : `passed (count unknown)`
      : `failed (exit ${mission.test_status.exit_code})`
    : "not started";
  const verification = mission.verification_result
    ? `${mission.verification_result.final_verdict}${mission.verify_fix_attempts ? ` · fixes ${mission.verify_fix_attempts}` : ""}`
    : mission.status === "VERIFYING"
      ? "RUNNING"
      : "pending";
  return (
    <div className="border border-zinc-800 rounded p-3 space-y-2 text-sm">
      <div className="flex justify-between gap-2">
        <div className="font-medium">{mission.title}</div>
        <div className="text-zinc-400">{mission.status}</div>
      </div>
      <div className="text-xs text-zinc-500 font-mono">{mission.branch || "—"}</div>
      <div className="text-xs text-zinc-400">
        Phase: {mission.current_phase} · Agent: Cursor
      </div>
      <div className="text-xs text-zinc-500 truncate">worktree: {mission.worktree_path || "—"}</div>
      <div className="text-xs text-zinc-300 truncate">{mission.progress || mission.description}</div>
      <div className="flex gap-4 text-xs text-zinc-500">
        <span>Elapsed: {elapsed(mission.start_time)}</span>
        <span>Files: {files}</span>
        <span>Tests: {tests}</span>
        <span>Verify: {verification}</span>
      </div>
      {mission.error && <div className="text-xs text-red-400">{mission.error}</div>}
      <button
        type="button"
        className="text-xs px-2 py-1 bg-zinc-800 rounded"
        onClick={() => onOpen(mission)}
      >
        Open agent
      </button>
    </div>
  );
}

function MissionDetail({ mission, runId, onClose }: { mission: Mission; runId: string; onClose: () => void }) {
  const [log, setLog] = useState<string[]>([]);
  const [tab, setTab] = useState<"output" | "activity" | "files" | "diff" | "tests" | "errors">(
    "output",
  );
  const [diff, setDiff] = useState("");

  useEffect(() => {
    fetchJson<{ lines: string[] }>(`/api/runs/${runId}/missions/${mission.id}/log`)
      .then((r) => setLog(r.lines))
      .catch(() => setLog([]));
    const t = setInterval(() => {
      fetchJson<{ lines: string[] }>(`/api/runs/${runId}/missions/${mission.id}/log`)
        .then((r) => setLog(r.lines))
        .catch(() => undefined);
    }, 2000);
    fetchJson<{ diff: string }>(`/api/runs/${runId}/missions/${mission.id}/diff`)
      .then((r) => setDiff(r.diff))
      .catch(() => setDiff(""));
    return () => clearInterval(t);
  }, [runId, mission.id]);

  return (
    <div className="fixed inset-0 bg-black/70 flex justify-end z-50">
      <div className="w-full max-w-2xl h-full bg-zinc-950 border-l border-zinc-800 p-4 overflow-auto">
        <button type="button" className="text-xs text-zinc-500 mb-3" onClick={onClose}>Close</button>
        <h2 className="text-lg font-medium">{mission.title}</h2>
        <div className="text-xs text-zinc-500 mt-1">{mission.role} · {mission.status}</div>
        <div className="text-xs font-mono text-zinc-400 mt-2">{mission.branch}</div>
        <div className="text-xs text-zinc-500 break-all">{mission.worktree_path}</div>
        <div className="flex gap-2 mt-4 text-xs">
          {(["output", "activity", "files", "diff", "tests", "errors"] as const).map((t) => (
            <button
              key={t}
              type="button"
              className={`px-2 py-1 rounded ${tab === t ? "bg-zinc-700" : "bg-zinc-900"}`}
              onClick={() => setTab(t)}
            >
              {t}
            </button>
          ))}
        </div>
        <div className="mt-3 text-xs font-mono whitespace-pre-wrap text-zinc-300 max-h-[70vh] overflow-auto">
          {tab === "output" && (log.join("\n") || mission.progress || "No output yet")}
          {tab === "activity" &&
            mission.events.map((e) => (
              <div key={e.timestamp + e.message} className="text-zinc-400">
                {new Date(e.timestamp).toLocaleTimeString()} {e.message}
              </div>
            ))}
          {tab === "files" && JSON.stringify(mission.changed_files, null, 2)}
          {tab === "diff" && (diff || "No diff yet")}
          {tab === "tests" &&
            JSON.stringify(
              { test_status: mission.test_status, verification_result: mission.verification_result },
              null,
              2,
            )}
          {tab === "errors" && (mission.error || "No errors")}
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [goal, setGoal] = useState(
    "Add a backend endpoint that returns the current Swify session state and add tests.",
  );
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [current, setCurrent] = useState<ControlRun | null>(null);
  const [selectedMission, setSelectedMission] = useState<Mission | null>(null);
  const [model, setModel] = useState("");
  const [maxConcurrent, setMaxConcurrent] = useState(3);
  const [startingRun, setStartingRun] = useState(false);

  const refreshList = useCallback(async () => {
    const list = await fetchJson<RunSummary[]>("/api/runs");
    setRuns(list);
  }, []);

  useEffect(() => {
    fetchJson<{ cursor_model?: string; max_concurrent_agents?: number }>("/api/settings")
      .then((s) => {
        setModel(s.cursor_model || "");
        setMaxConcurrent(s.max_concurrent_agents || 3);
      })
      .catch(console.error);
    refreshList().catch(console.error);
  }, [refreshList]);

  useEffect(() => {
    if (!current?.run_id) return;
    const source = new EventSource(`/api/runs/${current.run_id}/stream`);
    source.onmessage = (msg) => {
      const run = JSON.parse(msg.data) as ControlRun;
      setCurrent(run);
    };
    return () => source.close();
  }, [current?.run_id]);

  const stats = useMemo(() => {
    if (!current) return null;
    return {
      running: current.missions.filter((m) =>
        ["RUNNING", "VERIFYING", "TESTING", "REVIEWING", "STARTING"].includes(m.status),
      ).length,
      completed: current.missions.filter((m) => m.status === "COMPLETED").length,
      failed: current.missions.filter((m) => m.status === "FAILED").length,
    };
  }, [current]);

  async function startRun() {
    if (startingRun) return;
    setStartingRun(true);
    try {
      await fetchJson("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cursor_model: model, max_concurrent_agents: maxConcurrent }),
      });
      const run = await fetchJson<ControlRun>("/api/runs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          goal,
          max_concurrent_agents: maxConcurrent,
          model,
          provider: "cursor",
        }),
      });
      setCurrent(run);
      await refreshList();
    } finally {
      setStartingRun(false);
    }
  }

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 p-4 md:p-6 font-sans">
      <header className="mb-6 border-b border-zinc-800 pb-4">
        <h1 className="text-xl font-semibold tracking-tight">Swify Agent Control Center</h1>
        <p className="text-xs text-zinc-500 mt-1">ECC + Cursor · isolated worktrees · Swify control plane</p>
      </header>

      <section className="grid lg:grid-cols-3 gap-4 mb-6">
        <div className="lg:col-span-2 space-y-2">
          <label className="text-xs text-zinc-500">Goal</label>
          <textarea
            className="w-full h-24 bg-zinc-900 border border-zinc-800 rounded p-2 text-sm"
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
          />
          <button
            type="button"
            disabled={startingRun}
            className="bg-emerald-700 hover:bg-emerald-600 disabled:opacity-50 disabled:cursor-not-allowed px-4 py-2 rounded text-sm"
            onClick={() => startRun().catch((err) => alert(err instanceof Error ? err.message : String(err)))}
          >
            {startingRun ? "Starting…" : "Start run"}
          </button>
        </div>
        <div className="border border-zinc-800 rounded p-3 text-sm space-y-2">
          <div className="text-xs text-zinc-500 uppercase">Settings</div>
          <label className="text-xs text-zinc-500 block">
            Model (all agents)
            <input
              className="mt-1 w-full bg-zinc-900 border border-zinc-800 rounded p-2 text-xs font-mono"
              value={model}
              onChange={(e) => setModel(e.target.value)}
              placeholder="auto"
            />
          </label>
          <label className="text-xs text-zinc-500 block">
            Max concurrent agents
            <input
              type="number"
              min={1}
              max={8}
              className="mt-1 w-full bg-zinc-900 border border-zinc-800 rounded p-2 text-xs"
              value={maxConcurrent}
              onChange={(e) => setMaxConcurrent(Number(e.target.value))}
            />
          </label>
          <div className="text-xs text-zinc-500">Provider: cursor</div>
        </div>
      </section>

      {current && (
        <section className="mb-6 space-y-3">
          <div className="text-sm">
            <div className="text-zinc-500">Run #{current.run_id}</div>
            <div className="font-medium">{current.goal}</div>
            <div className="text-xs text-zinc-400 mt-1">
              Overall: {current.status} · Phase: {current.run_phase || "MISSIONS"} · Missions:{" "}
              {current.missions.length} · Active agents: {stats?.running ?? 0}/
              {current.max_concurrent_agents} · Completed: {stats?.completed} · Failed:{" "}
              {stats?.failed}
            </div>
            {current.errors?.length > 0 && (
              <div className="text-xs text-red-400 bg-red-950/40 border border-red-900 rounded p-2 mt-2">
                {current.errors.join(" · ")}
              </div>
            )}
          </div>
          <div className="text-xs uppercase text-zinc-500 tracking-wide">Missions</div>
          <div className="grid md:grid-cols-2 gap-3">
            {current.missions.map((m) => (
              <MissionCard key={m.id} mission={m} onOpen={setSelectedMission} />
            ))}
          </div>
          <div className="border border-zinc-800 rounded p-3 text-sm space-y-2 mt-2">
            <div className="text-xs uppercase text-zinc-500">Run pipeline</div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2 text-xs">
              <div className="bg-zinc-900 rounded p-2">
                <div className="text-zinc-500">Missions</div>
                <div>
                  {current.status === "RUNNING" || current.run_phase === "MISSIONS"
                    ? `${stats?.completed ?? 0}/${current.missions.length} done`
                    : current.missions.every((m) => m.status === "COMPLETED")
                      ? "PASSED"
                      : "FAILED"}
                </div>
                <div className="text-zinc-400">
                  impl → test → verify
                  {current.missions.some((m) => (m.verify_fix_attempts ?? 0) > 0)
                    ? " · fixes applied"
                    : ""}
                </div>
              </div>
              <div className="bg-zinc-900 rounded p-2">
                <div className="text-zinc-500">Integration</div>
                <div>
                  {current.status === "INTEGRATING"
                    ? "RUNNING"
                    : current.integration?.conflict
                      ? "CONFLICT"
                      : current.integration?.merged_missions?.length
                        ? "PASSED"
                        : "QUEUED"}
                </div>
                <div className="text-zinc-500 font-mono truncate">{current.integration_branch || "—"}</div>
              </div>
              <div className="bg-zinc-900 rounded p-2">
                <div className="text-zinc-500">Review</div>
                <div>
                  {current.final_review?.status === "approved"
                    ? "PASSED"
                    : current.final_review?.status === "changes_required"
                      ? "CHANGES_REQUIRED"
                      : ["FINAL_REVIEW", "FIXING"].includes(current.status)
                        ? "RUNNING"
                        : "QUEUED"}
                </div>
                <div className="text-zinc-400">{current.final_review?.summary?.slice(0, 80) || "—"}</div>
              </div>
              <div className="bg-zinc-900 rounded p-2">
                <div className="text-zinc-500">Final test</div>
                <div>
                  {current.final_verification
                    ? current.final_verification.passed &&
                      current.final_verification.tests_run != null
                      ? "PASSED"
                      : "FAILED"
                    : current.status === "FINAL_TEST"
                      ? "RUNNING"
                      : "QUEUED"}
                </div>
                <div className="text-zinc-400">
                  {current.final_verification
                    ? current.final_verification.tests_run != null
                      ? `${current.final_verification.tests_run} tests, ${current.final_verification.failures ?? 0} failed`
                      : "invalid (no test count)"
                    : "—"}
                </div>
              </div>
            </div>
          </div>
          {current.final_summary && (
            <pre className="text-xs bg-zinc-900 p-3 rounded text-zinc-400 whitespace-pre-wrap">
              {current.final_summary}
            </pre>
          )}
        </section>
      )}

      <section>
        <h2 className="text-sm font-medium mb-2">Run history</h2>
        <div className="space-y-2 text-xs">
          {runs.map((r) => (
            <button
              key={r.run_id}
              type="button"
              className="w-full text-left border border-zinc-800 rounded p-2 hover:bg-zinc-900"
              onClick={() => fetchJson<ControlRun>(`/api/runs/${r.run_id}`).then(setCurrent)}
            >
              <div className="font-mono text-zinc-500">{r.run_id}</div>
              <div className="truncate">{r.goal}</div>
              <div className="text-zinc-500">{r.status}</div>
            </button>
          ))}
        </div>
      </section>

      {selectedMission && current && (
        <MissionDetail
          mission={selectedMission}
          runId={current.run_id}
          onClose={() => setSelectedMission(null)}
        />
      )}
    </div>
  );
}

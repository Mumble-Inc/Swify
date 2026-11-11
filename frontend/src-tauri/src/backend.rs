//! Start the FastAPI tutoring process and keep it alive for the life of the app.
//!
//! The desktop shell never talks to a hard-coded developer URL. In the bundled app
//! the Python sources and their dependencies live in Resources; during `tauri dev`
//! they are loaded from the repository checkout. If a healthy server is already
//! bound to the tutoring port (a `uvicorn --reload` next to `tauri dev`), it is
//! reused instead of spawning a second one.

use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{AppHandle, Manager, Runtime};

pub const TUTOR_PORT: u16 = 18765;

pub struct BackendState {
    child: Mutex<Option<Child>>,
    url: Mutex<String>,
}

impl BackendState {
    fn new(url: String, child: Option<Child>) -> Self {
        Self {
            child: Mutex::new(child),
            url: Mutex::new(url),
        }
    }

    pub fn url(&self) -> String {
        self.url.lock().map(|g| g.clone()).unwrap_or_default()
    }

    pub fn stop(&self) {
        if let Ok(mut guard) = self.child.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

impl Drop for BackendState {
    fn drop(&mut self) {
        self.stop();
    }
}

#[tauri::command]
pub fn backend_url(state: tauri::State<BackendState>) -> String {
    state.url()
}

/// Build id shipped in the app bundle (`resources/backend/BUILD_ID`), if any.
#[tauri::command]
pub fn expected_backend_build_id<R: Runtime>(app: AppHandle<R>) -> Option<String> {
    let resource = app.path().resource_dir().ok()?;
    for backend in [
        resource.join("backend"),
        resource.join("resources/backend"),
    ] {
        if backend.join("app").join("main.py").exists() {
            if let Some(id) = read_build_id(&backend) {
                return Some(id);
            }
        }
    }
    None
}

pub fn start<R: Runtime>(app: &AppHandle<R>) {
    match start_inner(app) {
        Ok(state) => {
            app.manage(state);
        }
        Err(err) => {
            eprintln!("swify-backend: {err}");
            app.manage(BackendState::new(
                format!("http://127.0.0.1:{TUTOR_PORT}"),
                None,
            ));
        }
    }
}

fn start_inner<R: Runtime>(app: &AppHandle<R>) -> Result<BackendState, String> {
    let url = format!("http://127.0.0.1:{TUTOR_PORT}");
    let (python, app_dir, pythonpath) = locate_python(app)?;
    let bundled = is_bundled_backend(&app_dir);

    if port_open(TUTOR_PORT) {
        if bundled {
            eprintln!("swify-backend: clearing stale listener on {url}");
            free_port(TUTOR_PORT)?;
        } else {
            eprintln!("swify-backend: reusing process on {url}");
            return Ok(BackendState::new(url, None));
        }
    }
    let mut cmd = Command::new(&python);
    cmd.args([
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        &TUTOR_PORT.to_string(),
        "--log-level",
        "warning",
    ])
    .current_dir(&app_dir)
    .env("PYTHONUNBUFFERED", "1")
    .env("PYTHONDONTWRITEBYTECODE", "1")
    .env("PATH", "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
    .stdin(Stdio::null())
    .stdout(Stdio::null());

    if let Some(log) = open_log() {
        cmd.stderr(Stdio::from(log));
    } else {
        cmd.stderr(Stdio::piped());
    }

    if !pythonpath.is_empty() {
        cmd.env("PYTHONPATH", pythonpath);
    }
    if let Some(build_id) = read_build_id(&app_dir) {
        cmd.env("SWIFY_BUILD_ID", build_id);
    }

    let child = cmd.spawn().map_err(|e| {
        format!(
            "could not start the Swify service with {}: {e}",
            python.display()
        )
    })?;

    wait_until_open(TUTOR_PORT, Duration::from_secs(8)).map_err(|e| {
        format!(
            "{e} (python={}, dir={})",
            python.display(),
            app_dir.display()
        )
    })?;

    eprintln!("swify-backend: listening on {url}");
    Ok(BackendState::new(url, Some(child)))
}

fn open_log() -> Option<std::fs::File> {
    let home = std::env::var("HOME").ok()?;
    let dir = PathBuf::from(home).join(".swify");
    std::fs::create_dir_all(&dir).ok()?;
    std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(dir.join("backend.log"))
        .ok()
}

fn port_open(port: u16) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    TcpStream::connect_timeout(&addr, Duration::from_millis(150)).is_ok()
}

fn wait_until_open(port: u16, budget: Duration) -> Result<(), String> {
    let started = Instant::now();
    while started.elapsed() < budget {
        if port_open(port) {
            return Ok(());
        }
        std::thread::sleep(Duration::from_millis(80));
    }
    Err(format!("Swify service did not start on port {port}"))
}

fn locate_python<R: Runtime>(app: &AppHandle<R>) -> Result<(PathBuf, PathBuf, String), String> {
    if let Ok(explicit) = std::env::var("SWIFY_PYTHON") {
        let python = PathBuf::from(explicit);
        if python.exists() {
            let app_dir = std::env::var("SWIFY_BACKEND_DIR")
                .map(PathBuf::from)
                .unwrap_or_else(|_| repo_backend_dir());
            return Ok((python, app_dir, String::new()));
        }
    }

    if let Ok(resource) = app.path().resource_dir() {
        for backend in [resource.join("backend"), resource.join("resources/backend")] {
            let pydeps = backend
                .parent()
                .map(|p| p.join("pydeps"))
                .unwrap_or_default();
            if backend.join("app").join("main.py").exists() {
                let python = system_python()?;
                let pythonpath = join_paths(&[pydeps, backend.clone()]);
                return Ok((python, backend, pythonpath));
            }
        }
    }

    let repo_backend = repo_backend_dir();
    let venv_python = repo_backend.join(".venv/bin/python");
    if venv_python.exists() && repo_backend.join("app/main.py").exists() {
        return Ok((venv_python, repo_backend, String::new()));
    }

    if repo_backend.join("app/main.py").exists() {
        return Ok((system_python()?, repo_backend, String::new()));
    }

    Err(
        "Swify could not find its tutoring service. Reinstall the app, or run it from the repository."
            .to_string(),
    )
}

fn repo_backend_dir() -> PathBuf {
    // Compile-time path to the checkout. Used by `tauri dev` and by a locally built
    // .app that still has the repo next to it; the bundled Resources path is tried first.
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../backend")
}

fn system_python() -> Result<PathBuf, String> {
    let homebrew = [
        "/opt/homebrew/bin/python3.12",
        "/opt/homebrew/bin/python3.11",
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3.12",
        "/usr/local/bin/python3.11",
        "/usr/local/bin/python3",
        "/usr/bin/python3",
    ];
    for path in homebrew {
        let candidate = PathBuf::from(path);
        if candidate.exists() {
            return Ok(candidate);
        }
    }
    for name in ["python3.12", "python3.11", "python3"] {
        if let Ok(path) = which(name) {
            return Ok(path);
        }
    }
    Err("Python 3.11+ is required to run Swify".to_string())
}

fn which(name: &str) -> Result<PathBuf, ()> {
    let path = std::env::var("PATH")
        .unwrap_or_else(|_| "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin".to_string());
    for dir in path.split(':') {
        let candidate = PathBuf::from(dir).join(name);
        if candidate.exists() {
            return Ok(candidate);
        }
    }
    Err(())
}

fn is_bundled_backend(app_dir: &std::path::Path) -> bool {
    let path = app_dir.to_string_lossy();
    path.contains("Swify.app") || path.contains("/resources/backend")
}

fn read_build_id(app_dir: &std::path::Path) -> Option<String> {
    let file = app_dir.join("BUILD_ID");
    std::fs::read_to_string(file)
        .ok()
        .map(|text| text.trim().to_string())
        .filter(|text| !text.is_empty())
}

fn free_port(port: u16) -> Result<(), String> {
    let deadline = Instant::now() + Duration::from_secs(3);
    while Instant::now() < deadline {
        if !port_open(port) {
            return Ok(());
        }
        kill_listeners(port, false)?;
        std::thread::sleep(Duration::from_millis(120));
    }
    if port_open(port) {
        kill_listeners(port, true)?;
        std::thread::sleep(Duration::from_millis(200));
    }
    if port_open(port) {
        return Err(format!(
            "could not free port {port} for the bundled Swify service — quit other Swify or dev servers"
        ));
    }
    Ok(())
}

fn kill_listeners(port: u16, force: bool) -> Result<(), String> {
    let output = Command::new("lsof")
        .args(["-ti", &format!("tcp:{port}")])
        .output()
        .map_err(|e| format!("could not inspect port {port}: {e}"))?;
    if !output.status.success() {
        return Ok(());
    }
    let pids = String::from_utf8_lossy(&output.stdout);
    for line in pids.lines() {
        let pid = line.trim();
        if pid.is_empty() {
            continue;
        }
        let mut cmd = Command::new("kill");
        if force {
            cmd.arg("-9");
        }
        let _ = cmd.arg(pid).status();
    }
    Ok(())
}

fn join_paths(parts: &[PathBuf]) -> String {
    parts
        .iter()
        .filter(|p| p.exists())
        .map(|p| p.display().to_string())
        .collect::<Vec<_>>()
        .join(":")
}

#[cfg(test)]
mod tests {
    use super::join_paths;
    use std::path::PathBuf;

    #[test]
    fn join_paths_skips_missing() {
        let joined = join_paths(&[PathBuf::from("/this/does/not/exist-swify")]);
        assert!(joined.is_empty());
    }
}

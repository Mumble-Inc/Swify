//! The application the user asked Swify to teach, remembered before the command
//! bar takes focus.
//!
//! Swify's own windows become frontmost as soon as the command bar opens, and on
//! macOS that also takes the menu bar. Observation must keep reading the captured
//! app. A finished lesson drops that identity so the next lesson cannot inherit it.

use std::sync::Mutex;

/// A user-facing application and, when known, the window it was showing.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct AppId {
    pub bundle_id: String,
    pub pid: i32,
    pub name: String,
    pub window_id: Option<u32>,
    pub window_title: String,
}

/// Captured target bound to one tutoring session.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct TargetContext {
    pub app: AppId,
    pub captured_at_ms: u64,
    pub session_id: String,
    pub task_id: String,
    pub generation: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Activation {
    Regular,
    Other,
}

/// What macOS reports for a running process. Supplied by the caller so the
/// decision can be tested without a desktop session.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LiveApp {
    pub bundle_id: String,
    pub pid: i32,
    pub name: String,
    pub activation: Activation,
    pub hidden: bool,
    pub terminated: bool,
}

/// One on-screen window, front to back.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ScreenWindow {
    pub owner_pid: i32,
    pub layer: i32,
    pub window_id: u32,
    pub title: String,
}

pub struct Signals<'a> {
    pub self_pid: i32,
    pub frontmost: Option<LiveApp>,
    pub menu_owner: Option<LiveApp>,
    pub windows: &'a [ScreenWindow],
    pub running: &'a [LiveApp],
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Resolve {
    App(AppId),
    /// The stored target quit or its pid now belongs to a different app.
    TargetGone,
    /// Nothing to observe. Swify itself is never invented as the target.
    NoTarget,
}

struct Pending {
    app: AppId,
    captured_at_ms: u64,
    generation: u64,
}

pub struct Store {
    pending: Option<Pending>,
    active: Option<TargetContext>,
    next_generation: u64,
    /// Highest generation already used by a finished lesson.
    retired: u64,
}

impl Store {
    pub fn new() -> Self {
        Self {
            pending: None,
            active: None,
            next_generation: 0,
            retired: 0,
        }
    }

    /// Record the app that was frontmost before Swify took focus.
    pub fn capture(&mut self, app: AppId, now_ms: u64) {
        if app.pid <= 0 {
            return;
        }
        self.next_generation += 1;
        self.pending = Some(Pending {
            app,
            captured_at_ms: now_ms,
            generation: self.next_generation,
        });
    }

    /// Bind the latest capture to a session. A capture already used by a
    /// finished lesson is not returned again.
    pub fn begin_lesson(&mut self, session_id: &str) -> Option<TargetContext> {
        if !usable_id(session_id) {
            return None;
        }
        if let Some(active) = &self.active {
            if !active.task_id.is_empty() || active.session_id != session_id {
                return None;
            }
        }
        let Some(pending) = self.pending.as_ref() else {
            self.drop_unbound(session_id);
            return None;
        };
        if pending.generation <= self.retired {
            self.drop_unbound(session_id);
            return None;
        }
        let bound = TargetContext {
            app: pending.app.clone(),
            captured_at_ms: pending.captured_at_ms,
            session_id: session_id.to_string(),
            task_id: String::new(),
            generation: pending.generation,
        };
        self.active = Some(bound.clone());
        Some(bound)
    }

    pub fn attach_task(&mut self, session_id: &str, task_id: &str) -> bool {
        if !usable_id(session_id) || !usable_id(task_id) {
            return false;
        }
        let Some(active) = &mut self.active else {
            return false;
        };
        if active.session_id != session_id {
            return false;
        }
        if !active.task_id.is_empty() && active.task_id != task_id {
            return false;
        }
        active.task_id = task_id.to_string();
        true
    }

    pub fn end_lesson(&mut self, session_id: &str, task_id: Option<&str>) {
        let Some(active) = &self.active else {
            return;
        };
        if active.session_id != session_id {
            return;
        }
        if let Some(task_id) = task_id {
            if !task_id.is_empty() && !active.task_id.is_empty() && active.task_id != task_id {
                return;
            }
        }
        let generation = active.generation;
        self.retired = self.retired.max(generation);
        self.active = None;
        if self
            .pending
            .as_ref()
            .is_some_and(|pending| pending.generation <= self.retired)
        {
            self.pending = None;
        }
    }

    pub fn active_for(&self, session_id: Option<&str>) -> Option<&TargetContext> {
        let active = self.active.as_ref()?;
        if let Some(session_id) = session_id {
            if session_id != active.session_id {
                return None;
            }
        }
        Some(active)
    }

    fn drop_unbound(&mut self, session_id: &str) {
        let Some(active) = &self.active else {
            return;
        };
        if active.session_id != session_id || !active.task_id.is_empty() {
            return;
        }
        let generation = active.generation;
        self.retired = self.retired.max(generation);
        self.active = None;
        if self
            .pending
            .as_ref()
            .is_some_and(|pending| pending.generation <= self.retired)
        {
            self.pending = None;
        }
    }
}

impl Default for Store {
    fn default() -> Self {
        Self::new()
    }
}

fn usable_id(id: &str) -> bool {
    (1..=64).contains(&id.len())
        && id
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_' || byte == b'-')
}

/// Which application observation should read.
pub fn resolve(active: Option<&TargetContext>, signals: &Signals<'_>) -> Resolve {
    if let Some(target) = active {
        if target.app.pid == signals.self_pid {
            return Resolve::TargetGone;
        }
        let live = signals.running.iter().find(|app| app.pid == target.app.pid);
        return if live.is_some_and(|app| identity_ok(&target.app, app)) {
            Resolve::App(target.app.clone())
        } else {
            Resolve::TargetGone
        };
    }

    fallback(signals)
        .map(Resolve::App)
        .unwrap_or(Resolve::NoTarget)
}

fn identity_ok(stored: &AppId, live: &LiveApp) -> bool {
    if live.terminated || live.pid != stored.pid || live.pid <= 0 {
        return false;
    }
    if !stored.bundle_id.is_empty() {
        return live.bundle_id == stored.bundle_id;
    }
    !stored.name.is_empty() && live.name == stored.name
}

fn user_facing(app: &LiveApp, self_pid: i32) -> bool {
    app.pid > 0
        && app.pid != self_pid
        && app.activation == Activation::Regular
        && !app.hidden
        && !app.terminated
}

fn window_for<'a>(signals: &'a Signals<'_>, pid: i32) -> Option<&'a ScreenWindow> {
    signals
        .windows
        .iter()
        .find(|window| window.owner_pid == pid && window.layer == 0)
}

fn from_live(app: &LiveApp, window: Option<&ScreenWindow>) -> AppId {
    AppId {
        bundle_id: app.bundle_id.clone(),
        pid: app.pid,
        name: app.name.clone(),
        window_id: window.map(|item| item.window_id),
        window_title: window.map(|item| item.title.clone()).unwrap_or_default(),
    }
}

/// ponytail: z-order fallback when capture-before-focus recorded nothing.
/// Picks the frontmost normal window that is not Swify. Wrong if an unrelated
/// normal window sits above the app the user meant; a fresh capture replaces it.
fn fallback(signals: &Signals<'_>) -> Option<AppId> {
    if let Some(app) = signals
        .frontmost
        .as_ref()
        .filter(|app| user_facing(app, signals.self_pid))
    {
        return Some(from_live(app, window_for(signals, app.pid)));
    }
    if let Some(app) = signals
        .menu_owner
        .as_ref()
        .filter(|app| user_facing(app, signals.self_pid))
    {
        return Some(from_live(app, window_for(signals, app.pid)));
    }
    for window in signals.windows {
        if window.layer != 0 {
            continue;
        }
        let Some(app) = signals
            .running
            .iter()
            .find(|app| app.pid == window.owner_pid)
        else {
            continue;
        };
        if user_facing(app, signals.self_pid) {
            return Some(from_live(app, Some(window)));
        }
    }
    None
}

fn with_store<T>(body: impl FnOnce(&mut Store) -> T) -> T {
    static STORE: Mutex<Store> = Mutex::new(Store {
        pending: None,
        active: None,
        next_generation: 0,
        retired: 0,
    });
    let mut guard = STORE
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    body(&mut guard)
}

pub fn capture(app: AppId, now_ms: u64) {
    with_store(|store| store.capture(app, now_ms));
}

pub fn begin_lesson(session_id: &str) -> bool {
    with_store(|store| store.begin_lesson(session_id).is_some())
}

pub fn attach_task(session_id: &str, task_id: &str) -> bool {
    with_store(|store| store.attach_task(session_id, task_id))
}

pub fn end_lesson(session_id: &str, task_id: Option<&str>) {
    with_store(|store| store.end_lesson(session_id, task_id));
}

pub fn active_for(session_id: Option<&str>) -> Option<TargetContext> {
    with_store(|store| store.active_for(session_id).cloned())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn app(bundle: &str, pid: i32, name: &str) -> AppId {
        AppId {
            bundle_id: bundle.to_string(),
            pid,
            name: name.to_string(),
            window_id: Some(pid as u32),
            window_title: format!("{name} window"),
        }
    }

    fn live(app: &AppId) -> LiveApp {
        LiveApp {
            bundle_id: app.bundle_id.clone(),
            pid: app.pid,
            name: app.name.clone(),
            activation: Activation::Regular,
            hidden: false,
            terminated: false,
        }
    }

    fn swify() -> LiveApp {
        LiveApp {
            bundle_id: "app.swify".to_string(),
            pid: 1,
            name: "Swify".to_string(),
            activation: Activation::Regular,
            hidden: false,
            terminated: false,
        }
    }

    fn bind(store: &mut Store, session: &str, task: &str, app: AppId) -> TargetContext {
        store.capture(app, 1_000);
        let bound = store.begin_lesson(session).expect("capture binds");
        assert!(store.attach_task(session, task));
        bound
    }

    #[test]
    fn prepare_lesson_rebinds_after_fresh_capture() {
        let mut store = Store::new();
        let safari = app("com.apple.Safari", 42, "Safari");
        store.capture(safari.clone(), 1_000);
        assert!(store.begin_lesson("ses_a").is_some());
        store.end_lesson("ses_a", None);
        store.capture(safari.clone(), 2_000);
        assert!(store.begin_lesson("ses_a").is_some());
    }

    #[test]
    fn safari_remains_when_swify_is_frontmost() {
        let mut store = Store::new();
        let safari = app("com.apple.Safari", 42, "Safari");
        let bound = bind(&mut store, "ses_a", "task_a", safari.clone());
        let swify = swify();
        let signals = Signals {
            self_pid: swify.pid,
            frontmost: Some(swify.clone()),
            menu_owner: Some(swify),
            windows: &[ScreenWindow {
                owner_pid: 1,
                layer: 3,
                window_id: 9,
                title: String::new(),
            }],
            running: &[live(&safari)],
        };
        assert_eq!(
            resolve(store.active_for(Some("ses_a")), &signals),
            Resolve::App(bound.app)
        );
    }

    #[test]
    fn chrome_remains_when_swify_is_frontmost() {
        let mut store = Store::new();
        let chrome = app("com.google.Chrome", 77, "Google Chrome");
        let bound = bind(&mut store, "ses_a", "task_a", chrome.clone());
        let swify = swify();
        let signals = Signals {
            self_pid: swify.pid,
            frontmost: Some(swify.clone()),
            menu_owner: Some(swify),
            windows: &[],
            running: &[live(&chrome)],
        };
        assert_eq!(
            resolve(store.active_for(Some("ses_a")), &signals),
            Resolve::App(bound.app)
        );
    }

    #[test]
    fn swify_alone_is_not_invented_as_a_target() {
        let swify = swify();
        let banner = LiveApp {
            bundle_id: "com.apple.notificationcenterui".to_string(),
            pid: 99,
            name: "Notification Center".to_string(),
            activation: Activation::Other,
            hidden: false,
            terminated: false,
        };
        let signals = Signals {
            self_pid: 1,
            frontmost: Some(swify.clone()),
            menu_owner: Some(swify.clone()),
            windows: &[
                ScreenWindow {
                    owner_pid: 1,
                    layer: 0,
                    window_id: 1,
                    title: "Swify".to_string(),
                },
                ScreenWindow {
                    owner_pid: 99,
                    layer: 0,
                    window_id: 2,
                    title: "Banner".to_string(),
                },
            ],
            running: &[swify, banner],
        };
        assert_eq!(resolve(None, &signals), Resolve::NoTarget);
    }

    #[test]
    fn departed_target_is_an_explicit_failure() {
        let safari = app("com.apple.Safari", 42, "Safari");
        let chrome = app("com.google.Chrome", 77, "Google Chrome");
        let target = TargetContext {
            app: safari,
            captured_at_ms: 1,
            session_id: "ses_a".to_string(),
            task_id: "task_a".to_string(),
            generation: 1,
        };
        let signals = Signals {
            self_pid: 1,
            frontmost: Some(live(&chrome)),
            menu_owner: Some(live(&chrome)),
            windows: &[ScreenWindow {
                owner_pid: 77,
                layer: 0,
                window_id: 5,
                title: "Chrome".to_string(),
            }],
            running: &[live(&chrome)],
        };
        assert_eq!(resolve(Some(&target), &signals), Resolve::TargetGone);
    }

    #[test]
    fn recycled_pid_is_an_explicit_failure() {
        let safari = app("com.apple.Safari", 42, "Safari");
        let target = TargetContext {
            app: safari,
            captured_at_ms: 1,
            session_id: "ses_a".to_string(),
            task_id: "task_a".to_string(),
            generation: 1,
        };
        let recycled = LiveApp {
            bundle_id: "com.apple.Terminal".to_string(),
            pid: 42,
            name: "Terminal".to_string(),
            activation: Activation::Regular,
            hidden: false,
            terminated: false,
        };
        let signals = Signals {
            self_pid: 1,
            frontmost: Some(recycled.clone()),
            menu_owner: None,
            windows: &[],
            running: &[recycled],
        };
        assert_eq!(resolve(Some(&target), &signals), Resolve::TargetGone);
    }

    #[test]
    fn new_lesson_does_not_reuse_the_previous_app() {
        let mut store = Store::new();
        let safari = app("com.apple.Safari", 42, "Safari");
        let chrome = app("com.google.Chrome", 77, "Google Chrome");
        bind(&mut store, "ses_a", "task_a", safari.clone());
        store.end_lesson("ses_a", Some("task_a"));

        assert!(store.begin_lesson("ses_b").is_none());
        assert!(store.active_for(Some("ses_a")).is_none());
        assert!(store.active_for(Some("ses_b")).is_none());

        store.capture(chrome.clone(), 2_000);
        let next = store.begin_lesson("ses_b").expect("fresh capture");
        assert_eq!(next.app, chrome);
        assert!(store.attach_task("ses_b", "task_b"));
        assert!(store.active_for(Some("ses_a")).is_none());
        assert_eq!(store.active_for(Some("ses_b")).unwrap().app.pid, 77);
        assert!(!store.attach_task("ses_a", "task_b"));
    }

    #[test]
    fn fallback_ignores_swify_and_reads_the_window_behind_it() {
        let chrome = app("com.google.Chrome", 77, "Google Chrome");
        let swify = swify();
        let signals = Signals {
            self_pid: 1,
            frontmost: Some(swify.clone()),
            menu_owner: Some(swify.clone()),
            windows: &[
                ScreenWindow {
                    owner_pid: 1,
                    layer: 3,
                    window_id: 1,
                    title: "overlay".to_string(),
                },
                ScreenWindow {
                    owner_pid: 77,
                    layer: 0,
                    window_id: 8,
                    title: "New Tab".to_string(),
                },
            ],
            running: &[swify, live(&chrome)],
        };
        match resolve(None, &signals) {
            Resolve::App(found) => {
                assert_eq!(found.bundle_id, "com.google.Chrome");
                assert_eq!(found.window_id, Some(8));
                assert_eq!(found.window_title, "New Tab");
            }
            other => panic!("expected Chrome, got {other:?}"),
        }
    }

    #[test]
    fn other_session_cannot_read_the_bound_target() {
        let mut store = Store::new();
        bind(
            &mut store,
            "ses_a",
            "task_a",
            app("com.apple.Safari", 42, "Safari"),
        );
        assert!(store.active_for(Some("ses_b")).is_none());
        store.end_lesson("ses_a", Some("task_other"));
        assert!(store.active_for(Some("ses_a")).is_some());
    }
}

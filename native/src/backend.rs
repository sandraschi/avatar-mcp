use std::fs::{self, File, OpenOptions};
use std::io::{Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

use tauri::path::BaseDirectory;
use tauri::{AppHandle, Emitter, Manager};

pub struct BackendProcess(pub Mutex<Option<Child>>);

const BACKEND_NAME: &str = "avatar-mcp-backend.exe";
// The installed app's own port (registry row avatar-mcp-native). Never the dev backend
// port 10793: the installed app runs next to the dev stack.
const BACKEND_PORT: u16 = 11330;
const BACKEND_TAG: &str = "avatar-mcp-backend-x86_64-pc-windows-msvc.exe";
const HEALTH_PATH: &str = "/api/v1/health";
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

fn dev_backend_path() -> Option<PathBuf> {
    if !cfg!(debug_assertions) {
        return None;
    }
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("binaries")
        .join(BACKEND_TAG);
    path.exists().then_some(path)
}

pub fn log_line(app: &AppHandle, message: &str) {
    eprintln!("[backend] {message}");
    if let Ok(dir) = app.path().app_log_dir() {
        let _ = fs::create_dir_all(&dir);
        let log_path = dir.join("backend-spawn.log");
        if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(log_path) {
            let _ = writeln!(file, "{message}");
        }
    }
}

/// `resources/` first: a flat copy next to the app is a leftover from an old install.
fn resolve_bundled_backend(app: &AppHandle) -> Result<PathBuf, String> {
    let mut tried = Vec::new();
    for candidate in [format!("resources/{BACKEND_NAME}"), BACKEND_NAME.to_string()] {
        if let Ok(path) = app.path().resolve(&candidate, BaseDirectory::Resource) {
            if path.exists() {
                return Ok(path);
            }
            tried.push(path.display().to_string());
        }
    }
    Err(format!(
        "bundled backend missing from resources (tried: {})",
        tried.join("; ")
    ))
}

fn materialize_backend(app: &AppHandle) -> Result<PathBuf, String> {
    if let Some(dev_path) = dev_backend_path() {
        log_line(app, &format!("using dev backend: {}", dev_path.display()));
        return Ok(dev_path);
    }
    let bundled = resolve_bundled_backend(app)?;
    log_line(app, &format!("using bundled backend: {}", bundled.display()));
    // Strip the Windows extended-length prefix: spawn() rejects it.
    let text = bundled.to_string_lossy().to_string();
    Ok(text
        .strip_prefix("\\\\?\\")
        .map(PathBuf::from)
        .unwrap_or(bundled))
}

#[cfg(windows)]
fn taskkill(args: &[&str]) {
    use std::os::windows::process::CommandExt;
    let _ = Command::new("taskkill.exe")
        .args(args)
        .creation_flags(CREATE_NO_WINDOW)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
}

/// Wait until the port can be bound; if it is taken, end a leftover backend of this app.
///
/// By image name only: never whoever happens to own the port, and never this app's own exe.
fn free_port(port: u16) -> bool {
    for attempt in 0..40 {
        if TcpListener::bind(("127.0.0.1", port)).is_ok() {
            return true;
        }
        if attempt == 0 {
            #[cfg(windows)]
            taskkill(&["/F", "/T", "/IM", BACKEND_NAME]);
        }
        thread::sleep(Duration::from_millis(500));
    }
    false
}

/// A onefile backend is two processes, so end the whole tree.
pub fn stop_managed_child(state: &BackendProcess) {
    if let Some(mut child) = state.0.lock().unwrap().take() {
        #[cfg(windows)]
        taskkill(&["/F", "/T", "/PID", &child.id().to_string()]);
        let _ = child.kill();
        let _ = child.wait();
    }
}

/// True when the backend answers its health route with HTTP 200 (an open port is not enough).
fn backend_is_healthy() -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], BACKEND_PORT));
    let timeout = Duration::from_secs(2);
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, timeout) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));
    let request =
        format!("GET {HEALTH_PATH} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n");
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    let mut head = [0u8; 12];
    stream.read_exact(&mut head).is_ok() && &head == b"HTTP/1.1 200"
}

pub fn spawn_backend(app: AppHandle, state: &BackendProcess) -> Result<String, String> {
    stop_managed_child(state);

    if !free_port(BACKEND_PORT) {
        return Err(format!("port {BACKEND_PORT} is held by another program"));
    }

    let backend_path = materialize_backend(&app)?;
    // Settings are written to the working folder, so that is the app data folder and not the
    // install folder. (Not executable_dir(): that exists on Linux only.)
    let data_dir = app
        .path()
        .app_data_dir()
        .map_err(|e| format!("no app data folder: {e}"))?;
    fs::create_dir_all(&data_dir)
        .map_err(|e| format!("cannot create {}: {e}", data_dir.display()))?;
    log_line(
        &app,
        &format!(
            "spawning {} on port {BACKEND_PORT} (data {})",
            backend_path.display(),
            data_dir.display()
        ),
    );

    // To a file: a pipe nobody empties fast enough blocks the backend.
    let stderr = app
        .path()
        .app_log_dir()
        .ok()
        .and_then(|dir| {
            let _ = fs::create_dir_all(&dir);
            File::create(dir.join("backend-stderr.log")).ok()
        })
        .map_or_else(Stdio::null, Stdio::from);

    let mut command = Command::new(&backend_path);
    command
        .current_dir(&data_dir)
        .env("MCP_TRANSPORT", "http")
        .env("MCP_HOST", "127.0.0.1")
        .env("MCP_PORT", BACKEND_PORT.to_string())
        .env("AVATAR_MCP_TAURI", "1")
        // Any free port: 10790 belongs to the dev stack, and /metrics is on the API as well.
        .env("METRICS_PORT", "0")
        .env(
            "VROID_HUB_REDIRECT_URI",
            format!("http://127.0.0.1:{BACKEND_PORT}/api/v1/pipeline/hub/callback"),
        )
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(stderr);

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    let child = command
        .spawn()
        .map_err(|e| format!("Failed to spawn {}: {e}", backend_path.display()))?;
    state.0.lock().unwrap().replace(child);

    thread::spawn(move || {
        for attempt in 1..=90 {
            thread::sleep(Duration::from_secs(1));
            if backend_is_healthy() {
                log_line(
                    &app,
                    &format!("Backend health check PASSED on port {BACKEND_PORT} (attempt {attempt})"),
                );
                let _ = app.emit("backend-status", "ready");
                return;
            }
        }
        log_line(&app, "Backend health check FAILED: no answer after 90 attempts");
        let _ = app.emit("backend-status", "error: backend not reachable");
    });

    Ok(format!("Backend starting on port {BACKEND_PORT}"))
}

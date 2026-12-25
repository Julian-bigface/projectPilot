use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};
use std::thread;
use std::time::Duration;

use chrono::Local;
use tauri::{
  menu::{Menu, MenuItem},
  tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
  AppHandle, LogicalPosition, Manager, Monitor, PhysicalPosition, WebviewUrl,
  WebviewWindow, WebviewWindowBuilder, WindowEvent,
};
use tauri::webview::NewWindowResponse;
use tauri_plugin_autostart::ManagerExt;

use crate::{
  append_startup_log, app_data_root, is_in_app_web_origin, open_external_in_system_browser,
  updater, DESKTOP_PORT, DEV_VITE_PORT,
};

pub const AUTOSTART_ENABLE_PATH: &str = "/__desktop/autostart/enable";
pub const AUTOSTART_DISABLE_PATH: &str = "/__desktop/autostart/disable";
pub const OPEN_DISCOVERY_PATH: &str = "/__desktop/open-discovery";
pub const OPEN_TRENDING_PATH: &str = "/__desktop/open-trending";
pub const DAILY_POPUP_HIDE_PATH: &str = "/__desktop/daily-popup/hide";

const DAILY_WINDOW_LABEL: &str = "daily-trending";
const DAILY_POPUP_WIDTH: f64 = 380.0;
const DAILY_POPUP_HEIGHT: f64 = 520.0;
const DAILY_POPUP_MARGIN: i32 = 12;
const SCHEDULER_INTERVAL: Duration = Duration::from_secs(30);

static PENDING_AUTO_SHOW: AtomicBool = AtomicBool::new(false);
static POPUP_IGNORE_BLUR_UNTIL_MS: AtomicU64 = AtomicU64::new(0);
static POPUP_HAS_BEEN_FOCUSED: AtomicBool = AtomicBool::new(false);

fn now_ms() -> u64 {
  SystemTime::now()
    .duration_since(UNIX_EPOCH)
    .map(|d| d.as_millis() as u64)
    .unwrap_or(0)
}

pub fn launched_hidden() -> bool {
  std::env::args().any(|arg| arg == "--hidden")
}

pub fn app_page_url(path_and_query: &str) -> Result<url::Url, String> {
  let origin = if cfg!(debug_assertions) {
    format!("http://localhost:{DEV_VITE_PORT}")
  } else {
    format!("http://127.0.0.1:{DESKTOP_PORT}")
  };
  url::Url::parse(&format!("{origin}{path_and_query}")).map_err(|e| e.to_string())
}

fn api_origins() -> Vec<String> {
  if cfg!(debug_assertions) {
    vec![
      format!("http://127.0.0.1:{DEV_VITE_PORT}"),
      format!("http://localhost:{DEV_VITE_PORT}"),
      "http://127.0.0.1:8000".to_string(),
    ]
  } else {
    vec![format!("http://127.0.0.1:{DESKTOP_PORT}")]
  }
}

fn log_desktop(message: &str) {
  append_startup_log(&app_data_root().join("logs"), message);
}

pub fn show_main_window(app: &AppHandle) {
  if let Some(window) = app.get_webview_window("main") {
    let _ = window.unminimize();
    let _ = window.show();
    let _ = window.set_focus();
  }
}

fn tray_hint_path() -> std::path::PathBuf {
  app_data_root().join("config").join("tray_hint_shown")
}

fn maybe_notify_tray_resident() {
  let path = tray_hint_path();
  if path.exists() {
    return;
  }
  let _ = std::fs::create_dir_all(app_data_root().join("config"));
  let _ = std::fs::write(&path, b"1");
  let _ = rfd::MessageDialog::new()
    .set_title("Project Pilot")
    .set_description("Project Pilot 仍在系统托盘运行。点击托盘图标可重新打开，退出请使用托盘菜单。")
    .set_level(rfd::MessageLevel::Info)
    .show();
}

pub fn hide_main_to_tray(app: &AppHandle) {
  if let Some(window) = app.get_webview_window("main") {
    let _ = window.unminimize();
    let _ = window.hide();
  }
  maybe_notify_tray_resident();
  maybe_flush_pending_popup(app);
}

fn main_window_in_use(app: &AppHandle) -> bool {
  let Some(window) = app.get_webview_window("main") else {
    return false;
  };
  window.is_visible().unwrap_or(false) && !window.is_minimized().unwrap_or(false)
}

pub fn attach_main_window_events(window: &WebviewWindow) {
  let app = window.app_handle().clone();
  window.on_window_event(move |event| match event {
    WindowEvent::CloseRequested { api, .. } => {
      api.prevent_close();
      hide_main_to_tray(&app);
    }
    WindowEvent::Resized(_) => {
      if let Some(main) = app.get_webview_window("main") {
        if main.is_minimized().unwrap_or(false) {
          hide_main_to_tray(&app);
        }
      }
    }
    _ => {}
  });
}

fn attach_popup_window_events(window: &WebviewWindow) {
  let app = window.app_handle().clone();
  window.on_window_event(move |event| match event {
    WindowEvent::CloseRequested { api, .. } => {
      api.prevent_close();
      hide_daily_popup(&app);
    }
    WindowEvent::Focused(true) => {
      POPUP_HAS_BEEN_FOCUSED.store(true, Ordering::SeqCst);
    }
    WindowEvent::Focused(false) => {
      if !POPUP_HAS_BEEN_FOCUSED.load(Ordering::SeqCst) {
        return;
      }
      if now_ms() < POPUP_IGNORE_BLUR_UNTIL_MS.load(Ordering::SeqCst) {
        return;
      }
      let handle = app.clone();
      thread::spawn(move || {
        thread::sleep(Duration::from_millis(250));
        let _ = handle.clone().run_on_main_thread({
          let handle = handle.clone();
          move || {
            if now_ms() < POPUP_IGNORE_BLUR_UNTIL_MS.load(Ordering::SeqCst) {
              return;
            }
            if let Some(window) = handle.get_webview_window(DAILY_WINDOW_LABEL) {
              if !window.is_focused().unwrap_or(false) {
                let _ = window.hide();
              }
            }
          }
        });
      });
    }
    _ => {}
  });
}

pub fn hide_daily_popup(app: &AppHandle) {
  if let Some(window) = app.get_webview_window(DAILY_WINDOW_LABEL) {
    let _ = window.hide();
  }
}

fn work_area_bottom_right(monitor: &Monitor) -> (i32, i32) {
  let scale = monitor.scale_factor();
  let popup_w = (DAILY_POPUP_WIDTH * scale).round() as i32;
  let popup_h = (DAILY_POPUP_HEIGHT * scale).round() as i32;
  let margin = ((DAILY_POPUP_MARGIN as f64) * scale).round() as i32;
  let work = monitor.work_area();
  let x = work.position.x + work.size.width as i32 - popup_w - margin;
  let y = work.position.y + work.size.height as i32 - popup_h - margin;
  (x, y)
}

fn position_daily_popup(app: &AppHandle, window: &WebviewWindow) {
  let monitor = window
    .current_monitor()
    .ok()
    .flatten()
    .or_else(|| app.primary_monitor().ok().flatten());
  if let Some(monitor) = monitor {
    let (x, y) = work_area_bottom_right(&monitor);
    let _ = window.set_position(PhysicalPosition::new(x, y));
  } else {
    let _ = window.set_position(LogicalPosition::new(40.0, 40.0));
  }
}

fn ensure_daily_popup(app: &AppHandle) -> Result<WebviewWindow, String> {
  if let Some(window) = app.get_webview_window(DAILY_WINDOW_LABEL) {
    return Ok(window);
  }
  let url = app_page_url("/?view=daily-trending")?;
  let app_handle = app.clone();
  let window = WebviewWindowBuilder::new(app, DAILY_WINDOW_LABEL, WebviewUrl::External(url))
    .title("今日趋势")
    .inner_size(DAILY_POPUP_WIDTH, DAILY_POPUP_HEIGHT)
    .decorations(false)
    .always_on_top(true)
    .skip_taskbar(true)
    .resizable(false)
    .visible(false)
    .focused(true)
    .on_navigation({
      let app_handle = app_handle.clone();
      move |nav_url| handle_app_navigation(&app_handle, nav_url)
    })
    .on_new_window({
      let app_handle = app_handle.clone();
      move |nav_url, _features| {
        if is_in_app_web_origin(&nav_url) {
          return NewWindowResponse::Deny;
        }
        if matches!(nav_url.scheme(), "http" | "https" | "mailto" | "tel") {
          open_external_in_system_browser(&app_handle, &nav_url);
        }
        NewWindowResponse::Deny
      }
    })
    .build()
    .map_err(|e| e.to_string())?;
  attach_popup_window_events(&window);
  Ok(window)
}

pub fn show_daily_popup(app: &AppHandle) {
  match ensure_daily_popup(app) {
    Ok(window) => {
      position_daily_popup(app, &window);
      POPUP_HAS_BEEN_FOCUSED.store(false, Ordering::SeqCst);
      POPUP_IGNORE_BLUR_UNTIL_MS.store(now_ms() + 1200, Ordering::SeqCst);
      let _ = window.show();
    }
    Err(err) => log_desktop(&format!("daily popup create failed: {err}")),
  }
}

fn maybe_flush_pending_popup(app: &AppHandle) {
  if !PENDING_AUTO_SHOW.swap(false, Ordering::SeqCst) {
    return;
  }
  let handle = app.clone();
  thread::spawn(move || {
    try_auto_show_daily_popup(&handle, true);
  });
}

fn get_json(url: &str) -> Result<serde_json::Value, String> {
  let resp = ureq::get(url).call().map_err(|e| e.to_string())?;
  if resp.status() != 200 {
    return Err(format!("HTTP {} for {url}", resp.status()));
  }
  let body = resp.into_string().map_err(|e| e.to_string())?;
  serde_json::from_str(&body).map_err(|e| e.to_string())
}

fn put_json(url: &str, body: &serde_json::Value) -> Result<(), String> {
  let resp = ureq::request("PUT", url)
    .set("Content-Type", "application/json")
    .send_string(&body.to_string())
    .map_err(|e| e.to_string())?;
  if resp.status() != 200 {
    return Err(format!("HTTP {} for {url}", resp.status()));
  }
  Ok(())
}

fn get_api_json(path_and_query: &str) -> Result<serde_json::Value, String> {
  let mut last_err = "no api origin".to_string();
  for origin in api_origins() {
    let url = format!("{origin}{path_and_query}");
    match get_json(&url) {
      Ok(value) => return Ok(value),
      Err(err) => last_err = format!("{url}: {err}"),
    }
  }
  Err(last_err)
}

fn put_api_json(path: &str, body: &serde_json::Value) -> Result<(), String> {
  let mut last_err = "no api origin".to_string();
  for origin in api_origins() {
    let url = format!("{origin}{path}");
    match put_json(&url, body) {
      Ok(()) => return Ok(()),
      Err(err) => last_err = format!("{url}: {err}"),
    }
  }
  Err(last_err)
}

fn wait_for_desktop_api() {
  loop {
    if get_api_json("/api/settings/desktop").is_ok() {
      log_desktop("desktop api ready");
      return;
    }
    thread::sleep(Duration::from_millis(500));
  }
}

fn parse_hhmm(value: &str) -> Option<(u32, u32)> {
  let mut parts = value.split(':');
  let hour = parts.next()?.parse::<u32>().ok()?;
  let minute = parts.next()?.parse::<u32>().ok()?;
  if hour > 23 || minute > 59 {
    return None;
  }
  Some((hour, minute))
}

fn trending_ok() -> Result<(), String> {
  let json = get_api_json("/api/discovery/trending?range=daily&page=1&per_page=10")?;
  let items = json
    .get("items")
    .and_then(|v| v.as_array())
    .ok_or_else(|| "trending response missing items".to_string())?;
  if items.is_empty() {
    return Err("trending daily list is empty".to_string());
  }
  Ok(())
}

fn mark_shown_today(today: &str) {
  let body = serde_json::json!({ "daily_trending_last_shown_on": today });
  if let Err(err) = put_api_json("/api/settings/desktop", &body) {
    log_desktop(&format!("write daily_trending_last_shown_on failed: {err}"));
  }
}

fn try_auto_show_daily_popup(app: &AppHandle, ignore_foreground: bool) {
  let settings = match get_api_json("/api/settings/desktop") {
    Ok(value) => value,
    Err(err) => {
      log_desktop(&format!("daily scheduler settings failed: {err}"));
      PENDING_AUTO_SHOW.store(true, Ordering::SeqCst);
      return;
    }
  };
  let enabled = settings
    .get("daily_trending_enabled")
    .and_then(|v| v.as_bool())
    .unwrap_or(true);
  if !enabled {
    PENDING_AUTO_SHOW.store(false, Ordering::SeqCst);
    return;
  }
  let today = Local::now().format("%Y-%m-%d").to_string();
  let last_shown = settings
    .get("daily_trending_last_shown_on")
    .and_then(|v| v.as_str())
    .unwrap_or("");
  if last_shown == today {
    PENDING_AUTO_SHOW.store(false, Ordering::SeqCst);
    return;
  }
  let time_text = settings
    .get("daily_trending_time")
    .and_then(|v| v.as_str())
    .unwrap_or("09:00");
  let Some((hour, minute)) = parse_hhmm(time_text) else {
    log_desktop(&format!("invalid daily_trending_time: {time_text}"));
    return;
  };
  let now = Local::now();
  let now_minutes = now.format("%H").to_string().parse::<u32>().unwrap_or(0) * 60
    + now.format("%M").to_string().parse::<u32>().unwrap_or(0);
  if now_minutes < hour * 60 + minute {
    return;
  }
  if !ignore_foreground && main_window_in_use(app) {
    PENDING_AUTO_SHOW.store(true, Ordering::SeqCst);
    return;
  }
  if let Err(err) = trending_ok() {
    log_desktop(&format!("daily trending fetch failed: {err}"));
    PENDING_AUTO_SHOW.store(true, Ordering::SeqCst);
    return;
  }
  let handle = app.clone();
  let _ = app.run_on_main_thread(move || {
    show_daily_popup(&handle);
  });
  mark_shown_today(&today);
  PENDING_AUTO_SHOW.store(false, Ordering::SeqCst);
}

fn scheduler_tick(app: &AppHandle) {
  if PENDING_AUTO_SHOW.load(Ordering::SeqCst) && !main_window_in_use(app) {
    try_auto_show_daily_popup(app, true);
    return;
  }
  try_auto_show_daily_popup(app, false);
}

pub fn spawn_daily_scheduler(app: AppHandle) {
  thread::spawn(move || {
    wait_for_desktop_api();
    loop {
      scheduler_tick(&app);
      thread::sleep(SCHEDULER_INTERVAL);
    }
  });
}

fn sync_autostart_setting(app: &AppHandle) {
  match app.autolaunch().is_enabled() {
    Ok(enabled) => {
      let body = serde_json::json!({ "autostart_enabled": enabled });
      if let Err(err) = put_api_json("/api/settings/desktop", &body) {
        log_desktop(&format!("sync autostart setting failed: {err}"));
      }
    }
    Err(err) => log_desktop(&format!("read autostart state failed: {err}")),
  }
}

pub fn spawn_autostart_sync(app: AppHandle) {
  thread::spawn(move || {
    wait_for_desktop_api();
    sync_autostart_setting(&app);
  });
}

fn set_autostart(app: &AppHandle, enabled: bool) {
  let manager = app.autolaunch();
  let result = if enabled {
    manager.enable()
  } else {
    manager.disable()
  };
  if let Err(err) = result {
    log_desktop(&format!("autostart {} failed: {err}", if enabled { "enable" } else { "disable" }));
    return;
  }
  let actual = manager.is_enabled().unwrap_or(enabled);
  let body = serde_json::json!({ "autostart_enabled": actual });
  if let Err(err) = put_api_json("/api/settings/desktop", &body) {
    log_desktop(&format!("write autostart setting failed: {err}"));
  }
}

fn query_param(url: &url::Url, key: &str) -> Option<String> {
  url
    .query_pairs()
    .find(|(k, _)| k == key)
    .map(|(_, v)| v.into_owned())
}

fn is_safe_repo_segment(value: &str) -> bool {
  !value.is_empty()
    && !value.contains('/')
    && !value.contains('\\')
    && !value.contains('?')
    && !value.contains('#')
}

fn navigate_main(app: &AppHandle, path: &str) {
  show_main_window(app);
  hide_daily_popup(app);
  if let Some(window) = app.get_webview_window("main") {
    match app_page_url(path) {
      Ok(url) => {
        if let Err(err) = window.navigate(url) {
          log_desktop(&format!("navigate main failed: {err}"));
        }
      }
      Err(err) => log_desktop(&format!("build main url failed: {err}")),
    }
  }
}

struct TrayKeepAlive(#[allow(dead_code)] tauri::tray::TrayIcon);

pub fn setup_tray(app: &tauri::App) -> Result<(), String> {
  let show_i = MenuItem::with_id(app, "tray-show", "打开主窗口", true, None::<&str>)
    .map_err(|e| e.to_string())?;
  let trending_i = MenuItem::with_id(app, "tray-trending", "今日趋势", true, None::<&str>)
    .map_err(|e| e.to_string())?;
  let quit_i = MenuItem::with_id(app, "tray-quit", "退出", true, None::<&str>)
    .map_err(|e| e.to_string())?;
  let menu = Menu::with_items(app, &[&show_i, &trending_i, &quit_i]).map_err(|e| e.to_string())?;
  let icon = app
    .default_window_icon()
    .cloned()
    .ok_or_else(|| "missing default window icon for tray".to_string())?;
  let tray = TrayIconBuilder::new()
    .icon(icon)
    .menu(&menu)
    .show_menu_on_left_click(false)
    .tooltip("Project Pilot")
    .on_menu_event(|app, event| match event.id.as_ref() {
      "tray-show" => show_main_window(app),
      "tray-trending" => show_daily_popup(app),
      "tray-quit" => app.exit(0),
      _ => {}
    })
    .on_tray_icon_event(|tray, event| {
      if let TrayIconEvent::Click {
        button: MouseButton::Left,
        button_state: MouseButtonState::Up,
        ..
      } = event
      {
        show_main_window(tray.app_handle());
      }
    })
    .build(app)
    .map_err(|e| e.to_string())?;
  app.manage(TrayKeepAlive(tray));
  Ok(())
}

pub fn handle_app_navigation(app: &AppHandle, nav_url: &url::Url) -> bool {
  if is_in_app_web_origin(nav_url) {
    match nav_url.path() {
      updater::CHECK_UPDATE_PATH => {
        updater::spawn_check(app.clone(), updater::CheckMode::Manual);
        return false;
      }
      AUTOSTART_ENABLE_PATH => {
        let handle = app.clone();
        thread::spawn(move || set_autostart(&handle, true));
        return false;
      }
      AUTOSTART_DISABLE_PATH => {
        let handle = app.clone();
        thread::spawn(move || set_autostart(&handle, false));
        return false;
      }
      OPEN_DISCOVERY_PATH => {
        let owner = query_param(nav_url, "owner").unwrap_or_default();
        let repo = query_param(nav_url, "repo").unwrap_or_default();
        if is_safe_repo_segment(&owner) && is_safe_repo_segment(&repo) {
          navigate_main(app, &format!("/discovery/r/{owner}/{repo}"));
        }
        return false;
      }
      OPEN_TRENDING_PATH => {
        let mut range = query_param(nav_url, "range").unwrap_or_else(|| "daily".to_string());
        if range != "daily" && range != "weekly" && range != "monthly" {
          range = "daily".to_string();
        }
        navigate_main(app, &format!("/discovery/trending?range={range}"));
        return false;
      }
      DAILY_POPUP_HIDE_PATH => {
        hide_daily_popup(app);
        return false;
      }
      _ => return true,
    }
  }
  if matches!(nav_url.scheme(), "http" | "https" | "mailto" | "tel") {
    open_external_in_system_browser(app, nav_url);
    return false;
  }
  false
}

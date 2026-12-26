use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::{SystemTime, UNIX_EPOCH};
use std::thread;
use std::time::Duration;

use chrono::Local;
use tauri::{
  menu::{Menu, MenuItem},
  tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
  AppHandle, LogicalPosition, Manager, Monitor, PhysicalPosition, Position, Rect, Size, WebviewUrl,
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
pub const DAILY_POPUP_PIN_PATH: &str = "/__desktop/daily-popup/pin";
pub const DAILY_POPUP_UNPIN_PATH: &str = "/__desktop/daily-popup/unpin";
pub const DAILY_POPUP_DRAG_PATH: &str = "/__desktop/daily-popup/drag";
pub const CLOSE_TRAY_PATH: &str = "/__desktop/close/tray";
pub const CLOSE_QUIT_PATH: &str = "/__desktop/close/quit";
pub const CLOSE_CANCEL_PATH: &str = "/__desktop/close/cancel";

const TRAY_ID: &str = "project-pilot";
const DAILY_WINDOW_LABEL: &str = "daily-trending";
const DAILY_POPUP_WIDTH: f64 = 380.0;
const DAILY_POPUP_HEIGHT: f64 = 520.0;
const DAILY_POPUP_MARGIN: i32 = 12;
const SCHEDULER_INTERVAL: Duration = Duration::from_secs(30);
const HOVER_SHOW_DELAY: Duration = Duration::from_millis(400);
const HOVER_HIDE_GRACE_MS: u64 = 450;
const HOVER_HIT_PAD: f64 = 28.0;
const HOVER_TRAY_PAD: f64 = 8.0;
const HOVER_POLL_INTERVAL: Duration = Duration::from_millis(100);

static PENDING_AUTO_SHOW: AtomicBool = AtomicBool::new(false);
static POPUP_IGNORE_BLUR_UNTIL_MS: AtomicU64 = AtomicU64::new(0);
static POPUP_HAS_BEEN_FOCUSED: AtomicBool = AtomicBool::new(false);
static HOVER_PREVIEW: AtomicBool = AtomicBool::new(false);
static HOVER_POLLER_RUNNING: AtomicBool = AtomicBool::new(false);
static POPUP_PINNED: AtomicBool = AtomicBool::new(false);
static POPUP_DRAGGING: AtomicBool = AtomicBool::new(false);
static POPUP_USER_PLACED: AtomicBool = AtomicBool::new(false);
static HOVER_SUPPRESSED: AtomicBool = AtomicBool::new(false);
static TRAY_BOUNDS: Mutex<Option<(f64, f64, f64, f64)>> = Mutex::new(None);
static CLOSE_PROMPT_OPEN: AtomicBool = AtomicBool::new(false);

const CLOSE_TO_TRAY_LABEL: &str = "缩小到托盘";
const CLOSE_QUIT_LABEL: &str = "退出";
const CLOSE_CANCEL_LABEL: &str = "取消";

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

pub fn hide_main_to_tray(app: &AppHandle) {
  if let Some(window) = app.get_webview_window("main") {
    let _ = window.unminimize();
    let _ = window.hide();
  }
  maybe_flush_pending_popup(app);
}

fn finish_close_prompt() {
  CLOSE_PROMPT_OPEN.store(false, Ordering::SeqCst);
}

fn prompt_main_close_fallback(app: &AppHandle) {
  let mut dialog = rfd::MessageDialog::new()
    .set_title("关闭 Project Pilot")
    .set_description("关闭窗口后要如何处理？缩小到托盘后，程序会继续在后台运行。")
    .set_level(rfd::MessageLevel::Info)
    .set_buttons(rfd::MessageButtons::YesNoCancelCustom(
      CLOSE_TO_TRAY_LABEL.to_string(),
      CLOSE_QUIT_LABEL.to_string(),
      CLOSE_CANCEL_LABEL.to_string(),
    ));
  if let Some(window) = app.get_webview_window("main") {
    dialog = dialog.set_parent(&window);
  }
  let result = dialog.show();
  finish_close_prompt();
  match result {
    rfd::MessageDialogResult::Custom(label) if label == CLOSE_TO_TRAY_LABEL => {
      hide_main_to_tray(app);
    }
    rfd::MessageDialogResult::Custom(label) if label == CLOSE_QUIT_LABEL => {
      app.exit(0);
    }
    rfd::MessageDialogResult::Yes => hide_main_to_tray(app),
    rfd::MessageDialogResult::No => app.exit(0),
    _ => {}
  }
}

fn prompt_main_close(app: &AppHandle) {
  if CLOSE_PROMPT_OPEN.swap(true, Ordering::SeqCst) {
    return;
  }
  show_main_window(app);
  let shown = app.get_webview_window("main").and_then(|window| {
    window
      .eval(
        "window.__PROJECT_PILOT_CLOSE_PROMPT__=true;window.dispatchEvent(new CustomEvent('project-pilot:close-prompt'));",
      )
      .ok()
  });
  if shown.is_none() {
    prompt_main_close_fallback(app);
  }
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
      prompt_main_close(&app);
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
    WindowEvent::Moved(_) => {
      if POPUP_DRAGGING.load(Ordering::SeqCst) {
        POPUP_USER_PLACED.store(true, Ordering::SeqCst);
      }
    }
    WindowEvent::Focused(false) => {
      if POPUP_PINNED.load(Ordering::SeqCst)
        || POPUP_DRAGGING.load(Ordering::SeqCst)
        || HOVER_PREVIEW.load(Ordering::SeqCst)
      {
        return;
      }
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
            if POPUP_PINNED.load(Ordering::SeqCst) || POPUP_DRAGGING.load(Ordering::SeqCst) {
              return;
            }
            if let Some(window) = handle.get_webview_window(DAILY_WINDOW_LABEL) {
              if !window.is_focused().unwrap_or(false) {
                hide_daily_popup(&handle);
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
  HOVER_PREVIEW.store(false, Ordering::SeqCst);
  POPUP_DRAGGING.store(false, Ordering::SeqCst);
  POPUP_USER_PLACED.store(false, Ordering::SeqCst);
  if let Some(window) = app.get_webview_window(DAILY_WINDOW_LABEL) {
    let _ = window.hide();
  }
}

fn suppress_hover_until_leave() {
  HOVER_SUPPRESSED.store(true, Ordering::SeqCst);
}

fn popup_should_stay_open() -> bool {
  POPUP_PINNED.load(Ordering::SeqCst) || POPUP_DRAGGING.load(Ordering::SeqCst)
}

#[cfg(windows)]
fn left_mouse_down() -> bool {
  #[link(name = "user32")]
  extern "system" {
    fn GetAsyncKeyState(v_key: i32) -> i16;
  }
  unsafe { GetAsyncKeyState(0x01) < 0 }
}

#[cfg(not(windows))]
fn left_mouse_down() -> bool {
  false
}

#[derive(Clone, Copy, Debug)]
struct PhysRect {
  left: i32,
  top: i32,
  right: i32,
  bottom: i32,
}

impl PhysRect {
  fn from_xywh(x: i32, y: i32, w: i32, h: i32) -> Self {
    Self {
      left: x,
      top: y,
      right: x + w,
      bottom: y + h,
    }
  }

  fn overlaps(self, other: Self) -> bool {
    self.left < other.right
      && self.right > other.left
      && self.top < other.bottom
      && self.bottom > other.top
  }
}

#[cfg(windows)]
fn visible_window_rects_by_class(class_name: &str) -> Vec<PhysRect> {
  use std::os::windows::ffi::OsStrExt;

  #[repr(C)]
  struct WinRect {
    left: i32,
    top: i32,
    right: i32,
    bottom: i32,
  }

  #[link(name = "user32")]
  extern "system" {
    fn FindWindowExW(
      parent: isize,
      after: isize,
      class_name: *const u16,
      window_name: *const u16,
    ) -> isize;
    fn IsWindowVisible(hwnd: isize) -> i32;
    fn GetWindowRect(hwnd: isize, rect: *mut WinRect) -> i32;
  }

  let class: Vec<u16> = std::ffi::OsStr::new(class_name)
    .encode_wide()
    .chain(std::iter::once(0))
    .collect();
  let mut out = Vec::new();
  let mut after = 0isize;
  loop {
    let hwnd = unsafe { FindWindowExW(0, after, class.as_ptr(), std::ptr::null()) };
    if hwnd == 0 {
      break;
    }
    after = hwnd;
    if unsafe { IsWindowVisible(hwnd) } == 0 {
      continue;
    }
    let mut rect = WinRect {
      left: 0,
      top: 0,
      right: 0,
      bottom: 0,
    };
    if unsafe { GetWindowRect(hwnd, &mut rect) } == 0 {
      continue;
    }
    let width = rect.right - rect.left;
    let height = rect.bottom - rect.top;
    if width > 0 && height > 0 {
      out.push(PhysRect {
        left: rect.left,
        top: rect.top,
        right: rect.right,
        bottom: rect.bottom,
      });
    }
  }
  out
}

struct TrayChrome {
  taskbars: Vec<PhysRect>,
  #[allow(dead_code)]
  overflows: Vec<PhysRect>,
}

fn tray_chrome() -> TrayChrome {
  #[cfg(windows)]
  {
    let mut taskbars = Vec::new();
    let mut overflows = Vec::new();
    for class_name in ["Shell_TrayWnd", "Shell_SecondaryTrayWnd"] {
      taskbars.extend(visible_window_rects_by_class(class_name));
    }
    for class_name in [
      "NotifyIconOverflowWindow",
      "TopLevelWindowForOverflowXamlIsland",
    ] {
      overflows.extend(visible_window_rects_by_class(class_name));
    }
    return TrayChrome { taskbars, overflows };
  }
  #[cfg(not(windows))]
  {
    TrayChrome {
      taskbars: Vec::new(),
      overflows: Vec::new(),
    }
  }
}

fn set_popup_pinned(pinned: bool) {
  POPUP_PINNED.store(pinned, Ordering::SeqCst);
  if pinned {
    HOVER_PREVIEW.store(false, Ordering::SeqCst);
  }
}

fn start_popup_drag(app: &AppHandle) {
  let Some(window) = app.get_webview_window(DAILY_WINDOW_LABEL) else {
    return;
  };
  POPUP_DRAGGING.store(true, Ordering::SeqCst);
  POPUP_IGNORE_BLUR_UNTIL_MS.store(now_ms() + 2000, Ordering::SeqCst);
  if let Err(err) = window.start_dragging() {
    POPUP_DRAGGING.store(false, Ordering::SeqCst);
    log_desktop(&format!("daily popup drag failed: {err}"));
  }
}

fn rect_bounds(rect: &Rect) -> (f64, f64, f64, f64) {
  let (x, y) = match rect.position {
    Position::Physical(position) => (position.x as f64, position.y as f64),
    Position::Logical(position) => (position.x, position.y),
  };
  let (width, height) = match rect.size {
    Size::Physical(size) => (size.width as f64, size.height as f64),
    Size::Logical(size) => (size.width, size.height),
  };
  (x, y, width, height)
}

fn point_in_bounds(x: f64, y: f64, bounds: (f64, f64, f64, f64), pad: f64) -> bool {
  let (left, top, width, height) = bounds;
  x >= left - pad && x <= left + width + pad && y >= top - pad && y <= top + height + pad
}

fn remember_tray_bounds(rect: &Rect) {
  if let Ok(mut bounds) = TRAY_BOUNDS.lock() {
    *bounds = Some(rect_bounds(rect));
  }
}

fn cursor_over_tray(app: &AppHandle) -> bool {
  let Ok(cursor) = app.cursor_position() else {
    return false;
  };
  let Ok(bounds) = TRAY_BOUNDS.lock() else {
    return false;
  };
  bounds
    .map(|value| point_in_bounds(cursor.x, cursor.y, value, HOVER_TRAY_PAD))
    .unwrap_or(false)
}

fn cursor_over_popup(app: &AppHandle) -> bool {
  let Some(window) = app.get_webview_window(DAILY_WINDOW_LABEL) else {
    return false;
  };
  if !window.is_visible().unwrap_or(false) {
    return false;
  }
  let Ok(cursor) = app.cursor_position() else {
    return false;
  };
  let Ok(position) = window.outer_position() else {
    return false;
  };
  let Ok(size) = window.outer_size() else {
    return false;
  };
  point_in_bounds(
    cursor.x,
    cursor.y,
    (
      position.x as f64,
      position.y as f64,
      size.width as f64,
      size.height as f64,
    ),
    HOVER_HIT_PAD,
  )
}

fn popup_is_visible(app: &AppHandle) -> bool {
  app
    .get_webview_window(DAILY_WINDOW_LABEL)
    .and_then(|window| window.is_visible().ok())
    .unwrap_or(false)
}

fn show_daily_popup_from_hover(app: &AppHandle) {
  if popup_is_visible(app) {
    return;
  }
  match ensure_daily_popup(app) {
    Ok(window) => {
      position_daily_popup_window(app, &window);
      if !POPUP_PINNED.load(Ordering::SeqCst) {
        HOVER_PREVIEW.store(true, Ordering::SeqCst);
      }
      POPUP_HAS_BEEN_FOCUSED.store(false, Ordering::SeqCst);
      POPUP_IGNORE_BLUR_UNTIL_MS.store(now_ms() + 1200, Ordering::SeqCst);
      let _ = window.show();
      position_daily_popup_window(app, &window);
      raise_popup_above_tray(&window);
    }
    Err(err) => log_desktop(&format!("daily popup create failed: {err}")),
  }
}

fn spawn_hover_poller(app: AppHandle) {
  if HOVER_POLLER_RUNNING.swap(true, Ordering::SeqCst) {
    return;
  }
  thread::spawn(move || {
    let mut hover_since_ms: Option<u64> = None;
    let mut away_since_ms: Option<u64> = None;
    loop {
      thread::sleep(HOVER_POLL_INTERVAL);
      if POPUP_DRAGGING.load(Ordering::SeqCst) && !left_mouse_down() {
        POPUP_DRAGGING.store(false, Ordering::SeqCst);
      }
      let live_bounds = app
        .tray_by_id(TRAY_ID)
        .and_then(|tray| tray.rect().ok().flatten())
        .map(|rect| rect_bounds(&rect));
      let handle = app.clone();
      let (tx, rx) = std::sync::mpsc::channel();
      if app
        .run_on_main_thread(move || {
          if let Some(bounds) = live_bounds {
            if let Ok(mut stored) = TRAY_BOUNDS.lock() {
              *stored = Some(bounds);
            }
          } else if let Ok(mut stored) = TRAY_BOUNDS.lock() {
            *stored = None;
          }
          let over_tray = live_bounds
            .and_then(|bounds| {
              handle
                .cursor_position()
                .ok()
                .map(|cursor| point_in_bounds(cursor.x, cursor.y, bounds, HOVER_TRAY_PAD))
            })
            .unwrap_or(false);
          let over_popup = cursor_over_popup(&handle);
          let visible = popup_is_visible(&handle);
          if visible {
            if !POPUP_USER_PLACED.load(Ordering::SeqCst) {
              position_daily_popup(&handle);
            } else if let Some(window) = handle.get_webview_window(DAILY_WINDOW_LABEL) {
              raise_popup_above_tray(&window);
            }
          }
          let _ = tx.send((over_tray, over_popup, visible));
        })
        .is_err()
      {
        break;
      }
      let Ok((over_tray, over_popup, visible)) = rx.recv_timeout(Duration::from_millis(500)) else {
        continue;
      };
      if over_tray {
        away_since_ms = None;
        if HOVER_SUPPRESSED.load(Ordering::SeqCst) {
          hover_since_ms = None;
          continue;
        }
        let started = *hover_since_ms.get_or_insert_with(now_ms);
        if !visible && now_ms().saturating_sub(started) >= HOVER_SHOW_DELAY.as_millis() as u64 {
          let handle = app.clone();
          let _ = app.run_on_main_thread(move || {
            if HOVER_SUPPRESSED.load(Ordering::SeqCst) {
              return;
            }
            show_daily_popup_from_hover(&handle);
          });
        }
        continue;
      }
      HOVER_SUPPRESSED.store(false, Ordering::SeqCst);
      hover_since_ms = None;
      if !visible
        || popup_should_stay_open()
        || !HOVER_PREVIEW.load(Ordering::SeqCst)
        || over_popup
      {
        away_since_ms = None;
        continue;
      }
      let started = *away_since_ms.get_or_insert_with(now_ms);
      if now_ms().saturating_sub(started) >= HOVER_HIDE_GRACE_MS {
        let handle = app.clone();
        let _ = app.run_on_main_thread(move || {
          if popup_should_stay_open() || !HOVER_PREVIEW.load(Ordering::SeqCst) {
            return;
          }
          if cursor_over_tray(&handle) || cursor_over_popup(&handle) {
            return;
          }
          hide_daily_popup(&handle);
        });
        away_since_ms = None;
      }
    }
    HOVER_POLLER_RUNNING.store(false, Ordering::SeqCst);
  });
}

fn current_tray_bounds() -> Option<(f64, f64, f64, f64)> {
  TRAY_BOUNDS.lock().ok().and_then(|bounds| *bounds)
}

fn clamp_i32(value: i32, min: i32, max: i32) -> i32 {
  if max < min {
    min
  } else {
    value.clamp(min, max)
  }
}

fn popup_size_physical(window: &WebviewWindow, scale: f64) -> (i32, i32) {
  if let Ok(size) = window.outer_size() {
    if size.width > 0 && size.height > 0 {
      return (size.width as i32, size.height as i32);
    }
  }
  (
    (DAILY_POPUP_WIDTH * scale).round() as i32,
    (DAILY_POPUP_HEIGHT * scale).round() as i32,
  )
}

#[cfg(windows)]
fn raise_popup_above_tray(window: &WebviewWindow) {
  let Ok(hwnd) = window.hwnd() else {
    return;
  };
  #[link(name = "user32")]
  extern "system" {
    fn SetWindowPos(
      hwnd: isize,
      insert_after: isize,
      x: i32,
      y: i32,
      cx: i32,
      cy: i32,
      flags: u32,
    ) -> i32;
  }
  const HWND_TOPMOST: isize = -1;
  const SWP_NOSIZE: u32 = 0x0001;
  const SWP_NOMOVE: u32 = 0x0002;
  const SWP_NOACTIVATE: u32 = 0x0010;
  unsafe {
    SetWindowPos(
      hwnd.0 as isize,
      HWND_TOPMOST,
      0,
      0,
      0,
      0,
      SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    );
  }
}

#[cfg(not(windows))]
fn raise_popup_above_tray(_window: &WebviewWindow) {}

fn fallback_anchor_top(work: PhysRect, taskbars: &[PhysRect]) -> i32 {
  taskbars
    .iter()
    .filter(|bar| bar.bottom > bar.top && bar.top >= work.top)
    .map(|bar| bar.top)
    .min()
    .unwrap_or(work.bottom)
}

fn tray_anchor_y(
  work: PhysRect,
  tray: Option<(f64, f64, f64, f64)>,
  taskbars: &[PhysRect],
  popup_h: i32,
  gap: i32,
) -> i32 {
  let anchor_top = tray
    .and_then(|(_, tray_y, _, tray_h)| {
      if tray_h > 0.0 {
        Some(tray_y.round() as i32)
      } else {
        None
      }
    })
    .unwrap_or_else(|| fallback_anchor_top(work, taskbars));
  anchor_top - popup_h - gap
}

fn place_popup_avoiding_tray(
  work: PhysRect,
  tray: Option<(f64, f64, f64, f64)>,
  chrome: &TrayChrome,
  popup_w: i32,
  popup_h: i32,
  gap: i32,
) -> (i32, i32) {
  let min_x = work.left + gap;
  let min_y = work.top + gap;
  let max_x = work.right - popup_w - gap;

  let tray_cx = tray.map(|(tray_x, _tray_y, tray_w, _tray_h)| {
    tray_x.round() as i32 + (tray_w.round() as i32) / 2
  });
  let mut x = tray_cx
    .map(|cx| cx - popup_w / 2)
    .unwrap_or(work.right - popup_w - gap);
  // 用图标实时矩形计算：水平居中，底边停在图标顶上方。
  let mut y = tray_anchor_y(work, tray, &chrome.taskbars, popup_h, gap);

  x = clamp_i32(x, min_x, max_x);
  if y < min_y {
    y = min_y;
  }

  (x, y)
}

fn popup_position_near_tray(
  monitor: &Monitor,
  tray: Option<(f64, f64, f64, f64)>,
  popup_w: i32,
  popup_h: i32,
) -> (i32, i32) {
  let scale = monitor.scale_factor();
  let gap = ((DAILY_POPUP_MARGIN as f64) * scale).round() as i32;
  let work = monitor.work_area();
  let work_rect = PhysRect {
    left: work.position.x,
    top: work.position.y,
    right: work.position.x + work.size.width as i32,
    bottom: work.position.y + work.size.height as i32,
  };
  place_popup_avoiding_tray(work_rect, tray, &tray_chrome(), popup_w, popup_h, gap)
}

fn position_daily_popup(app: &AppHandle) {
  let Some(window) = app.get_webview_window(DAILY_WINDOW_LABEL) else {
    return;
  };
  position_daily_popup_window(app, &window);
}

fn position_daily_popup_window(app: &AppHandle, window: &WebviewWindow) {
  if POPUP_USER_PLACED.load(Ordering::SeqCst) {
    return;
  }
  let fallback_monitor = window
    .current_monitor()
    .ok()
    .flatten()
    .or_else(|| app.primary_monitor().ok().flatten());
  let tray = current_tray_bounds();
  let monitor = tray
    .and_then(|(x, y, w, h)| {
      app
        .monitor_from_point(x + w / 2.0, y + h / 2.0)
        .ok()
        .flatten()
    })
    .or(fallback_monitor);
  if let Some(monitor) = monitor {
    let (popup_w, popup_h) = popup_size_physical(window, monitor.scale_factor());
    let (x, y) = popup_position_near_tray(&monitor, tray, popup_w, popup_h);
    let already_there = window
      .outer_position()
      .map(|current| current.x == x && current.y == y)
      .unwrap_or(false);
    if !already_there {
      let _ = window.set_position(PhysicalPosition::new(x, y));
    }
  } else {
    let _ = window.set_position(LogicalPosition::new(40.0, 40.0));
  }
  raise_popup_above_tray(window);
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
    .zoom_hotkeys_enabled(true)
    .visible(false)
    .focused(false)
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
  HOVER_PREVIEW.store(false, Ordering::SeqCst);
  match ensure_daily_popup(app) {
    Ok(window) => {
      position_daily_popup_window(app, &window);
      POPUP_HAS_BEEN_FOCUSED.store(false, Ordering::SeqCst);
      POPUP_IGNORE_BLUR_UNTIL_MS.store(now_ms() + 1200, Ordering::SeqCst);
      let _ = window.show();
      position_daily_popup_window(app, &window);
      raise_popup_above_tray(&window);
      let _ = window.set_focus();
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
  let tray = TrayIconBuilder::with_id(TRAY_ID)
    .icon(icon)
    .menu(&menu)
    .show_menu_on_left_click(false)
    .tooltip("悬停查看今日趋势")
    .on_menu_event(|app, event| match event.id.as_ref() {
      "tray-show" => show_main_window(app),
      "tray-trending" => show_daily_popup(app),
      "tray-quit" => app.exit(0),
      _ => {}
    })
    .on_tray_icon_event(|_tray, event| match event {
      TrayIconEvent::Enter { rect, .. }
      | TrayIconEvent::Move { rect, .. }
      | TrayIconEvent::Leave { rect, .. } => {
        remember_tray_bounds(&rect);
      }
      TrayIconEvent::Click {
        button: MouseButton::Left,
        button_state: MouseButtonState::Up,
        ..
      } => {
        suppress_hover_until_leave();
        if HOVER_PREVIEW.load(Ordering::SeqCst) && !POPUP_PINNED.load(Ordering::SeqCst) {
          hide_daily_popup(_tray.app_handle());
        }
        show_main_window(_tray.app_handle());
      }
      TrayIconEvent::Click {
        button: MouseButton::Right,
        button_state: MouseButtonState::Down,
        ..
      } => {
        suppress_hover_until_leave();
        if HOVER_PREVIEW.load(Ordering::SeqCst) && !POPUP_PINNED.load(Ordering::SeqCst) {
          hide_daily_popup(_tray.app_handle());
        }
      }
      _ => {}
    })
    .build(app)
    .map_err(|e| e.to_string())?;
  app.manage(TrayKeepAlive(tray));
  if let Err(err) = ensure_daily_popup(app.handle()) {
    log_desktop(&format!("daily popup precreate failed: {err}"));
  }
  spawn_hover_poller(app.handle().clone());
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
        set_popup_pinned(false);
        hide_daily_popup(app);
        return false;
      }
      DAILY_POPUP_PIN_PATH => {
        set_popup_pinned(true);
        return false;
      }
      DAILY_POPUP_UNPIN_PATH => {
        set_popup_pinned(false);
        return false;
      }
      DAILY_POPUP_DRAG_PATH => {
        start_popup_drag(app);
        return false;
      }
      CLOSE_TRAY_PATH => {
        finish_close_prompt();
        hide_main_to_tray(app);
        return false;
      }
      CLOSE_QUIT_PATH => {
        finish_close_prompt();
        app.exit(0);
        return false;
      }
      CLOSE_CANCEL_PATH => {
        finish_close_prompt();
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

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn sits_on_tray_centered_on_icon() {
    let work = PhysRect {
      left: 0,
      top: 0,
      right: 1920,
      bottom: 1140,
    };
    let chrome = TrayChrome {
      taskbars: vec![PhysRect {
        left: 0,
        top: 1140,
        right: 1920,
        bottom: 1200,
      }],
      overflows: vec![],
    };
    let tray = Some((1800.0, 1152.0, 24.0, 24.0));
    let (x, y) = place_popup_avoiding_tray(work, tray, &chrome, 380, 520, 12);
    let icon_cx = 1800 + 12;
    assert!(icon_cx >= x && icon_cx <= x + 380);
    assert_eq!(x, 1920 - 380 - 12);
    assert_eq!(y, 1152 - 520 - 12);
    assert_eq!(y + 520 + 12, 1152);
  }

  #[test]
  fn floats_on_tray_even_when_overflow_is_open() {
    let work = PhysRect {
      left: 0,
      top: 0,
      right: 1920,
      bottom: 1140,
    };
    let chrome = TrayChrome {
      taskbars: vec![PhysRect {
        left: 0,
        top: 1140,
        right: 1920,
        bottom: 1200,
      }],
      overflows: vec![PhysRect {
        left: 1500,
        top: 860,
        right: 1900,
        bottom: 1130,
      }],
    };
    let tray = Some((1860.0, 1100.0, 24.0, 24.0));
    let (x, y) = place_popup_avoiding_tray(work, tray, &chrome, 380, 520, 12);
    let icon_cx = 1860 + 12;
    assert!(icon_cx >= x && icon_cx <= x + 380);
    assert_eq!(y, 1100 - 520 - 12);
    assert_eq!(y + 520 + 12, 1100);
  }

  #[test]
  fn keeps_popup_above_bottom_taskbar() {
    let work = PhysRect {
      left: 0,
      top: 0,
      right: 1920,
      bottom: 1140,
    };
    let chrome = TrayChrome {
      taskbars: vec![PhysRect {
        left: 0,
        top: 1140,
        right: 1920,
        bottom: 1200,
      }],
      overflows: vec![],
    };
    let tray = Some((1800.0, 1152.0, 24.0, 24.0));
    let (_x, y) = place_popup_avoiding_tray(work, tray, &chrome, 380, 520, 12);
    assert_eq!(y, 1152 - 520 - 12);
    assert_eq!(y + 520 + 12, 1152);
  }

  #[test]
  fn stays_above_icon_when_work_area_reaches_screen_bottom() {
    let work = PhysRect {
      left: 0,
      top: 0,
      right: 1920,
      bottom: 1200,
    };
    let chrome = TrayChrome {
      taskbars: vec![],
      overflows: vec![],
    };
    let tray = Some((1800.0, 1152.0, 24.0, 24.0));
    let (_x, y) = place_popup_avoiding_tray(work, tray, &chrome, 380, 520, 12);
    assert_eq!(y, 1152 - 520 - 12);
    assert_eq!(y + 520 + 12, 1152);
  }

  #[test]
  fn falls_back_to_taskbar_when_icon_rect_missing() {
    let work = PhysRect {
      left: 0,
      top: 0,
      right: 1280,
      bottom: 760,
    };
    let chrome = TrayChrome {
      taskbars: vec![PhysRect {
        left: 0,
        top: 760,
        right: 1280,
        bottom: 800,
      }],
      overflows: vec![],
    };
    let (_x, y) = place_popup_avoiding_tray(work, None, &chrome, 380, 520, 12);
    assert_eq!(y, 760 - 520 - 12);
  }
}

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use rfd::{MessageButtons, MessageDialog, MessageDialogResult, MessageLevel};
use tauri::{AppHandle, Manager};
use tauri_plugin_updater::UpdaterExt;

use crate::{app_data_root, append_startup_log, kill_sidecar};

/// 前端导航到该路径即触发手动检查更新（由 on_navigation 拦截，不依赖远程页面的 Tauri IPC）。
pub const CHECK_UPDATE_PATH: &str = "/__desktop/check-update";

const STARTUP_CHECK_DELAY: Duration = Duration::from_secs(5);
const WINDOW_TITLE: &str = "Project Pilot";

static CHECKING: AtomicBool = AtomicBool::new(false);

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum CheckMode {
  /// 启动后静默检查：无更新或出错只写日志。
  Startup,
  /// 用户点击「检查更新」：无论结果都弹窗告知。
  Manual,
}

fn log(message: &str) {
  append_startup_log(&app_data_root().join("logs"), &format!("updater: {message}"));
}

async fn show_dialog(
  level: MessageLevel,
  description: String,
  buttons: MessageButtons,
) -> MessageDialogResult {
  tauri::async_runtime::spawn_blocking(move || {
    MessageDialog::new()
      .set_title(WINDOW_TITLE)
      .set_description(description)
      .set_level(level)
      .set_buttons(buttons)
      .show()
  })
  .await
  .unwrap_or(MessageDialogResult::Cancel)
}

async fn notify(level: MessageLevel, description: String) {
  show_dialog(level, description, MessageButtons::Ok).await;
}

pub fn spawn_check(app: AppHandle, mode: CheckMode) {
  if cfg!(debug_assertions) {
    if mode == CheckMode::Manual {
      tauri::async_runtime::spawn(notify(
        MessageLevel::Info,
        "开发模式（tauri dev）不支持在线更新，请使用安装包版本验证。".to_string(),
      ));
    }
    return;
  }

  if CHECKING.swap(true, Ordering::SeqCst) {
    if mode == CheckMode::Manual {
      tauri::async_runtime::spawn(notify(
        MessageLevel::Info,
        "正在检查或下载更新，请稍候。".to_string(),
      ));
    }
    return;
  }

  tauri::async_runtime::spawn(async move {
    if mode == CheckMode::Startup {
      let _ = tauri::async_runtime::spawn_blocking(|| std::thread::sleep(STARTUP_CHECK_DELAY)).await;
    }
    if let Err(err) = check_and_install(&app, mode).await {
      log(&format!("failed: {err}"));
      if mode == CheckMode::Manual {
        notify(MessageLevel::Error, format!("检查更新失败：\n{err}")).await;
      }
    }
    if let Some(window) = app.get_webview_window("main") {
      let _ = window.set_title(WINDOW_TITLE);
    }
    CHECKING.store(false, Ordering::SeqCst);
  });
}

async fn check_and_install(app: &AppHandle, mode: CheckMode) -> Result<(), String> {
  let current_version = app.package_info().version.to_string();
  log(&format!("checking (current v{current_version})"));

  let update = app
    .updater()
    .map_err(|e| e.to_string())?
    .check()
    .await
    .map_err(|e| e.to_string())?;

  let Some(update) = update else {
    log("already up to date");
    if mode == CheckMode::Manual {
      notify(
        MessageLevel::Info,
        format!("当前已是最新版本 v{current_version}。"),
      )
      .await;
    }
    return Ok(());
  };

  log(&format!("found v{}", update.version));
  let notes = update
    .body
    .as_deref()
    .map(str::trim)
    .filter(|s| !s.is_empty())
    .map(|s| format!("\n\n更新内容：\n{s}"))
    .unwrap_or_default();
  let prompt = format!(
    "发现新版本 v{}（当前 v{current_version}）。{notes}\n\n是否立即下载并安装？安装时应用会自动关闭，完成后重新启动。",
    update.version
  );
  let answer = show_dialog(MessageLevel::Info, prompt, MessageButtons::YesNo).await;
  if answer != MessageDialogResult::Yes {
    log("user postponed update");
    return Ok(());
  }

  if let Err(err) = download_and_install(app, update).await {
    log(&format!("install failed: {err}"));
    notify(MessageLevel::Error, format!("更新失败：\n{err}")).await;
  }
  Ok(())
}

async fn download_and_install(
  app: &AppHandle,
  update: tauri_plugin_updater::Update,
) -> Result<(), String> {
  let window = app.get_webview_window("main");
  let mut downloaded: u64 = 0;
  let mut last_percent: Option<u64> = None;
  let bytes = update
    .download(
      |chunk_len, content_len| {
        downloaded += chunk_len as u64;
        let Some(window) = window.as_ref() else { return };
        match content_len {
          Some(total) if total > 0 => {
            let percent = (downloaded * 100 / total).min(100);
            if last_percent != Some(percent) {
              last_percent = Some(percent);
              let _ = window.set_title(&format!("{WINDOW_TITLE} — 正在下载更新 {percent}%"));
            }
          }
          _ => {
            let mb = downloaded / (1024 * 1024);
            let _ = window.set_title(&format!("{WINDOW_TITLE} — 正在下载更新 {mb} MB"));
          }
        }
      },
      || log("download finished"),
    )
    .await
    .map_err(|e| e.to_string())?;

  // 安装器需要覆盖 sidecar 可执行文件，必须先结束它。
  kill_sidecar(app);
  log(&format!("installing v{}", update.version));
  update
    .install(bytes)
    .map_err(|e| format!("{e}\n\n后台服务已停止，请关闭并重新打开 Project Pilot。"))?;
  app.restart();
}

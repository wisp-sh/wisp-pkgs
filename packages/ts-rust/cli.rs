//! WASIp1 launcher for ts_goport. It retains the upstream compiler and filesystem.
//! The caller explicitly chooses its virtual project cwd with TS_RUST_CWD.
use std::rc::Rc;
use std::sync::Arc;
use ts_goport::execute::execute_tsc::{GoTsc, command_line};
use ts_goport::execute::tsc::{System, new_os_system};
use ts_goport::frontend::vfs::{self, Fs, OsOverride, install_os_override};
use ts_goport::gostd::context;
thread_local! { static ORIGINAL_FS: Rc<dyn Fs> = vfs::osvfs_fs(); }
fn main() {
    ORIGINAL_FS.with(|_| {});
    let cwd = std::env::var("TS_RUST_CWD").unwrap_or_else(|_| "/workspace".into());
    if !cwd.starts_with('/') || cwd.contains('\0') { eprintln!("TS_RUST_CWD must be an absolute guest path"); std::process::exit(1); }
    install_os_override(OsOverride { fs: Arc::new(|| ORIGINAL_FS.with(Rc::clone)), current_directory: cwd });
    ts_goport::execute::tsc::stdio::init();
    let sys: Rc<dyn System> = match new_os_system() { Ok(s) => Rc::new(s), Err(code) => std::process::exit(code.code()) };
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    let code = command_line(&context::background(), sys.clone(), &args, &GoTsc).status.code();
    let _ = sys.writer().borrow_mut().flush();
    std::process::exit(code);
}

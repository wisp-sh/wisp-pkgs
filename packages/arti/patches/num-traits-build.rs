// WASI build-script port for num-traits 0.2.19.
// The upstream script asks autocfg to compile this same expression. WASIp1
// cannot spawn rustc, so check it while compiling this Wasm build script.
// This patch is scoped to the pinned Rust 1.99.1 compiler package.
fn main() {
    let _ = 1f64.total_cmp(&2f64);
    println!("cargo:rustc-cfg=has_total_cmp");
    println!("cargo:rerun-if-changed=build.rs");
}

// Wisp packaging adapter for num-traits 0.2.19 and the pinned Rust 1.99.1.
// The guest cannot spawn rustc. evidence/total-cmp-probe.json records an
// actual Wasm-compiled and executed probe of the sole upstream expression.
fn main() {
    println!("cargo:rustc-check-cfg=cfg(has_total_cmp)");
    println!("cargo:rustc-cfg=has_total_cmp");
    println!("cargo:rerun-if-changed=build.rs");
}

# Python compiler extension evidence

This extension adds a separate string-capable runtime and pure-Python package source loader. The existing compile.py, runtime/app.py, wit/runtime.wit, packager, lock, and accepted integer template remain unchanged.

The new files and their exact source patches are retained here. manifest.json hashes them. bootstrap_strings.py verifies the installed componentize-py native module against its pinned wheel before generating the reusable template. It takes no application source. Its native optimization and linking tools are bootstrap-only and recorded in the template manifest. The installed wac used here has its own explicit SHA-256 pin; the older integer runtime lock is preserved.

compile_strings.py serializes source files without importing or compiling them on the host. The existing WASI source-provider packager replaces the template payload. The final guest CPython compiles the wrapper and each imported upstream module through a source-map importer. All receipt source hashes and the packed payload hash are retained. Direct Wasmtime and same-instance Component tests exercise string WIT, real imports, upstream rendering, all eleven declared extensions, Unicode, errors, and repeated calls. The npm consumer is prepared, but Wisp host admission currently blocks npm/Rust packaging for WASI 0.2.9.

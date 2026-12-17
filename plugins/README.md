# WASM Plugins

Sandboxed WebAssembly tool plugins for agent execution.

Each plugin is a `.wasm` component with a `plugin.toml` manifest declaring its
permissions (network hosts, filesystem access, state). The Rust gateway loads
and executes them in Wasmtime with deny-by-default sandboxing.

Will be populated in Phase 12.

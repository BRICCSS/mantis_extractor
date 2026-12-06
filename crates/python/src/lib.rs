//! Python bindings for Speed Metal Oxide, built by maturin into
//! `speed_metal_oxide._core`. Keep this layer thin: matching logic belongs
//! in the core crate.

use pyo3::prelude::*;

/// The `speed_metal_oxide._core` extension module.
#[pymodule]
mod _core {
    use pyo3::prelude::*;

    /// Return the version of the Rust core library.
    #[pyfunction]
    fn version() -> &'static str {
        speed_metal_oxide::VERSION
    }
}

//! Process memory, read without extra crates: the Windows process status API through a
//! hand-written declaration, or `/proc/self/status` on Linux.

/// Memory of this process, in bytes.
#[derive(Clone, Copy, Debug, Default)]
pub struct Memory {
    /// Resident (working set) bytes now.
    pub resident: u64,
    /// Peak resident bytes over the life of the process.
    pub peak_resident: u64,
    /// Private committed bytes (heap; not file-backed).
    pub private: u64,
}

#[cfg(windows)]
#[allow(unsafe_code)]
pub fn memory() -> Memory {
    use std::ffi::c_void;

    /// `PROCESS_MEMORY_COUNTERS_EX` from psapi.h.
    #[repr(C)]
    #[derive(Default)]
    struct Counters {
        cb: u32,
        page_fault_count: u32,
        peak_working_set_size: usize,
        working_set_size: usize,
        quota_peak_paged_pool_usage: usize,
        quota_paged_pool_usage: usize,
        quota_peak_non_paged_pool_usage: usize,
        quota_non_paged_pool_usage: usize,
        pagefile_usage: usize,
        peak_pagefile_usage: usize,
        private_usage: usize,
    }

    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn GetCurrentProcess() -> *mut c_void;
        fn K32GetProcessMemoryInfo(process: *mut c_void, counters: *mut Counters, cb: u32) -> i32;
    }

    let mut c = Counters {
        cb: size_of::<Counters>() as u32,
        ..Default::default()
    };
    // SAFETY: the pseudo-handle needs no closing and the buffer has the declared size.
    let ok = unsafe { K32GetProcessMemoryInfo(GetCurrentProcess(), &raw mut c, c.cb) };
    if ok == 0 {
        return Memory::default();
    }
    Memory {
        resident: c.working_set_size as u64,
        peak_resident: c.peak_working_set_size as u64,
        private: c.private_usage as u64,
    }
}

#[cfg(not(windows))]
pub fn memory() -> Memory {
    let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let field = |name: &str| {
        status
            .lines()
            .find_map(|line| line.strip_prefix(name))
            .and_then(|rest| {
                rest.trim()
                    .trim_end_matches("kB")
                    .trim()
                    .parse::<u64>()
                    .ok()
            })
            .map_or(0, |kb| kb * 1024)
    };
    Memory {
        resident: field("VmRSS:"),
        peak_resident: field("VmHWM:"),
        private: field("RssAnon:"),
    }
}

pub fn mib(bytes: u64) -> f64 {
    bytes as f64 / 1_048_576.0
}

/// Signed difference in MiB.
pub fn delta(after: u64, before: u64) -> f64 {
    (after as f64 - before as f64) / 1_048_576.0
}

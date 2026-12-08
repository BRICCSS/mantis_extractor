//! Process memory measurements. Windows uses the process status API; Linux reads /proc.

use serde::Serialize;

#[derive(Clone, Copy, Debug, Default, Serialize)]
pub struct Memory {
    /// Resident (working set) bytes now.
    pub resident: u64,
    /// Peak resident bytes over the life of the process.
    pub peak_resident: u64,
    /// Private committed bytes (heap and other memory not backed by a file).
    pub private: u64,
}

#[derive(Clone, Copy, Debug, Default, Serialize)]
pub struct Sharing {
    /// Resident pages that can be shared (file-backed or shared sections), in bytes.
    pub shareable: u64,
    /// Resident pages currently mapped by more than one process, in bytes.
    pub shared_with_others: u64,
}

#[cfg(windows)]
mod imp {
    use super::{Memory, Sharing};
    use windows_sys::Win32::System::ProcessStatus::{
        K32GetProcessMemoryInfo, K32QueryWorkingSet, PROCESS_MEMORY_COUNTERS,
        PROCESS_MEMORY_COUNTERS_EX,
    };
    use windows_sys::Win32::System::Threading::GetCurrentProcess;

    pub fn memory() -> Memory {
        let mut c = PROCESS_MEMORY_COUNTERS_EX {
            cb: size_of::<PROCESS_MEMORY_COUNTERS_EX>() as u32,
            ..Default::default()
        };
        // SAFETY: the buffer is a correctly sized PROCESS_MEMORY_COUNTERS_EX.
        let ok = unsafe {
            K32GetProcessMemoryInfo(
                GetCurrentProcess(),
                (&raw mut c).cast::<PROCESS_MEMORY_COUNTERS>(),
                c.cb,
            )
        };
        if ok == 0 {
            return Memory::default();
        }
        Memory {
            resident: c.WorkingSetSize as u64,
            peak_resident: c.PeakWorkingSetSize as u64,
            private: c.PrivateUsage as u64,
        }
    }

    pub fn sharing() -> Sharing {
        const PAGE: u64 = 4096;
        let mut entries = 1 << 16;
        loop {
            // Layout: NumberOfEntries (usize) followed by one usize per resident page.
            let mut buf = vec![0usize; entries + 1];
            let bytes = (buf.len() * size_of::<usize>()) as u32;
            // SAFETY: the buffer is writable and its size is passed.
            let ok =
                unsafe { K32QueryWorkingSet(GetCurrentProcess(), buf.as_mut_ptr().cast(), bytes) };
            let n = buf[0];
            if ok == 0 || n > entries {
                if n <= entries {
                    return Sharing::default();
                }
                entries = n + 4096;
                continue;
            }
            let mut s = Sharing::default();
            for &flags in &buf[1..=n] {
                let share_count = (flags >> 5) & 0x7;
                let shared = (flags >> 8) & 1 == 1;
                if shared {
                    s.shareable += PAGE;
                    if share_count > 1 {
                        s.shared_with_others += PAGE;
                    }
                }
            }
            return s;
        }
    }
}

#[cfg(target_os = "linux")]
mod imp {
    use super::{Memory, Sharing};

    fn status_kib(key: &str) -> u64 {
        std::fs::read_to_string("/proc/self/status")
            .ok()
            .and_then(|s| {
                s.lines()
                    .find(|l| l.starts_with(key))
                    .and_then(|l| l.split_whitespace().nth(1)?.parse().ok())
            })
            .unwrap_or(0)
    }

    pub fn memory() -> Memory {
        Memory {
            resident: status_kib("VmRSS:") * 1024,
            peak_resident: status_kib("VmHWM:") * 1024,
            private: (status_kib("RssAnon:")) * 1024,
        }
    }

    pub fn sharing() -> Sharing {
        Sharing {
            shareable: status_kib("RssFile:") * 1024,
            shared_with_others: 0,
        }
    }
}

#[cfg(not(any(windows, target_os = "linux")))]
mod imp {
    use super::{Memory, Sharing};
    pub fn memory() -> Memory {
        Memory::default()
    }
    pub fn sharing() -> Sharing {
        Sharing::default()
    }
}

pub use imp::{memory, sharing};

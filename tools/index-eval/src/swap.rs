//! Rebuild-and-swap behavior: what happens to files that are open (and, for the mapped formats,
//! memory-mapped) when a rebuild tries to replace them (R2.11). Uses `std::fs` calls, which is
//! what the library would use.

use std::path::Path;

use serde_json::{Value, json};

use crate::formats::{Format, Opened};
use crate::robust::{Expected, expected_for, results, small_model};
use crate::{Args, with_view};

fn io(r: std::io::Result<()>) -> String {
    match r {
        Ok(()) => "ok".into(),
        Err(e) => match e.raw_os_error() {
            Some(code) => format!("error: {:?} (OS error {code})", e.kind()),
            None => format!("error: {:?}", e.kind()),
        },
    }
}

/// Which version an open index serves: "v1", "v2", "other" or the error.
fn serves(opened: &Opened, v1: &Expected, v2: &Expected) -> String {
    match with_view!(opened, v => results(v, &v1.queries)) {
        Ok(r) if r.results == v1.results => "v1".into(),
        Ok(r) if r.results == v2.results => "v2".into(),
        Ok(_) => "other".into(),
        Err(e) => format!("error ({e})"),
    }
}

/// `MoveFileExW` with `MOVEFILE_REPLACE_EXISTING`, without POSIX rename semantics.
#[cfg(windows)]
fn legacy_replace(from: &Path, to: &Path) -> std::io::Result<()> {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::Storage::FileSystem::{MOVEFILE_REPLACE_EXISTING, MoveFileExW};
    let wide = |p: &Path| -> Vec<u16> { p.as_os_str().encode_wide().chain([0]).collect() };
    let (f, t) = (wide(from), wide(to));
    // SAFETY: both paths are NUL-terminated UTF-16 buffers that outlive the call.
    if unsafe { MoveFileExW(f.as_ptr(), t.as_ptr(), MOVEFILE_REPLACE_EXISTING) } == 0 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(())
}

fn open_serves(format: Format, path: &Path, v1: &Expected, v2: &Expected) -> String {
    match format.open(path, true) {
        Ok(o) => serves(&o, v1, v2),
        Err(e) => format!("open failed ({e})"),
    }
}

fn scenario(format: Format, dir: &Path, v1: &Expected, v2: &Expected) -> Result<Value, String> {
    let ext = format.extension();
    let a = small_model(3, 2000);
    let b = small_model(4, 2000);
    let write = |model: &crate::model::Model, name: &str| {
        let p = dir.join(format!("{name}.{ext}"));
        let _ = std::fs::remove_file(&p);
        format
            .write(model, &p)
            .map(|()| p)
            .map_err(|e| e.to_string())
    };
    let mut steps = Vec::new();
    let mut step = |name: &str, result: String| steps.push(json!({"step": name, "result": result}));

    // 1. Rename the new file over the open one.
    let live = write(&a, "live")?;
    let new = write(&b, "new")?;
    let reader = format.open(&live, true).map_err(|e| e.to_string())?;
    step(
        "1. rename new file over the open file",
        io(std::fs::rename(&new, &live)),
    );
    step("1. open reader then serves", serves(&reader, v1, v2));
    step(
        "1. fresh open of the path serves",
        open_serves(format, &live, v1, v2),
    );
    drop(reader);

    // 1L. The same with the legacy Win32 call (what Python's os.replace and many tools use).
    #[cfg(windows)]
    {
        let live = write(&a, "live-legacy")?;
        let new = write(&b, "new-legacy")?;
        let reader = format.open(&live, true).map_err(|e| e.to_string())?;
        step(
            "1L. legacy MoveFileExW(REPLACE_EXISTING) over the open file",
            io(legacy_replace(&new, &live)),
        );
        step("1L. open reader then serves", serves(&reader, v1, v2));
        step(
            "1L. fresh open of the path serves",
            open_serves(format, &live, v1, v2),
        );
        drop(reader);
        step(
            "1L. legacy replace after the reader closes",
            io(legacy_replace(&new, &live)),
        );
    }

    // 1b. Move the open file aside, then move the new file in.
    let live = write(&a, "live2")?;
    let new = write(&b, "new2")?;
    let aside = dir.join(format!("live2-old.{ext}"));
    let _ = std::fs::remove_file(&aside);
    let reader = format.open(&live, true).map_err(|e| e.to_string())?;
    step(
        "2. move the open file aside",
        io(std::fs::rename(&live, &aside)),
    );
    step(
        "2. move the new file into place",
        io(std::fs::rename(&new, &live)),
    );
    step("2. open reader then serves", serves(&reader, v1, v2));
    step(
        "2. fresh open of the path serves",
        open_serves(format, &live, v1, v2),
    );
    step(
        "2. delete the old file while still open",
        io(std::fs::remove_file(&aside)),
    );
    drop(reader);
    if aside.exists() {
        step(
            "2. delete the old file after closing",
            io(std::fs::remove_file(&aside)),
        );
    }

    // 1c. Delete the open file outright.
    let live = write(&a, "live3")?;
    let reader = format.open(&live, true).map_err(|e| e.to_string())?;
    step("3. delete the open file", io(std::fs::remove_file(&live)));
    step("3. open reader then serves", serves(&reader, v1, v2));
    drop(reader);

    // 2. Write to a new path and switch readers.
    let old = write(&a, "gen1")?;
    let next = write(&b, "gen2")?;
    let reader = format.open(&old, true).map_err(|e| e.to_string())?;
    let reader2 = format.open(&next, true).map_err(|e| e.to_string())?;
    step(
        "4. new reader on the new path serves",
        serves(&reader2, v1, v2),
    );
    step("4. old reader still serves", serves(&reader, v1, v2));
    step(
        "4. delete the old file while the old reader is open",
        io(std::fs::remove_file(&old)),
    );
    drop(reader);
    if old.exists() {
        step(
            "4. delete the old file after the old reader closes",
            io(std::fs::remove_file(&old)),
        );
    }
    drop(reader2);

    // 3. Versioned file names plus a small pointer file that is never kept open.
    let pointer = dir.join(format!("current-{ext}.txt"));
    let v1_path = write(&a, "v1")?;
    std::fs::write(
        &pointer,
        v1_path.file_name().unwrap().to_string_lossy().as_bytes(),
    )
    .map_err(|e| e.to_string())?;
    let resolve = || -> Result<std::path::PathBuf, String> {
        let name = std::fs::read_to_string(&pointer).map_err(|e| e.to_string())?;
        Ok(dir.join(name.trim()))
    };
    let reader = format.open(&resolve()?, true).map_err(|e| e.to_string())?;
    let v2_path = write(&b, "v2")?;
    let tmp = dir.join(format!("current-{ext}.tmp"));
    std::fs::write(
        &tmp,
        v2_path.file_name().unwrap().to_string_lossy().as_bytes(),
    )
    .map_err(|e| e.to_string())?;
    step(
        "5. replace the pointer file by rename",
        io(std::fs::rename(&tmp, &pointer)),
    );
    step(
        "5. open through the pointer serves",
        open_serves(format, &resolve()?, v1, v2),
    );
    step("5. old reader still serves", serves(&reader, v1, v2));
    step(
        "5. delete v1 while the old reader is open",
        io(std::fs::remove_file(&v1_path)),
    );
    drop(reader);
    if v1_path.exists() {
        step(
            "5. delete v1 after the old reader closes",
            io(std::fs::remove_file(&v1_path)),
        );
    }
    Ok(Value::Array(steps))
}

pub fn run(args: &Args) -> Result<Value, String> {
    let dir = args.path("--work")?.join("swap");
    let out = args.path("--out")?;
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let a = small_model(3, 2000);
    let b = small_model(4, 2000);
    let v1 = expected_for(&a, 3);
    // v2 = the same queries answered by model b.
    let v2 = results(&b, &v1.queries).map_err(|e| e.to_string())?;
    if v1.results == v2.results {
        return Err("the two versions answer the queries identically".into());
    }
    let mut result = serde_json::Map::new();
    for format in Format::ALL {
        eprintln!("[swap] {}", format.name());
        let r = scenario(format, &dir, &v1, &v2).unwrap_or_else(|e| json!({"error": e}));
        result.insert(format.name().into(), r);
    }
    let os = format!("{} {}", std::env::consts::OS, std::env::consts::ARCH);
    let mut md = format!(
        "# Rebuild and swap while an index is open ({os})\n\nEach format: a reader opens version 1, then a rebuild tries to put version 2 in place. \"serves v1/v2\" means the 60 check queries returned exactly that version's answers. File operations are `std::fs::rename` and `std::fs::remove_file`.\n\n"
    );
    for format in Format::ALL {
        md.push_str(&format!(
            "## {}\n\n| Step | Result |\n|---|---|\n",
            format.name()
        ));
        for s in result[format.name()].as_array().into_iter().flatten() {
            md.push_str(&format!(
                "| {} | {} |\n",
                s["step"].as_str().unwrap_or(""),
                s["result"].as_str().unwrap_or("")
            ));
        }
        md.push('\n');
    }
    std::fs::create_dir_all(&out).map_err(|e| e.to_string())?;
    std::fs::write(
        out.join("swap.json"),
        serde_json::to_string_pretty(&result).expect("json"),
    )
    .map_err(|e| e.to_string())?;
    std::fs::write(out.join("swap.md"), md).map_err(|e| e.to_string())?;
    Ok(json!({"written": out.join("swap.md").display().to_string()}))
}

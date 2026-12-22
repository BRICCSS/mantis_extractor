//! Files: memory mapping, the pointer file, building with a swap, validation and info.
//!
//! # Pointer file
//!
//! A small UTF-8 text file at the path the user gives:
//!
//! ```text
//! mantis-extractor index pointer 1
//! data umls.mantis.0188d1c2a3b4c5d6.mantisdata
//! size 123456789
//! crc32 1a2b3c4d
//! ```
//!
//! `data` names the data file: a bare file name in the pointer's folder, or an absolute path.
//! `size` (bytes) and `crc32` (the body CRC from the data file's header, hexadecimal) are the
//! record of the last full check. They are written together after a full validation, by a build
//! or by [`validate_index`](super::validate_index). An open whose record matches the data file
//! trusts it: cheap header checks only, with every read still bounds-checked. Without a matching
//! record, every open runs the full check.
//!
//! # Data files
//!
//! A build writes `<pointer file name>.<build ID>.mantisdata` beside the pointer. The build ID is 16
//! lowercase hexadecimal digits from the system clock in nanoseconds, so IDs sort by build time.
//! Files are created with `create_new`, so an existing file is never written over.

use std::ffi::OsStr;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
use std::ops::Deref;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use memmap2::Mmap;

use super::layout::{FIXED_HEADER, Index, MAGIC, MAX_HEADER, Parts, Problem, decode_header};
use super::layout::{READABLE_FORMATS, built_by, check_format, write_index};
use super::{IndexError, IndexInfo, IndexOptions};
use crate::{ConceptStore, VERSION};

const POINTER_MAGIC: &str = "mantis-extractor index pointer 1";
const MAX_POINTER: usize = 4096;
const DATA_SUFFIX: &str = ".mantisdata";
const TEMP_SUFFIX: &str = ".tmp";
const BUILD_ID_LEN: usize = 16;

/// Index bytes: built in memory or mapped from a file.
pub(crate) enum Bytes {
    Owned(Vec<u8>),
    Mapped(Mmap),
}

impl Deref for Bytes {
    type Target = [u8];

    fn deref(&self) -> &[u8] {
        match self {
            Self::Owned(bytes) => bytes,
            Self::Mapped(map) => map,
        }
    }
}

/// Map a whole data file read-only. This is the only `unsafe` code in the crate.
#[allow(unsafe_code)]
fn map_file(file: &File) -> io::Result<Mmap> {
    // SAFETY: `Mmap::map` is unsafe because the mapped bytes would change under us if the file
    // were modified or truncated while mapped, which is undefined behavior. This library never
    // modifies an index data file in place: indexes are rebuilt, not updated (R2.9), and every
    // build writes a new data file with `create_new` and then replaces a separate pointer file
    // with a rename (R2.11). A data file that another program modifies or truncates while it is
    // mapped is undefined behavior; the public documentation of `Matcher::open` says so. The
    // mapped bytes are otherwise treated as untrusted: every read is bounds-checked.
    unsafe { Mmap::map(file) }
}

// ---------------------------------------------------------------------------------------------
// Errors.

fn problem(path: &Path, problem: Problem) -> IndexError {
    match problem {
        Problem::Damaged(what) => IndexError::Damaged {
            path: path.to_owned(),
            what,
        },
        Problem::Format(found) => IndexError::Format {
            path: path.to_owned(),
            found,
            readable: READABLE_FORMATS,
            built_by: None,
        },
    }
}

/// [`problem`] for a problem found in the bytes `file`. A format error then gets the library
/// version the file records, when its format's layout is known.
fn problem_in(path: &Path, file: &[u8], found: Problem) -> IndexError {
    match problem(path, found) {
        IndexError::Format {
            path,
            found,
            readable,
            ..
        } => IndexError::Format {
            built_by: built_by(file, found).map(printable_version),
            path,
            found,
            readable,
        },
        other => other,
    }
}

/// Show a recorded version only if it looks like one, so a damaged or crafted header can't put
/// arbitrary text into an error message.
fn printable_version(found: String) -> String {
    let plain = !found.is_empty()
        && found.len() <= 64
        && found
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '-' | '+'));
    if plain { found } else { "unknown".into() }
}

/// Whether a failed rename most likely means another program has the file open, or that the
/// user may not replace it. Windows: 5 is ERROR_ACCESS_DENIED, 32 ERROR_SHARING_VIOLATION and
/// 1224 ERROR_USER_MAPPED_FILE.
fn likely_in_use(error: &io::Error) -> bool {
    error.kind() == io::ErrorKind::PermissionDenied
        || (cfg!(windows) && matches!(error.raw_os_error(), Some(5 | 32 | 1224)))
}

/// Explain a failed pointer replacement. The message names the file and the likely cause.
pub(crate) fn swap_error(path: &Path, error: &io::Error) -> IndexError {
    let cause = if likely_in_use(error) {
        "another program may have it open, or you may not have permission"
    } else if error.kind() == io::ErrorKind::NotFound {
        "the folder or the new pointer file was removed during the build"
    } else {
        "the file system refused to replace it; check that the folder is writable"
    };
    IndexError::Swap {
        path: path.to_owned(),
        cause,
        kind: error.kind(),
    }
}

// ---------------------------------------------------------------------------------------------
// Pointer files.

/// The record of the last full check of a data file.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Record {
    size: u64,
    crc: u32,
}

impl Record {
    fn of(index: &Index) -> Self {
        Self {
            size: u64::try_from(index.file_size()).unwrap_or(u64::MAX),
            crc: index.header().body_crc,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct Pointer {
    data: String,
    record: Option<Record>,
}

fn check_data_name(name: &str) -> Result<(), &'static str> {
    if name.is_empty() || name.contains(['\n', '\r']) {
        return Err("data file name");
    }
    if !Path::new(name).is_absolute() && (name.contains(['/', '\\']) || name == "." || name == "..")
    {
        return Err("the data file must be a file name in the same folder or an absolute path");
    }
    Ok(())
}

impl Pointer {
    fn parse(bytes: &[u8]) -> Result<Self, &'static str> {
        let text = std::str::from_utf8(bytes).map_err(|_| "not UTF-8")?;
        let mut lines = text.lines();
        if lines.next() != Some(POINTER_MAGIC) {
            return Err("first line");
        }
        let (mut data, mut size, mut crc) = (None, None, None);
        for line in lines.filter(|line| !line.is_empty()) {
            let (key, value) = line.split_once(' ').ok_or("line without a value")?;
            let duplicate = match key {
                "data" => data.replace(value.to_owned()).is_some(),
                "size" => size
                    .replace(value.parse::<u64>().map_err(|_| "size")?)
                    .is_some(),
                "crc32" => crc
                    .replace(u32::from_str_radix(value, 16).map_err(|_| "crc32")?)
                    .is_some(),
                _ => return Err("unknown line"),
            };
            if duplicate {
                return Err("repeated line");
            }
        }
        let data = data.ok_or("no data line")?;
        check_data_name(&data)?;
        let record = match (size, crc) {
            (Some(size), Some(crc)) => Some(Record { size, crc }),
            (None, None) => None,
            _ => return Err("size and crc32 must appear together"),
        };
        Ok(Self { data, record })
    }

    fn render(&self) -> String {
        let mut text = format!("{POINTER_MAGIC}\ndata {}\n", self.data);
        if let Some(Record { size, crc }) = self.record {
            text.push_str(&format!("size {size}\ncrc32 {crc:08x}\n"));
        }
        text
    }

    fn resolve(&self, pointer: &Path) -> PathBuf {
        let data = Path::new(&self.data);
        if data.is_absolute() {
            data.to_owned()
        } else {
            folder_of(pointer).join(data)
        }
    }
}

fn folder_of(path: &Path) -> &Path {
    path.parent()
        .filter(|p| !p.as_os_str().is_empty())
        .unwrap_or(Path::new("."))
}

/// The folder and the UTF-8 file name of a pointer path.
fn split_pointer_path(path: &Path) -> Result<(&Path, &str), IndexError> {
    let name = path
        .file_name()
        .and_then(OsStr::to_str)
        .filter(|name| check_data_name(name).is_ok())
        .ok_or_else(|| IndexError::Path {
            path: path.to_owned(),
            what: "the index path must end in a file name of valid Unicode",
        })?;
    Ok((folder_of(path), name))
}

enum Target {
    Data,
    Pointer(Pointer),
}

/// Read enough of a file to tell a data file from a pointer file.
fn read_target(path: &Path) -> Result<Target, IndexError> {
    let file = File::open(path).map_err(|e| IndexError::io(path, &e))?;
    let mut head = Vec::new();
    file.take(MAX_POINTER as u64 + 1)
        .read_to_end(&mut head)
        .map_err(|e| IndexError::io(path, &e))?;
    if head.starts_with(&MAGIC) {
        return Ok(Target::Data);
    }
    if !head.starts_with(POINTER_MAGIC.as_bytes()) {
        return Err(IndexError::NotIndex {
            path: path.to_owned(),
        });
    }
    if head.len() > MAX_POINTER {
        return Err(IndexError::InvalidPointer {
            path: path.to_owned(),
            what: "too large",
        });
    }
    Pointer::parse(&head)
        .map(Target::Pointer)
        .map_err(|what| IndexError::InvalidPointer {
            path: path.to_owned(),
            what,
        })
}

/// The pointer at `path`, if a file is there. Anything other than a pointer file is refused, so
/// a build never replaces a user's file. A malformed pointer file may be replaced.
fn existing_pointer(path: &Path) -> Result<Option<Pointer>, IndexError> {
    match fs::metadata(path) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(IndexError::io(path, &e)),
        Ok(meta) if !meta.is_file() => {
            return Err(IndexError::NotPointer {
                path: path.to_owned(),
            });
        }
        Ok(_) => {}
    }
    match read_target(path) {
        Ok(Target::Pointer(pointer)) => Ok(Some(pointer)),
        Err(IndexError::InvalidPointer { .. }) => Ok(None),
        Ok(Target::Data) | Err(IndexError::NotIndex { .. }) => Err(IndexError::NotPointer {
            path: path.to_owned(),
        }),
        Err(e) => Err(e),
    }
}

fn build_id_seed() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .ok()
        .and_then(|d| u64::try_from(d.as_nanos()).ok())
        .unwrap_or(0)
}

fn is_build_id(id: &str) -> bool {
    id.len() == BUILD_ID_LEN && id.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

/// Create `<name>.<build ID><suffix>` in `folder`, never opening an existing file.
fn create_unique(
    folder: &Path,
    name: &str,
    suffix: &str,
) -> Result<(String, PathBuf, File), IndexError> {
    let seed = build_id_seed();
    for attempt in 0..1000u64 {
        let id = format!("{:016x}", seed.wrapping_add(attempt));
        let path = folder.join(format!("{name}.{id}{suffix}"));
        match OpenOptions::new().write(true).create_new(true).open(&path) {
            Ok(file) => return Ok((id, path, file)),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => {}
            Err(e) => return Err(IndexError::io(&path, &e)),
        }
    }
    Err(IndexError::Path {
        path: folder.to_owned(),
        what: "could not find an unused file name for the new index",
    })
}

fn write_file(path: &Path, mut file: File, bytes: &[u8]) -> Result<(), IndexError> {
    let written = file.write_all(bytes).and_then(|()| file.sync_all());
    drop(file);
    written.map_err(|e| {
        let _ = fs::remove_file(path);
        IndexError::io(path, &e)
    })
}

/// Write a pointer to a new temporary file, then rename it over `path`.
fn write_pointer(path: &Path, pointer: &Pointer) -> Result<(), IndexError> {
    let (folder, name) = split_pointer_path(path)?;
    let (_, temp, file) = create_unique(folder, name, TEMP_SUFFIX)?;
    write_file(&temp, file, pointer.render().as_bytes())?;
    fs::rename(&temp, path).map_err(|e| {
        let _ = fs::remove_file(&temp);
        swap_error(path, &e)
    })
}

/// How a pointer file should name a data file: by file name if both are in the same folder,
/// otherwise by absolute path.
fn data_reference(data: &Path, pointer: &Path) -> Result<String, IndexError> {
    let data = fs::canonicalize(data).map_err(|e| IndexError::io(data, &e))?;
    let folder = folder_of(pointer);
    let folder = fs::canonicalize(folder).map_err(|e| IndexError::io(folder, &e))?;
    let reference = if data.parent() == Some(folder.as_path()) {
        data.file_name().and_then(OsStr::to_str)
    } else {
        data.to_str()
    };
    reference
        .filter(|r| check_data_name(r).is_ok())
        .map(str::to_owned)
        .ok_or(IndexError::Path {
            path: data,
            what: "a pointer file can't name this data file; use a path of valid Unicode",
        })
}

/// File name of a pointer's data file if it lies in `folder`.
fn name_in_folder(pointer: &Pointer, folder: &Path) -> Option<String> {
    let data = Path::new(&pointer.data);
    if !data.is_absolute() {
        return Some(pointer.data.clone());
    }
    let parent = fs::canonicalize(data.parent()?).ok()?;
    (parent == fs::canonicalize(folder).ok()?)
        .then(|| data.file_name()?.to_str().map(str::to_owned))
        .flatten()
}

/// Delete data files of the pointer `name` whose build IDs are older than `new_id`, except the
/// ones in `keep`. Failures are ignored: cleanup is not part of the build's success.
fn cleanup(folder: &Path, name: &str, new_id: &str, keep: &[String]) {
    let Ok(entries) = fs::read_dir(folder) else {
        return;
    };
    for entry in entries.flatten() {
        let file_name = entry.file_name();
        let Some(file_name) = file_name.to_str() else {
            continue;
        };
        let id = file_name
            .strip_prefix(name)
            .and_then(|rest| rest.strip_prefix('.'))
            .and_then(|rest| rest.strip_suffix(DATA_SUFFIX));
        if id.is_some_and(|id| is_build_id(id) && id < new_id)
            && !keep.iter().any(|k| k == file_name)
        {
            let _ = fs::remove_file(entry.path());
        }
    }
}

// ---------------------------------------------------------------------------------------------
// Opening.

fn open_data(path: &Path, record: Option<Record>, validate: bool) -> Result<Index, IndexError> {
    let file = File::open(path).map_err(|e| IndexError::io(path, &e))?;
    let len = file.metadata().map_err(|e| IndexError::io(path, &e))?.len();
    if len < FIXED_HEADER as u64 {
        return Err(problem(
            path,
            Problem::Damaged("file is shorter than an index header"),
        ));
    }
    let map = map_file(&file).map_err(|e| IndexError::io(path, &e))?;
    // The format comes first, while the bytes are still here to name the version that built them.
    check_format(&map).map_err(|p| problem_in(path, &map, p))?;
    let index = Index::open(Bytes::Mapped(map)).map_err(|p| problem(path, p))?;
    let trusted = !validate && record == Some(Record::of(&index));
    if !trusted {
        index.validate().map_err(|p| problem(path, p))?;
    }
    Ok(index)
}

/// An index opened from a file.
pub(crate) struct Opened {
    pub(crate) index: Index,
    pub(crate) data_file: PathBuf,
    /// The pointer file, if the index was opened through one.
    pub(crate) pointer: Option<PathBuf>,
}

/// Open a pointer file (trusting a matching record unless `validate`) or a data file (always
/// fully validated, because it has no record of a check).
pub(crate) fn open_index(path: &Path, validate: bool) -> Result<Opened, IndexError> {
    match read_target(path)? {
        Target::Data => Ok(Opened {
            index: open_data(path, None, true)?,
            data_file: path.to_owned(),
            pointer: None,
        }),
        Target::Pointer(pointer) => {
            let data_file = pointer.resolve(path);
            Ok(Opened {
                index: open_data(&data_file, pointer.record, validate)?,
                data_file,
                pointer: Some(path.to_owned()),
            })
        }
    }
}

/// Re-read a pointer. Returns the new index if it names a data file other than `current`.
pub(crate) fn reopen_index(
    pointer_path: &Path,
    current: &Path,
    validate: bool,
) -> Result<Option<(Index, PathBuf)>, IndexError> {
    let Target::Pointer(pointer) = read_target(pointer_path)? else {
        return Err(IndexError::InvalidPointer {
            path: pointer_path.to_owned(),
            what: "it was replaced by an index data file",
        });
    };
    let data_file = pointer.resolve(pointer_path);
    if data_file == current {
        return Ok(None);
    }
    let index = open_data(&data_file, pointer.record, validate)?;
    Ok(Some((index, data_file)))
}

pub(crate) fn info_of(index: &Index, data_file: &Path) -> IndexInfo {
    let header = index.header();
    IndexInfo {
        format_version: header.format,
        library_version: header.library_version.clone(),
        build_options: header.options.clone(),
        source_name: header.source_name.clone(),
        term_count: header.term_count,
        concept_count: header.concept_count,
        prefix_filter: header.has_filter,
        data_file: data_file.to_owned(),
        file_size: Record::of(index).size,
        checksum: header.body_crc,
    }
}

// ---------------------------------------------------------------------------------------------
// Public operations.

pub(crate) fn build(
    store: &ConceptStore,
    output: &Path,
    source_name: Option<&str>,
    options: &IndexOptions,
) -> Result<IndexInfo, IndexError> {
    let (folder, name) = split_pointer_path(output)?;
    let previous = existing_pointer(output)?;
    let bytes = write_index(
        &Parts::from_store(store)?,
        store.options(),
        source_name,
        VERSION,
        options.floor(),
    )?;

    // 1–2. Write the data file under a new name and flush it to disk.
    let (id, data_file, file) = create_unique(folder, name, DATA_SUFFIX)?;
    write_file(&data_file, file, &bytes)?;
    drop(bytes);

    // 3. Fully validate what is on disk.
    let index = open_data(&data_file, None, true).inspect_err(|_| {
        let _ = fs::remove_file(&data_file);
    })?;
    let record = Record::of(&index);
    let info = info_of(&index, &data_file);
    drop(index);

    // 4–5. Write a new pointer under a temporary name and rename it over the old one.
    let data_name = format!("{name}.{id}{DATA_SUFFIX}");
    let pointer = Pointer {
        data: data_name.clone(),
        record: Some(record),
    };
    if let Err(e) = write_pointer(output, &pointer) {
        let _ = fs::remove_file(&data_file);
        return Err(e);
    }

    // Keep the new file, the one it replaced and whatever the pointer names now.
    let mut keep = vec![data_name];
    let current = match read_target(output) {
        Ok(Target::Pointer(pointer)) => Some(pointer),
        _ => None,
    };
    for pointer in previous.iter().chain(&current) {
        keep.extend(name_in_folder(pointer, folder));
    }
    cleanup(folder, name, &id, &keep);
    Ok(info)
}

pub(crate) fn validate(path: &Path, pointer_out: Option<&Path>) -> Result<IndexInfo, IndexError> {
    let (data_file, pointer) = match read_target(path)? {
        Target::Data => (path.to_owned(), None),
        Target::Pointer(pointer) => (pointer.resolve(path), Some(pointer)),
    };
    if let Some(out) = pointer_out {
        existing_pointer(out)?;
    }
    let index = open_data(&data_file, None, true)?;
    let record = Record::of(&index);
    let info = info_of(&index, &data_file);
    drop(index);
    if let Some(pointer) = pointer.filter(|p| p.record != Some(record)) {
        let updated = Pointer {
            record: Some(record),
            ..pointer
        };
        write_pointer(path, &updated)?;
    }
    if let Some(out) = pointer_out {
        let pointer = Pointer {
            data: data_reference(&data_file, out)?,
            record: Some(record),
        };
        write_pointer(out, &pointer)?;
    }
    Ok(info)
}

pub(crate) fn info(path: &Path) -> Result<IndexInfo, IndexError> {
    let data_file = match read_target(path)? {
        Target::Data => path.to_owned(),
        Target::Pointer(pointer) => pointer.resolve(path),
    };
    let file = File::open(&data_file).map_err(|e| IndexError::io(&data_file, &e))?;
    let file_size = file
        .metadata()
        .map_err(|e| IndexError::io(&data_file, &e))?
        .len();
    let mut head = Vec::new();
    file.take(MAX_HEADER as u64)
        .read_to_end(&mut head)
        .map_err(|e| IndexError::io(&data_file, &e))?;
    let header = decode_header(&head).map_err(|p| problem_in(&data_file, &head, p))?;
    Ok(IndexInfo {
        format_version: header.format,
        library_version: header.library_version,
        build_options: header.options,
        source_name: header.source_name,
        term_count: header.term_count,
        concept_count: header.concept_count,
        prefix_filter: header.has_filter,
        checksum: header.body_crc,
        data_file,
        file_size,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn swap_errors_name_the_file_and_the_likely_cause() {
        // R2.11: never a raw OS error alone.
        let path = Path::new("folder/umls.mantis");
        let denied = io::Error::from(io::ErrorKind::PermissionDenied);
        let message = swap_error(path, &denied).to_string();
        assert!(message.starts_with("could not replace folder"), "{message}");
        assert!(message.contains("umls.mantis"));
        assert!(message.contains("another program may have it open"));
        assert!(message.contains("you may not have permission"));
        let missing = io::Error::from(io::ErrorKind::NotFound);
        assert!(
            swap_error(path, &missing)
                .to_string()
                .contains("removed during the build")
        );
        let other = io::Error::other("raw detail");
        let message = swap_error(path, &other).to_string();
        assert!(message.contains("umls.mantis") && message.contains("refused to replace it"));
        assert!(swap_error(path, &other).is_io());
        #[cfg(windows)]
        for code in [5, 32, 1224] {
            let error = io::Error::from_raw_os_error(code);
            let message = swap_error(path, &error).to_string();
            assert!(
                message.contains("another program may have it open"),
                "{code}: {message}"
            );
        }
    }

    #[test]
    fn pointer_files_parse_strictly() {
        let pointer = Pointer {
            data: "umls.mantis.0123456789abcdef.mantisdata".into(),
            record: Some(Record {
                size: 42,
                crc: 0xDEAD_BEEF,
            }),
        };
        let text = pointer.render();
        assert_eq!(
            text,
            "mantis-extractor index pointer 1\ndata umls.mantis.0123456789abcdef.mantisdata\n\
             size 42\ncrc32 deadbeef\n"
        );
        assert_eq!(Pointer::parse(text.as_bytes()), Ok(pointer.clone()));
        assert_eq!(
            Pointer::parse(text.replace('\n', "\r\n").as_bytes()),
            Ok(pointer)
        );
        let bare = "mantis-extractor index pointer 1\ndata a b.mantisdata\n";
        assert_eq!(
            Pointer::parse(bare.as_bytes()).unwrap(),
            Pointer {
                data: "a b.mantisdata".into(),
                record: None
            }
        );
        for bad in [
            "mantis-extractor index pointer 2\ndata x\n",
            "mantis-extractor index pointer 1\n",
            "mantis-extractor index pointer 1\ndata x\ndata y\n",
            "mantis-extractor index pointer 1\ndata x\nsize 1\n",
            "mantis-extractor index pointer 1\ndata x\nsize -1\ncrc32 0\n",
            "mantis-extractor index pointer 1\ndata x\nsize 1\ncrc32 zz\n",
            "mantis-extractor index pointer 1\ndata x\nextra 1\n",
            "mantis-extractor index pointer 1\ndata ../x\n",
            "mantis-extractor index pointer 1\ndata sub/x\n",
            "mantis-extractor index pointer 1\ndata ..\n",
            "mantis-extractor index pointer 1\ndatax\n",
        ] {
            assert!(Pointer::parse(bad.as_bytes()).is_err(), "{bad:?}");
        }
        assert!(Pointer::parse(b"mantis-extractor index pointer 1\ndata \xff\n").is_err());
    }

    #[test]
    fn build_ids_and_printable_versions() {
        assert!(is_build_id("0123456789abcdef"));
        assert!(!is_build_id("0123456789ABCDEF"));
        assert!(!is_build_id("0123456789abcde"));
        assert_eq!(printable_version("0.0.1-rc.1+x".into()), "0.0.1-rc.1+x");
        assert_eq!(printable_version("secret text".into()), "unknown");
        assert_eq!(printable_version(String::new()), "unknown");
    }
}

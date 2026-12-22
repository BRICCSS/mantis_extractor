//! Index files: build a vocabulary once, then open it in any number of processes (D4).
//!
//! The byte layout is described in the `layout` module and in
//! `docs/notes/M4-index-format.md`. The path a user gives (for example `umls.mantis`) is a small
//! **pointer file**. Each build writes a new **data file** beside it, named
//! `<pointer file name>.<build ID>.mantisdata`, where the build ID is 16 lowercase
//! hexadecimal digits.
//! A build then replaces the pointer with [`std::fs::rename`], so processes that already have the
//! old data file open keep using it until they call [`Matcher::reload`](crate::Matcher::reload).
//!
//! Data files are memory-mapped. **They must never be modified in place**: a mapped file that
//! another program changes or truncates is undefined behavior. This library never does that; it
//! only creates new data files and renames pointer files (R2.9, R2.11).

mod filter;
mod layout;
mod storage;

use std::io;
use std::ops::RangeInclusive;
use std::path::{Path, PathBuf};

use thiserror::Error;

use crate::{BuildOptions, ConceptStore, VERSION};

pub(crate) use filter::PrefixFilter;
pub use layout::Damaged;
pub(crate) use layout::{Index, Runs, U32s, unpack_link};
pub(crate) use storage::{info_of, open_index, reopen_index};

#[cfg(test)]
pub(crate) use filter::FLOOR;
#[cfg(test)]
pub(crate) use layout::{Parts, write_index};

/// The most distinct normalized terms one index can hold: 4,294,967,295.
pub const MAX_TERMS: u64 = layout::MAX_TERMS;
/// The most distinct concepts one index can hold: 2,147,483,648.
pub const MAX_CONCEPTS: u64 = layout::MAX_CONCEPTS;
/// The most distinct categories one index can hold: 4,294,967,295.
pub const MAX_CATEGORIES: u64 = layout::MAX_CATEGORIES;

/// Failure to build, open, validate or replace an index.
///
/// Messages may contain file paths and numbers. They never contain vocabulary terms or input
/// text (R12.2).
#[derive(Debug, Error)]
pub enum IndexError {
    /// A file could not be created, read or written.
    #[error("{}: {kind}", path.display())]
    Io {
        /// The file or folder involved.
        path: PathBuf,
        /// What went wrong.
        kind: io::ErrorKind,
    },
    /// The new pointer file could not replace the old one.
    #[error("could not replace {}: {cause} ({kind})", path.display())]
    Swap {
        /// The pointer file that was not replaced.
        path: PathBuf,
        /// The likely cause, in words.
        cause: &'static str,
        /// The operating system's error kind.
        kind: io::ErrorKind,
    },
    /// The file is neither an index data file nor an index pointer file.
    #[error("{}: not an index file or index pointer file", path.display())]
    NotIndex {
        /// The file that was read.
        path: PathBuf,
    },
    /// A build or validation would replace a file that is not an index pointer file.
    #[error(
        "{}: the file exists and is not an index pointer file; choose another path or remove it",
        path.display()
    )]
    NotPointer {
        /// The existing file.
        path: PathBuf,
    },
    /// The pointer file is malformed.
    #[error("{}: invalid index pointer file ({what})", path.display())]
    InvalidPointer {
        /// The pointer file.
        path: PathBuf,
        /// What is wrong with it.
        what: &'static str,
    },
    /// The index has an index format this library doesn't read: older than
    /// [`OLDEST_READABLE_FORMAT`](crate::OLDEST_READABLE_FORMAT) or newer than
    /// [`INDEX_FORMAT_VERSION`](crate::INDEX_FORMAT_VERSION).
    #[error("{}", format_message(path, *found, readable))]
    Format {
        /// The data file.
        path: PathBuf,
        /// The index format recorded in the file.
        found: u32,
        /// The index formats this library reads.
        readable: RangeInclusive<u32>,
        /// The library version recorded in the file, when its format's layout is known. It is
        /// `unknown` if it is not a plain version string.
        built_by: Option<String>,
    },
    /// The data file is damaged, truncated or otherwise invalid.
    #[error("{}: the index is damaged or invalid ({what}); rebuild it or copy it again", path.display())]
    Damaged {
        /// The data file.
        path: PathBuf,
        /// Which check failed.
        what: &'static str,
    },
    /// The vocabulary or a build setting exceeds a limit of the index format.
    #[error("{what} exceeds the index limit of {limit}")]
    Limit {
        /// What is too large.
        what: &'static str,
        /// The largest allowed value.
        limit: u64,
    },
    /// The source name to store in the index is not a valid source name.
    #[error(
        "the source name {name:?} is invalid; use only A-Z, a-z, 0-9, '_', '-' and '.' (an extractor reports this name)"
    )]
    SourceName {
        /// The rejected name.
        name: String,
    },
    /// A path that can't be used for an index.
    #[error("{}: {what}", path.display())]
    Path {
        /// The path.
        path: PathBuf,
        /// Why it can't be used.
        what: &'static str,
    },
}

impl IndexError {
    /// Whether this is a file system problem (reading, writing or replacing a file) rather than
    /// an invalid or damaged index, an index format this library doesn't read, or a limit.
    pub fn is_io(&self) -> bool {
        matches!(
            self,
            Self::Io { .. } | Self::Swap { .. } | Self::NotPointer { .. } | Self::Path { .. }
        )
    }

    pub(crate) fn io(path: &Path, error: &io::Error) -> Self {
        Self::Io {
            path: path.to_owned(),
            kind: error.kind(),
        }
    }
}

/// The message of [`IndexError::Format`]. It names the index formats in full ("index format N"),
/// never as "version N" alone.
fn format_message(path: &Path, found: u32, readable: &RangeInclusive<u32>) -> String {
    let (oldest, newest) = (*readable.start(), *readable.end());
    let range = if oldest == newest {
        oldest.to_string()
    } else {
        format!("{oldest} to {newest}")
    };
    let path = path.display();
    if found > newest {
        format!(
            "index format {found} in {path} is newer than mantis-extractor {VERSION} reads \
             (index format {range}); upgrade mantis-extractor, or rebuild the index with this \
             version"
        )
    } else {
        // At the release, index format 1 replaces format 0 (tasks/M10-release.md, step 5). From
        // then on, format 0 gets its own wording, from `built_by`: "{path} was built by a
        // pre-release version of mantis-extractor ({built_by}); rebuild the index with this
        // version". Until then format 0 is readable, so it never gets here.
        format!(
            "index format {found} in {path} is no longer read by mantis-extractor {VERSION}, \
             which reads index format {range}; rebuild the index with this version"
        )
    }
}

/// Whether an index gets [`IndexOptions::prefix_filter`] data unless its builder says otherwise.
/// Every interface uses this value.
pub const DEFAULT_PREFIX_FILTER: bool = true;

/// What to store in an index besides the vocabulary. Nothing here changes results.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct IndexOptions {
    /// Store data for the prefix and signature filter, which makes matching several times faster
    /// at Jaccard thresholds from 0.7, and at Dice and Cosine thresholds from about 0.824 and
    /// 0.837. It makes the index larger (by 74% for English UMLS 2026AB). On by default.
    pub prefix_filter: bool,
}

impl Default for IndexOptions {
    fn default() -> Self {
        Self {
            prefix_filter: DEFAULT_PREFIX_FILTER,
        }
    }
}

impl IndexOptions {
    /// The lowest Jaccard threshold to write filter data for, if any.
    pub(crate) fn floor(&self) -> Option<f64> {
        self.prefix_filter.then_some(filter::FLOOR)
    }
}

/// What an index header records, plus where its data file is.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct IndexInfo {
    /// Index format of the file (R2.10). A library opens the formats from
    /// [`OLDEST_READABLE_FORMAT`](crate::OLDEST_READABLE_FORMAT) to
    /// [`INDEX_FORMAT_VERSION`](crate::INDEX_FORMAT_VERSION).
    pub format_version: u32,
    /// Library version that built the index, as information only: opening never compares it
    /// (R2.10).
    pub library_version: String,
    /// Normalization settings fixed at build time (R8.4).
    pub build_options: BuildOptions,
    /// Optional source name given at build time.
    pub source_name: Option<String>,
    /// Number of distinct normalized terms.
    pub term_count: u64,
    /// Number of distinct concepts.
    pub concept_count: u64,
    /// Whether the index holds data for the prefix filter ([`IndexOptions::prefix_filter`]).
    pub prefix_filter: bool,
    /// The data file. For a pointer file, this is the file it names.
    pub data_file: PathBuf,
    /// Size of the data file in bytes.
    pub file_size: u64,
    /// CRC-32 of the data file's body, as its header records it. With `file_size`, this tells
    /// one build of an index from another without reading the body.
    pub checksum: u32,
}

/// Check that `name` can be stored as an index's source name: nonempty, and only
/// `A-Z a-z 0-9 _ - .`. These are the names an [`Extractor`](crate::Extractor) accepts, so a
/// source can always take the name stored in its index. [`build_index`] runs this check; a
/// caller can run it before loading a large vocabulary.
pub fn check_source_name(name: &str) -> Result<(), IndexError> {
    if crate::extractor::valid_source_name(name) {
        Ok(())
    } else {
        Err(IndexError::SourceName {
            name: name.to_owned(),
        })
    }
}

/// Build an index from a loaded vocabulary and swap it in at `output`.
///
/// `output` is the pointer file. The new data file is written beside it, flushed to disk and
/// fully validated before a new pointer replaces the old one with [`std::fs::rename`]. Existing
/// files are never written over. After a successful swap, older data files of the same pointer
/// are deleted, except the one the old pointer named; a failed delete is not an error.
///
/// Run one build per pointer file at a time. Concurrent builds never corrupt a file, but the
/// last swap wins and its cleanup may delete the other build's data file.
///
/// Fails, before writing anything, if `source_name` is not valid ([`check_source_name`]). Fails if
/// `output` exists and is not a pointer file, if the vocabulary exceeds a limit of the
/// format, or if a file can't be written or replaced. The swap error names the pointer file and
/// the likely cause.
///
/// The index gets the default [`IndexOptions`]; [`build_index_with`] takes others.
pub fn build_index(
    store: &ConceptStore,
    output: &Path,
    source_name: Option<&str>,
) -> Result<IndexInfo, IndexError> {
    build_index_with(store, output, source_name, &IndexOptions::default())
}

/// [`build_index`] with a choice of what the index stores.
pub fn build_index_with(
    store: &ConceptStore,
    output: &Path,
    source_name: Option<&str>,
    options: &IndexOptions,
) -> Result<IndexInfo, IndexError> {
    if let Some(name) = source_name {
        check_source_name(name)?;
    }
    storage::build(store, output, source_name, options)
}

/// Fully validate an index (checksum and structure) and record the result.
///
/// `path` may be a pointer file or a data file. For a pointer file whose record of the last check
/// is missing or doesn't match the data file, the pointer is rewritten (through a new file and a
/// rename) with a fresh record, so later opens trust it. With `pointer`, a new pointer file is
/// written there that names the validated data file; this is how a copied or downloaded data file
/// gets trusted opens.
pub fn validate_index(path: &Path, pointer: Option<&Path>) -> Result<IndexInfo, IndexError> {
    storage::validate(path, pointer)
}

/// Read the header of an index, through its pointer file if `path` is one.
///
/// This reads only the header, not the body. Like opening, it fails with
/// [`IndexError::Format`] for an index format this library doesn't read, whatever library
/// version built the index.
pub fn read_index_info(path: &Path) -> Result<IndexInfo, IndexError> {
    storage::info(path)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn message(found: u32, readable: RangeInclusive<u32>) -> String {
        IndexError::Format {
            path: PathBuf::from("folder/umls.mantis.0123456789abcdef.mantisdata"),
            found,
            readable,
            built_by: Some("7.7.7-pre".into()),
        }
        .to_string()
    }

    #[test]
    fn format_messages_say_whether_to_rebuild_or_upgrade() {
        // M13: the wording of the task's "older" and "newer" messages. The older case can't come
        // from a file while the readable range starts at 0, so it is checked here.
        let path = Path::new("folder/umls.mantis.0123456789abcdef.mantisdata").display();
        assert_eq!(
            message(0, 1..=1),
            format!(
                "index format 0 in {path} is no longer read by mantis-extractor {VERSION}, \
                 which reads index format 1; rebuild the index with this version"
            )
        );
        assert_eq!(
            message(1, 2..=3),
            format!(
                "index format 1 in {path} is no longer read by mantis-extractor {VERSION}, \
                 which reads index format 2 to 3; rebuild the index with this version"
            )
        );
        assert_eq!(
            message(4, 2..=3),
            format!(
                "index format 4 in {path} is newer than mantis-extractor {VERSION} reads \
                 (index format 2 to 3); upgrade mantis-extractor, or rebuild the index with this \
                 version"
            )
        );
        // The recorded library version is kept for the post-release format-0 wording, not shown.
        assert!(!message(0, 1..=1).contains("7.7.7-pre"));
    }
}

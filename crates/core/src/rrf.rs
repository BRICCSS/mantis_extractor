//! UMLS RRF input: shorthands for the built-in RRF mapping ([`Mapping::rrf`], R9.4).

use std::io::{self, BufRead, Read};
use std::path::{Path, PathBuf};

use thiserror::Error;

use crate::mapping::{Failure, FailureKind, load};
use crate::{BuildOptions, ConceptStore, Mapping};

/// A malformed row or read failure. Only the source table and line are reported.
#[derive(Debug, Error, PartialEq, Eq)]
#[error("invalid or unreadable {table} row at line {line}")]
pub struct RrfError {
    /// Name of the input table.
    pub table: &'static str,
    /// One-based line number.
    pub line: usize,
}

/// Failure loading a pair of RRF files from disk.
#[derive(Debug, Error)]
pub enum RrfFileError {
    /// The file could not be opened or read.
    #[error("could not read {0}: {1}")]
    Io(PathBuf, io::ErrorKind),
    /// The file contains a malformed or non-UTF-8 row.
    #[error("{0}: {1}")]
    Row(PathBuf, RrfError),
}

const TABLES: [&str; 2] = ["MRCONSO", "MRSTY"];

/// The table and line of a failure, or `None` for an I/O error other than invalid data.
fn row_error(failure: &Failure) -> Option<RrfError> {
    let table = TABLES[failure.file.min(1)];
    match &failure.kind {
        FailureKind::Row(line) => Some(RrfError { table, line: *line }),
        FailureKind::Io(io::ErrorKind::InvalidData, line) => Some(RrfError { table, line: *line }),
        _ => None,
    }
}

/// Load MRCONSO and MRSTY from UTF-8 RRF readers through [`Mapping::rrf`]. Terms come from rows
/// whose `LAT` equals `options.language`; the first normalized (concept ID, term) row
/// determines its preferred flag. Empty terms, and terms that normalize to nothing, are skipped.
pub fn load_rrf(
    conso: impl BufRead,
    sty: impl BufRead,
    options: BuildOptions,
) -> Result<ConceptStore, RrfError> {
    let mapping = Mapping::rrf(
        Path::new("MRCONSO.RRF"),
        Path::new("MRSTY.RRF"),
        &options.language,
    );
    let readers: Vec<Box<dyn Read + '_>> = vec![Box::new(conso), Box::new(sty)];
    load(
        &mapping,
        readers,
        options.lowercase,
        options.normalize_unicode,
    )
    .map_err(|failure| {
        let line = match failure.kind {
            FailureKind::Io(_, line) | FailureKind::Row(line) => line,
            _ => 0,
        };
        row_error(&failure).unwrap_or(RrfError {
            table: TABLES[failure.file.min(1)],
            line,
        })
    })
}

/// Load UTF-8 RRF files through [`Mapping::rrf`], identifying failed paths and malformed line
/// numbers. Both files are opened before either is read.
pub fn load_rrf_files(
    conso: &Path,
    sty: &Path,
    options: BuildOptions,
) -> Result<ConceptStore, RrfFileError> {
    let open = |path: &Path| {
        std::fs::File::open(path)
            .map(|f| Box::new(f) as Box<dyn Read>)
            .map_err(|e| RrfFileError::Io(path.to_owned(), e.kind()))
    };
    let readers = vec![open(conso)?, open(sty)?];
    let mapping = Mapping::rrf(conso, sty, &options.language);
    load(
        &mapping,
        readers,
        options.lowercase,
        options.normalize_unicode,
    )
    .map_err(|failure| {
        let path = if failure.file == 0 { conso } else { sty }.to_owned();
        match (row_error(&failure), failure.kind) {
            (Some(row), _) => RrfFileError::Row(path, row),
            (None, FailureKind::Io(kind, _)) => RrfFileError::Io(path, kind),
            // The built-in mapping names only columns every RRF row has, and two readers.
            (None, _) => RrfFileError::Io(path, io::ErrorKind::InvalidData),
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn joins_and_normalizes_rows() {
        // Reference §1: normalized keys, first preference, all distinct categories and language filter.
        let rows = "C9000001|ENG|||||N|||||||| ÉON ||||\nC9000001|ENG|||||Y||||||||éon||||\nC9000002|FRA|||||Y||||||||autre||||";
        let mrsty = "C9000001|T902|||||\nC9000001|T901|||||\nC9000001|T902|||||";
        let options = BuildOptions {
            lowercase: true,
            ..BuildOptions::default()
        };
        let store = load_rrf(rows.as_bytes(), mrsty.as_bytes(), options.clone()).unwrap();
        assert_eq!(store.options(), &options);
        assert_eq!(store.terms().collect::<Vec<_>>(), ["e\u{301}on"]);
        let (id, preferred, categories) = store.concepts(0).next().unwrap();
        assert_eq!((id, preferred), ("C9000001", false));
        assert_eq!(categories, ["T901", "T902"]);
    }

    #[test]
    fn errors_only_identify_table_and_line() {
        // Reference §1 column layout; malformed rows and I/O errors are private (R12.2).
        for bad in [
            &b"private|T911|||||\nprivate"[..],
            &b"private|T911|||||\n\xFF"[..],
        ] {
            let error = load_rrf(&b""[..], bad, BuildOptions::default()).unwrap_err();
            assert_eq!(
                error.to_string(),
                "invalid or unreadable MRSTY row at line 2"
            );
        }
        let error = load_rrf(&b"private"[..], &b""[..], BuildOptions::default()).unwrap_err();
        assert_eq!(
            error.to_string(),
            "invalid or unreadable MRCONSO row at line 1"
        );
    }

    #[test]
    fn rows_with_and_without_the_trailing_bar_and_empty_required_fields() {
        // Reference §1 and the pre-M9a loader: a row may end with the RRF trailing `|` or not;
        // an empty CUI, LAT or TUI is an error, an empty STR is skipped (M9a task, decision 8).
        let conso = "C9000001|ENG|||||Y||||||||amber|||\nC9000002|ENG|||||Y||||||||cinder||||\nC9000003|ENG|||||Y|||||||||||\n";
        let sty = "C9000001|T901||||\nC9000002|T902|||||\n";
        let store = load_rrf(conso.as_bytes(), sty.as_bytes(), BuildOptions::default()).unwrap();
        assert_eq!(store.terms().collect::<Vec<_>>(), ["amber", "cinder"]);
        for (conso, sty, table) in [
            ("|ENG|||||Y||||||||amber||||", "", "MRCONSO"),
            ("C9000001||||||Y||||||||amber||||", "", "MRCONSO"),
            ("", "C9000001||||||", "MRSTY"),
            ("", "|T901|||||", "MRSTY"),
        ] {
            let error =
                load_rrf(conso.as_bytes(), sty.as_bytes(), BuildOptions::default()).unwrap_err();
            assert_eq!(error, RrfError { table, line: 1 }, "{conso:?} {sty:?}");
        }
    }
}

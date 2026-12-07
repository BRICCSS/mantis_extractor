use std::fs::File;
use std::io::{self, BufRead, BufReader};
use std::path::{Path, PathBuf};

use thiserror::Error;

use crate::{BuildOptions, ConceptStore, ConceptStoreBuilder};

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

struct TableError {
    row: RrfError,
    io: Option<io::ErrorKind>,
}

fn read_rows(
    reader: impl BufRead,
    table: &'static str,
    width: usize,
    mut visit: impl FnMut(&[&str]) -> bool,
) -> Result<(), TableError> {
    for (index, row) in reader.lines().enumerate() {
        let error = |io| TableError {
            row: RrfError {
                table,
                line: index + 1,
            },
            io,
        };
        let row = row.map_err(|e| error(Some(e.kind())))?;
        let mut fields: Vec<_> = row.split('|').collect();
        if fields.len() == width + 1 && fields.last() == Some(&"") {
            fields.pop();
        }
        if fields.len() != width || fields[0].is_empty() || !visit(&fields) {
            return Err(error(None));
        }
    }
    Ok(())
}

/// Load MRCONSO and MRSTY from UTF-8 RRF readers. The first normalized
/// (concept ID, term) row determines its preferred flag.
pub fn load_rrf(
    conso: impl BufRead,
    sty: impl BufRead,
    options: BuildOptions,
) -> Result<ConceptStore, RrfError> {
    load_tables(conso, sty, options).map_err(|e| e.row)
}

/// Load UTF-8 RRF files, identifying failed paths and malformed line numbers.
pub fn load_rrf_files(
    conso: &Path,
    sty: &Path,
    options: BuildOptions,
) -> Result<ConceptStore, RrfFileError> {
    let open = |path: &Path| {
        File::open(path)
            .map(BufReader::new)
            .map_err(|e| RrfFileError::Io(path.to_owned(), e.kind()))
    };
    load_tables(open(conso)?, open(sty)?, options).map_err(|error| {
        let path = if error.row.table == "MRCONSO" {
            conso
        } else {
            sty
        }
        .to_owned();
        match error.io {
            None | Some(io::ErrorKind::InvalidData) => RrfFileError::Row(path, error.row),
            Some(kind) => RrfFileError::Io(path, kind),
        }
    })
}

fn load_tables(
    conso: impl BufRead,
    sty: impl BufRead,
    options: BuildOptions,
) -> Result<ConceptStore, TableError> {
    let language = options.language.clone();
    let mut builder = ConceptStoreBuilder::new(options);
    read_rows(conso, "MRCONSO", 18, |fields| {
        if fields[1].is_empty() {
            return false;
        }
        if fields[1] == language {
            builder.add_term(fields[14], fields[0], fields[6] == "Y");
        }
        true
    })?;
    read_rows(sty, "MRSTY", 6, |fields| {
        if fields[1].is_empty() {
            return false;
        }
        builder.add_category(fields[0], fields[1]);
        true
    })?;
    Ok(builder.build())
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
}

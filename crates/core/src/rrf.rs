use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::io::BufRead;

use thiserror::Error;

use crate::{BuildOptions, ConceptStore};

/// A malformed row or read failure. Only the source table and line are reported.
#[derive(Debug, Error, PartialEq, Eq)]
#[error("invalid or unreadable {table} row at line {line}")]
pub struct RrfError {
    /// Name of the input table.
    pub table: &'static str,
    /// One-based line number.
    pub line: usize,
}

fn read_rows(
    reader: impl BufRead,
    table: &'static str,
    width: usize,
    mut visit: impl FnMut(&[&str]) -> bool,
) -> Result<(), RrfError> {
    for (index, row) in reader.lines().enumerate() {
        let error = || RrfError {
            table,
            line: index + 1,
        };
        let row = row.map_err(|_| error())?;
        let mut fields: Vec<_> = row.split('|').collect();
        if fields.len() == width + 1 && fields.last() == Some(&"") {
            fields.pop();
        }
        if fields.len() != width || fields[0].is_empty() || !visit(&fields) {
            return Err(error());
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
    let mut rows = BTreeMap::<String, BTreeMap<usize, bool>>::new();
    let mut ids = HashMap::new();
    read_rows(conso, "MRCONSO", 18, |fields| {
        if fields[1].is_empty() {
            return false;
        }
        if fields[1] == options.language {
            let next = ids.len();
            let id = *ids.entry(fields[0].to_owned()).or_insert(next);
            rows.entry(options.index_term(fields[14]))
                .or_default()
                .entry(id)
                .or_insert(fields[6] == "Y");
        }
        true
    })?;
    let mut types = HashMap::<usize, BTreeSet<String>>::new();
    read_rows(sty, "MRSTY", 6, |fields| {
        if fields[1].is_empty() {
            return false;
        }
        if let Some(&id) = ids.get(fields[0]) {
            types.entry(id).or_default().insert(fields[1].to_owned());
        }
        true
    })?;
    Ok(ConceptStore::from_rows(options, rows, ids, types))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn joins_and_normalizes_rows() {
        // Reference §1: normalized keys, first preference, all distinct types and language filter.
        let rows = "C9000001|ENG|||||N|||||||| ÉON ||||\nC9000001|ENG|||||Y||||||||éon||||\nC9000002|FRA|||||Y||||||||autre||||";
        let types = "C9000001|T902|||||\nC9000001|T901|||||\nC9000001|T902|||||";
        let options = BuildOptions {
            lowercase: true,
            ..BuildOptions::default()
        };
        let store = load_rrf(rows.as_bytes(), types.as_bytes(), options.clone()).unwrap();
        assert_eq!(store.options(), &options);
        assert_eq!(store.terms().collect::<Vec<_>>(), ["e\u{301}on"]);
        let (id, preferred, types) = store.concepts(0).next().unwrap();
        assert_eq!((id, preferred), ("C9000001", false));
        assert_eq!(types, ["T901", "T902"]);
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

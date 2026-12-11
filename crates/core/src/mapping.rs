//! Mappings: the one input path for every vocabulary (R9.4–R9.6, D14).
//!
//! A mapping is a TOML file the user writes. It describes one or more delimited text files and
//! which of their columns hold the concept ID, terms, the preferred term and categories, with row
//! filters. Values are used as they are; the only change a mapping can make is a fixed prefix on a
//! category column.
//!
//! ```toml
//! language = "ENG"              # optional label stored in the index header; never filters
//!
//! [[file]]
//! path = "MRCONSO.RRF"          # relative to the mapping file's folder
//! delimiter = "|"               # required: one byte ("\t" for tab)
//! header = false                # required: whether the first row names the columns
//! quoting = false               # required: whether "..." quotes fields, as in CSV
//! trailing_delimiter = true     # optional: a row may end with one extra delimiter
//! comment = "#"                 # optional: lines starting with this byte are skipped
//! columns = 18                  # optional: required column count
//! id = 0                        # columns count from 0, or are header names
//! terms = [{ column = 14, preferred_when = { column = 6, equals = "Y" } }]
//! categories = [{ column = 3, prefix = "lui:" }]
//! keep_if = [{ column = 1, equals = "ENG" }]   # also in, not_in, empty
//! required = [1]                # an empty value here is an error
//! existing_concepts_only = false
//! ```
//!
//! Files are read in order. Data errors give the file and the one-based line, never row text
//! (R12.2).

use std::collections::BTreeSet;
use std::fs::{self, File};
use std::io::{self, Read};
use std::path::{Path, PathBuf};

use serde::Deserialize;
use thiserror::Error;

use crate::{BuildOptions, ConceptStore, ConceptStoreBuilder};

/// A failure reading or checking a mapping file, before any data file is opened.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum MappingError {
    /// The mapping file could not be read.
    #[error("could not read {0}: {1}")]
    Io(PathBuf, io::ErrorKind),
    /// The mapping is not valid: bad TOML, an unknown or missing key, or a bad value.
    #[error("{0}: {1}")]
    Invalid(PathBuf, String),
}

/// A failure reading the data files of a mapping. Only the file, the line and the mapping's own
/// column names are reported, never row text (R12.2).
#[derive(Debug, Error, PartialEq, Eq)]
pub enum LoadError {
    /// A data file could not be opened or read.
    #[error("could not read {0}: {1}")]
    Io(PathBuf, io::ErrorKind),
    /// A row is malformed: wrong column count, not UTF-8, an empty ID or required value, or a
    /// quoting error.
    #[error("{0}: invalid or unreadable row at line {1}")]
    Row(PathBuf, usize),
    /// A column the mapping names is not in the file.
    #[error("{0}: column {1} is not in the file")]
    Column(PathBuf, String),
    /// [`load_mapping_from`] was given a different number of readers than the mapping has files.
    #[error("the mapping has {expected} files but {found} readers were given")]
    Readers {
        /// Files in the mapping.
        expected: usize,
        /// Readers given.
        found: usize,
    },
}

/// A column, by position counted from 0 or by header name.
#[derive(Clone, Debug, PartialEq, Eq)]
enum Column {
    Index(usize),
    Name(String),
}

impl std::fmt::Display for Column {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Index(i) => write!(f, "{i}"),
            Self::Name(name) => write!(f, "{name:?}"),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
enum Preferred {
    No,
    Yes,
    When(Column, String),
}

#[derive(Clone, Debug, PartialEq, Eq)]
enum Test {
    Equals(String),
    In(BTreeSet<String>),
    NotIn(BTreeSet<String>),
    Empty(bool),
}

impl Test {
    fn holds(&self, value: &str) -> bool {
        match self {
            Self::Equals(expected) => value == expected,
            Self::In(values) => values.contains(value),
            Self::NotIn(values) => !values.contains(value),
            Self::Empty(empty) => value.is_empty() == *empty,
        }
    }
}

/// One delimited file of a mapping.
#[derive(Clone, Debug, PartialEq, Eq)]
struct Table {
    path: PathBuf,
    delimiter: u8,
    header: bool,
    quoting: bool,
    trailing_delimiter: bool,
    comment: Option<u8>,
    columns: Option<usize>,
    id: Column,
    terms: Vec<(Column, Preferred)>,
    categories: Vec<(Column, String)>,
    keep_if: Vec<(Column, Test)>,
    required: Vec<Column>,
    existing_concepts_only: bool,
}

/// A checked mapping: which delimited files make up a vocabulary and how their columns are used.
///
/// Read one with [`Mapping::from_file`], or use [`Mapping::rrf`] for UMLS RRF files. Load it with
/// [`load_mapping`].
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Mapping {
    language: String,
    files: Vec<Table>,
}

// The TOML form, checked into `Mapping`.

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct MappingToml {
    language: Option<String>,
    #[serde(default)]
    file: Vec<FileToml>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct FileToml {
    path: PathBuf,
    delimiter: String,
    header: bool,
    quoting: bool,
    trailing_delimiter: Option<bool>,
    comment: Option<String>,
    columns: Option<usize>,
    id: ColumnToml,
    #[serde(default)]
    terms: Vec<TermToml>,
    #[serde(default)]
    categories: Vec<CategoryToml>,
    #[serde(default)]
    keep_if: Vec<ConditionToml>,
    #[serde(default)]
    required: Vec<ColumnToml>,
    existing_concepts_only: Option<bool>,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum ColumnToml {
    Index(usize),
    Name(String),
}

impl From<ColumnToml> for Column {
    fn from(column: ColumnToml) -> Self {
        match column {
            ColumnToml::Index(i) => Self::Index(i),
            ColumnToml::Name(name) => Self::Name(name),
        }
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct TermToml {
    column: ColumnToml,
    preferred: Option<bool>,
    preferred_when: Option<WhenToml>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct WhenToml {
    column: ColumnToml,
    equals: String,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum CategoryToml {
    Column(ColumnToml),
    Prefixed(PrefixedToml),
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct PrefixedToml {
    column: ColumnToml,
    prefix: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ConditionToml {
    column: ColumnToml,
    equals: Option<String>,
    #[serde(rename = "in")]
    in_list: Option<Vec<String>>,
    not_in: Option<Vec<String>>,
    empty: Option<bool>,
}

fn one_byte(value: &str, key: &str) -> Result<u8, String> {
    match value.as_bytes() {
        [byte] => Ok(*byte),
        _ => Err(format!("`{key}` must be exactly one byte")),
    }
}

impl FileToml {
    fn check(self, folder: &Path, earlier_files: usize) -> Result<Table, String> {
        let delimiter = one_byte(&self.delimiter, "delimiter")?;
        let comment = self
            .comment
            .as_deref()
            .map(|c| one_byte(c, "comment"))
            .transpose()?;
        if self.columns == Some(0) {
            return Err("`columns` must be at least 1".into());
        }
        if self.terms.is_empty() && self.categories.is_empty() {
            return Err("a file needs `terms` or `categories`".into());
        }
        let existing_concepts_only = self.existing_concepts_only.unwrap_or(false);
        if existing_concepts_only && earlier_files == 0 {
            return Err("`existing_concepts_only` needs an earlier file that adds terms".into());
        }
        let terms = self
            .terms
            .into_iter()
            .map(|term| {
                let preferred = match (term.preferred, term.preferred_when) {
                    (Some(_), Some(_)) => {
                        return Err(
                            "a term may have `preferred` or `preferred_when`, not both".to_owned()
                        );
                    }
                    (Some(true), None) => Preferred::Yes,
                    (Some(false) | None, None) => Preferred::No,
                    (None, Some(when)) => Preferred::When(when.column.into(), when.equals),
                };
                Ok((term.column.into(), preferred))
            })
            .collect::<Result<_, _>>()?;
        let categories = self
            .categories
            .into_iter()
            .map(|category| match category {
                CategoryToml::Column(column) => (column.into(), String::new()),
                CategoryToml::Prefixed(p) => (p.column.into(), p.prefix),
            })
            .collect();
        let keep_if = self
            .keep_if
            .into_iter()
            .map(|condition| {
                let mut tests = Vec::new();
                tests.extend(condition.equals.map(Test::Equals));
                tests.extend(condition.in_list.map(|v| Test::In(v.into_iter().collect())));
                tests.extend(
                    condition
                        .not_in
                        .map(|v| Test::NotIn(v.into_iter().collect())),
                );
                tests.extend(condition.empty.map(Test::Empty));
                match <[Test; 1]>::try_from(tests) {
                    Ok([test]) => Ok((condition.column.into(), test)),
                    Err(_) => Err(
                        "a `keep_if` condition needs exactly one of `equals`, `in`, `not_in` \
                         and `empty`"
                            .to_owned(),
                    ),
                }
            })
            .collect::<Result<Vec<_>, _>>()?;
        let table = Table {
            path: folder.join(&self.path),
            delimiter,
            header: self.header,
            quoting: self.quoting,
            trailing_delimiter: self.trailing_delimiter.unwrap_or(false),
            comment,
            columns: self.columns,
            id: self.id.into(),
            terms,
            categories,
            keep_if,
            required: self.required.into_iter().map(Column::from).collect(),
            existing_concepts_only,
        };
        if !table.header
            && let Some(name) = table.named_columns().next()
        {
            return Err(format!(
                "column {name:?} is named, but the file has `header = false`"
            ));
        }
        Ok(table)
    }
}

impl Table {
    /// Every column the table refers to.
    fn all_columns(&self) -> impl Iterator<Item = &Column> {
        std::iter::once(&self.id)
            .chain(self.terms.iter().flat_map(|(column, preferred)| {
                std::iter::once(column).chain(match preferred {
                    Preferred::When(when, _) => Some(when),
                    _ => None,
                })
            }))
            .chain(self.categories.iter().map(|(column, _)| column))
            .chain(self.keep_if.iter().map(|(column, _)| column))
            .chain(&self.required)
    }

    fn named_columns(&self) -> impl Iterator<Item = &str> {
        self.all_columns().filter_map(|column| match column {
            Column::Name(name) => Some(name.as_str()),
            Column::Index(_) => None,
        })
    }
}

impl Mapping {
    /// Read and check a mapping file. Paths in it resolve against the file's folder.
    pub fn from_file(path: &Path) -> Result<Self, MappingError> {
        let text =
            fs::read_to_string(path).map_err(|e| MappingError::Io(path.to_owned(), e.kind()))?;
        Self::from_toml(&text, path)
    }

    /// Check the text of a mapping file at `path`. Paths in it resolve against `path`'s folder;
    /// `path` itself is not read, and names the mapping in errors.
    pub fn from_toml(text: &str, path: &Path) -> Result<Self, MappingError> {
        let fail = |what: String| MappingError::Invalid(path.to_owned(), what);
        let parsed: MappingToml = toml::from_str(text).map_err(|e| fail(e.to_string()))?;
        if parsed.file.is_empty() {
            return Err(fail("a mapping needs at least one [[file]]".into()));
        }
        let folder = path.parent().unwrap_or(Path::new(""));
        let files = parsed
            .file
            .into_iter()
            .enumerate()
            .map(|(i, file)| {
                file.check(folder, i)
                    .map_err(|what| fail(format!("file {}: {what}", i + 1)))
            })
            .collect::<Result<_, _>>()?;
        Ok(Self {
            language: parsed.language.unwrap_or_default(),
            files,
        })
    }

    /// The built-in mapping for UMLS RRF files: MRCONSO and MRSTY, or RxNorm's RXNCONSO and
    /// RXNSTY, which share their layouts.
    ///
    /// Terms are `STR`, preferred where `ISPREF` is `Y`, from rows whose `LAT` equals `language`;
    /// categories are `TUI`. `language` is also the mapping's label. Rows may end with the RRF
    /// trailing `|`. An empty CUI, `LAT` or `TUI` is an error.
    pub fn rrf(conso: &Path, sty: &Path, language: &str) -> Self {
        let rrf = |path: &Path, columns| Table {
            path: path.to_owned(),
            delimiter: b'|',
            header: false,
            quoting: false,
            trailing_delimiter: true,
            comment: None,
            columns: Some(columns),
            id: Column::Index(0),
            terms: Vec::new(),
            categories: Vec::new(),
            keep_if: Vec::new(),
            required: Vec::new(),
            existing_concepts_only: false,
        };
        let conso = Table {
            terms: vec![(
                Column::Index(14),
                Preferred::When(Column::Index(6), "Y".into()),
            )],
            keep_if: vec![(Column::Index(1), Test::Equals(language.to_owned()))],
            required: vec![Column::Index(1)],
            ..rrf(conso, 18)
        };
        let sty = Table {
            categories: vec![(Column::Index(1), String::new())],
            required: vec![Column::Index(1)],
            ..rrf(sty, 6)
        };
        Self {
            language: language.to_owned(),
            files: vec![conso, sty],
        }
    }

    /// The data files, in the order they are read.
    pub fn paths(&self) -> impl ExactSizeIterator<Item = &Path> {
        self.files.iter().map(|file| file.path.as_path())
    }

    /// The free-text language label stored in the index header. Empty if not set.
    pub fn language(&self) -> &str {
        &self.language
    }
}

/// Where a load failed: the file's position in the mapping and what went wrong.
#[derive(Debug)]
pub(crate) struct Failure {
    pub(crate) file: usize,
    pub(crate) kind: FailureKind,
}

#[derive(Debug)]
pub(crate) enum FailureKind {
    /// An I/O error, and the line the reader had reached.
    Io(io::ErrorKind, usize),
    Row(usize),
    Column(String),
    Readers {
        expected: usize,
        found: usize,
    },
}

impl Failure {
    fn into_load_error(self, mapping: &Mapping) -> LoadError {
        let path = || mapping.files[self.file].path.clone();
        match self.kind {
            FailureKind::Io(kind, _) => LoadError::Io(path(), kind),
            FailureKind::Row(line) => LoadError::Row(path(), line),
            FailureKind::Column(name) => LoadError::Column(path(), name),
            FailureKind::Readers { expected, found } => LoadError::Readers { expected, found },
        }
    }
}

/// Read every file of `mapping` and build the vocabulary.
///
/// Every file is opened before any is read, so a missing file is reported first.
pub fn load_mapping(
    mapping: &Mapping,
    lowercase: bool,
    normalize_unicode: bool,
) -> Result<ConceptStore, LoadError> {
    let readers = mapping
        .files
        .iter()
        .map(|file| {
            File::open(&file.path)
                .map(|f| Box::new(f) as Box<dyn Read>)
                .map_err(|e| LoadError::Io(file.path.clone(), e.kind()))
        })
        .collect::<Result<Vec<_>, _>>()?;
    load_mapping_from(mapping, readers, lowercase, normalize_unicode)
}

/// Like [`load_mapping`], reading the files from `readers`, one per file in mapping order,
/// instead of opening their paths. Paths still name the files in errors.
pub fn load_mapping_from<'a>(
    mapping: &Mapping,
    readers: Vec<Box<dyn Read + 'a>>,
    lowercase: bool,
    normalize_unicode: bool,
) -> Result<ConceptStore, LoadError> {
    load(mapping, readers, lowercase, normalize_unicode).map_err(|f| f.into_load_error(mapping))
}

pub(crate) fn load<'a>(
    mapping: &Mapping,
    readers: Vec<Box<dyn Read + 'a>>,
    lowercase: bool,
    normalize_unicode: bool,
) -> Result<ConceptStore, Failure> {
    if readers.len() != mapping.files.len() {
        return Err(Failure {
            file: 0,
            kind: FailureKind::Readers {
                expected: mapping.files.len(),
                found: readers.len(),
            },
        });
    }
    let options = BuildOptions {
        language: mapping.language.clone(),
        lowercase,
        normalize_unicode,
    };
    let mut builder = ConceptStoreBuilder::new(options.clone());
    for (file, (table, reader)) in mapping.files.iter().zip(readers).enumerate() {
        read_table(table, reader, &options, &mut builder).map_err(|kind| Failure { file, kind })?;
    }
    Ok(builder.build())
}

/// A table's columns resolved to positions.
struct Resolved<'t> {
    id: usize,
    terms: Vec<(usize, ResolvedPreferred<'t>)>,
    categories: Vec<(usize, &'t str)>,
    keep_if: Vec<(usize, &'t Test)>,
    required: Vec<usize>,
}

enum ResolvedPreferred<'t> {
    No,
    Yes,
    When(usize, &'t str),
}

impl Table {
    fn resolve(&self, width: usize, names: Option<&[String]>) -> Result<Resolved<'_>, FailureKind> {
        let find = |column: &Column| {
            let found = match column {
                Column::Index(i) => Some(*i).filter(|&i| i < width),
                Column::Name(name) => names.and_then(|names| names.iter().position(|n| n == name)),
            };
            found.ok_or_else(|| FailureKind::Column(column.to_string()))
        };
        Ok(Resolved {
            id: find(&self.id)?,
            terms: self
                .terms
                .iter()
                .map(|(column, preferred)| {
                    let preferred = match preferred {
                        Preferred::No => ResolvedPreferred::No,
                        Preferred::Yes => ResolvedPreferred::Yes,
                        Preferred::When(when, value) => ResolvedPreferred::When(find(when)?, value),
                    };
                    Ok((find(column)?, preferred))
                })
                .collect::<Result<_, _>>()?,
            categories: self
                .categories
                .iter()
                .map(|(column, prefix)| Ok((find(column)?, prefix.as_str())))
                .collect::<Result<_, _>>()?,
            keep_if: self
                .keep_if
                .iter()
                .map(|(column, test)| Ok((find(column)?, test)))
                .collect::<Result<_, _>>()?,
            required: self.required.iter().map(find).collect::<Result<_, _>>()?,
        })
    }
}

/// Whether `text` leaves a nonempty indexed term. Trimming is the only step that can empty a
/// term unless Unicode folding is on.
fn has_term(options: &BuildOptions, text: &str) -> bool {
    !text.trim().is_empty() && (!options.normalize_unicode || !options.index_term(text).is_empty())
}

fn read_table(
    table: &Table,
    reader: impl Read,
    options: &BuildOptions,
    builder: &mut ConceptStoreBuilder,
) -> Result<(), FailureKind> {
    // csv accepts EOF inside a quoted field. Give it two final record terminators when
    // quoting is on: a valid last record ends after at most one, whereas an open quote
    // absorbs both. Blank lines produce no records. Tail counts only the real input.
    let terminator = if table.delimiter == b'\n' {
        b'\r'
    } else {
        b'\n'
    };
    let markers = [terminator; 2];
    let suffix = if table.quoting { &markers[..] } else { &[] };
    let mut csv = csv::ReaderBuilder::new()
        .delimiter(table.delimiter)
        .has_headers(false)
        .quoting(table.quoting)
        .comment(table.comment)
        .flexible(true)
        .buffer_capacity(1 << 16)
        .from_reader(Tail::new(reader).chain(suffix));
    let mut raw = csv::ByteRecord::new();
    let mut record = csv::StringRecord::new();
    // Never show the csv crate's own message: only the line where the record starts. The crate
    // stamps a record's position before it skips comment and blank lines, so the start line is
    // worked out from where reading stopped: that line, less the line breaks inside the record's
    // fields and the one that ended it.
    let mut read = |record: &mut csv::StringRecord| {
        match csv.read_byte_record(&mut raw) {
            Ok(false) => return Ok(None),
            Ok(true) => {}
            Err(e) => {
                let reached = csv.position().line() as usize;
                return Err(match e.kind() {
                    csv::ErrorKind::Io(io) => FailureKind::Io(io.kind(), reached),
                    _ => FailureKind::Row(e.position().map_or(reached, |p| p.line() as usize)),
                });
            }
        }
        let end = csv.position().byte();
        let (input, _) = csv.get_ref().get_ref();
        let markers_read = end.saturating_sub(input.total);
        let ended_by_newline = match markers_read {
            0 => end > 0 && input.byte_at(end - 1) == Some(b'\n'),
            1 => terminator == b'\n',
            _ => false, // Both markers are part of the unterminated field.
        };
        // Without quoting, a field can't hold a line break.
        let inside = if table.quoting {
            raw.as_slice().iter().filter(|&&b| b == b'\n').count()
        } else {
            0
        };
        let line = (csv.position().line() as usize)
            .saturating_sub(inside + usize::from(ended_by_newline))
            .max(1);
        if markers_read == 2 {
            return Err(FailureKind::Row(line));
        }
        // Swap the two records' buffers, so reading a row allocates nothing new.
        let bytes = std::mem::replace(&mut raw, std::mem::take(record).into_byte_record());
        match csv::StringRecord::from_byte_record(bytes) {
            Ok(text) => {
                *record = text;
                Ok(Some(line))
            }
            Err(_) => Err(FailureKind::Row(line)),
        }
    };
    // The record's width with an RRF-style trailing delimiter dropped.
    let width = |record: &csv::StringRecord, expected: Option<usize>| {
        let n = record.len();
        let trailing = table.trailing_delimiter && n > 0 && record[n - 1].is_empty();
        match expected {
            Some(expected) if trailing && n == expected + 1 => expected,
            Some(_) => n,
            None if trailing => n - 1,
            None => n,
        }
    };

    let mut names = None;
    let mut expected = table.columns;
    if table.header {
        let Some(line) = read(&mut record)? else {
            return Ok(());
        };
        let n = width(&record, expected);
        if expected.is_some_and(|e| e != n) {
            return Err(FailureKind::Row(line));
        }
        names = Some(record.iter().take(n).map(str::to_owned).collect::<Vec<_>>());
        expected = Some(n);
    }
    let mut resolved = match expected {
        Some(n) => Some(table.resolve(n, names.as_deref())?),
        None => None,
    };
    while let Some(line) = read(&mut record)? {
        let n = width(&record, expected);
        if resolved.is_none() {
            // No header and no `columns`: the first row sets the width.
            expected = Some(n);
            resolved = Some(table.resolve(n, None)?);
        }
        let Some(columns) = resolved.as_ref().filter(|_| expected == Some(n)) else {
            return Err(FailureKind::Row(line));
        };
        let field = |i: usize| &record[i];
        let id = field(columns.id);
        if id.is_empty() || columns.required.iter().any(|&i| field(i).is_empty()) {
            return Err(FailureKind::Row(line));
        }
        if !columns
            .keep_if
            .iter()
            .all(|&(i, test)| test.holds(field(i)))
        {
            continue;
        }
        if table.existing_concepts_only && !builder.has_concept(id) {
            continue;
        }
        for (i, preferred) in &columns.terms {
            let term = field(*i);
            if !has_term(options, term) {
                continue;
            }
            let preferred = match preferred {
                ResolvedPreferred::No => false,
                ResolvedPreferred::Yes => true,
                ResolvedPreferred::When(j, value) => field(*j) == *value,
            };
            builder.add_term(term, id, preferred);
        }
        for &(i, prefix) in &columns.categories {
            let value = field(i);
            if value.is_empty() {
                continue;
            }
            if prefix.is_empty() {
                builder.add_category(id, value);
            } else {
                builder.add_category(id, &format!("{prefix}{value}"));
            }
        }
    }
    Ok(())
}

/// A reader that keeps the last two chunks it handed out, so the byte that ended a record can be
/// looked up after the csv crate has read past it.
struct Tail<R> {
    inner: R,
    chunks: [(u64, Vec<u8>); 2],
    total: u64,
}

impl<R> Tail<R> {
    fn new(inner: R) -> Self {
        Tail {
            inner,
            chunks: [(0, Vec::new()), (0, Vec::new())],
            total: 0,
        }
    }

    /// The byte at offset `at` of the stream, if it is still kept.
    fn byte_at(&self, at: u64) -> Option<u8> {
        self.chunks.iter().find_map(|(start, bytes)| {
            let i = usize::try_from(at.checked_sub(*start)?).ok()?;
            bytes.get(i).copied()
        })
    }
}

impl<R: Read> Read for Tail<R> {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        let mut n = self.inner.read(buf)?;
        // csv recognizes the BOM only on its first buffer. A buffer containing exactly
        // the BOM also looks like EOF after stripping it, so include one data byte if present.
        if self.total == 0 {
            let bom = b"\xef\xbb\xbf";
            while n > 0 && n < buf.len() && bom.starts_with(&buf[..n]) {
                let more = self.inner.read(&mut buf[n..])?;
                if more == 0 {
                    break;
                }
                n += more;
            }
        }
        if n > 0 {
            self.chunks.swap(0, 1);
            let (start, bytes) = &mut self.chunks[1];
            *start = self.total;
            bytes.clear();
            bytes.extend_from_slice(&buf[..n]);
            self.total += n as u64;
        }
        Ok(n)
    }
}

#[cfg(test)]
#[path = "mapping_tests.rs"]
mod tests;

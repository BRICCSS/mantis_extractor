//! Python bindings for Mantis Extractor, built by maturin into
//! `mantis_extractor._core`. Keep this layer thin: matching logic belongs
//! in the core crate.

mod token_array;

use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use mantis_extractor::{
    BuildOptions, CallOptions, CharOffsets, ConceptStore, IndexError, IndexOptions, LoadError,
    Mapping, MappingError, MatchEntry, MatchOptions, RrfFileError, SourceGroup, SourceOptions,
    SpanRules, collect_stopwords, load_mapping, load_rrf_files,
};
use pyo3::buffer::PyBuffer;
use pyo3::exceptions::{PyOSError, PyUserWarning, PyValueError};
use pyo3::prelude::*;
use pyo3::pybacked::PyBackedStr;
use pyo3::types::{PyDict, PySet, PyTuple};
use token_array::{COLUMNS, Codes};

/// One immutable concept match in an original document.
#[pyclass(frozen, get_all, module = "mantis_extractor._core")]
struct ConceptMatch {
    /// Inclusive character offset in the original text.
    start: usize,
    /// Exclusive character offset in the original text.
    end: usize,
    /// Span text before normalization.
    text: String,
    /// Matched vocabulary term after index normalization.
    term: String,
    /// External identifier of the matched concept.
    concept_id: String,
    /// Reported score. Overlap is a raw intersection count and may exceed one.
    similarity: f64,
    /// Whether the vocabulary marks this term as preferred for the concept.
    preferred: bool,
    /// Sorted, distinct categories of the concept.
    categories: Py<PyTuple>,
    /// Name of the source that matched, for Extractor results. None for Matcher results.
    source: Option<String>,
}

impl ConceptMatch {
    fn from_entry(
        py: Python<'_>,
        entry: MatchEntry,
        offsets: &CharOffsets,
        source: Option<&str>,
    ) -> PyResult<Self> {
        let offset = |byte| {
            offsets
                .get(byte)
                .ok_or_else(|| PyValueError::new_err("invalid match offset"))
        };
        let (start, end) = (offset(entry.start)?, offset(entry.end)?);
        Self::at(py, entry, start, end, source)
    }

    /// An entry whose character offsets are already known.
    fn at(
        py: Python<'_>,
        entry: MatchEntry,
        start: usize,
        end: usize,
        source: Option<&str>,
    ) -> PyResult<Self> {
        Ok(Self {
            start,
            end,
            text: entry.span_text,
            term: entry.term,
            concept_id: entry.concept_id,
            similarity: entry.similarity,
            preferred: entry.preferred,
            categories: PyTuple::new(py, entry.categories)?.unbind(),
            source: source.map(str::to_owned),
        })
    }
}

#[pymethods]
impl ConceptMatch {
    /// Alias for categories. For RRF vocabularies these are semantic type identifiers.
    #[getter]
    fn semtypes(&self, py: Python<'_>) -> Py<PyTuple> {
        self.categories.clone_ref(py)
    }

    /// "source:concept_id" for Extractor results; equal to concept_id for Matcher results.
    #[getter]
    fn qualified_id(&self) -> String {
        match &self.source {
            Some(source) => format!("{source}:{}", self.concept_id),
            None => self.concept_id.clone(),
        }
    }

    /// Return a QuickUMLS dictionary with a fresh semtypes set and an integer preferred flag.
    ///
    /// Extractor results add a source key; Matcher results have exactly QuickUMLS's keys.
    fn to_dict<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyDict>> {
        let dict = PyDict::new(py);
        dict.set_item("start", self.start)?;
        dict.set_item("end", self.end)?;
        dict.set_item("ngram", &self.text)?;
        dict.set_item("term", &self.term)?;
        dict.set_item("cui", &self.concept_id)?;
        dict.set_item("similarity", self.similarity)?;
        dict.set_item("semtypes", PySet::new(py, self.categories.bind(py).iter())?)?;
        dict.set_item("preferred", u8::from(self.preferred))?;
        if let Some(source) = &self.source {
            dict.set_item("source", source)?;
        }
        Ok(dict)
    }
}

/// A vocabulary matcher that can be shared across threads.
///
/// Built in memory with from_rrf or from_mapping, or opened from an index file with open. An
/// opened matcher picks up a rebuilt index when reload is called.
#[pyclass(frozen, module = "mantis_extractor._core")]
struct Matcher {
    inner: mantis_extractor::Matcher,
}

/// File and swap errors raise OSError. Invalid or damaged indexes, index formats this library
/// doesn't read, and index limits raise ValueError.
fn index_error(error: IndexError) -> PyErr {
    if error.is_io() {
        PyOSError::new_err(error.to_string())
    } else {
        PyValueError::new_err(error.to_string())
    }
}

fn rrf_error(error: RrfFileError) -> PyErr {
    match error {
        RrfFileError::Io(..) => PyOSError::new_err(error.to_string()),
        RrfFileError::Row(..) => PyValueError::new_err(error.to_string()),
    }
}

/// Read a mapping file, then its data files. A file that can't be read raises OSError; a bad
/// mapping or row raises ValueError, naming the file (and line) but never row text.
fn load_from_mapping(
    path: &Path,
    lowercase: bool,
    normalize_unicode: bool,
) -> PyResult<ConceptStore> {
    let mapping = Mapping::from_file(path).map_err(|error| match error {
        MappingError::Io(..) => PyOSError::new_err(error.to_string()),
        _ => PyValueError::new_err(error.to_string()),
    })?;
    load_mapping(&mapping, lowercase, normalize_unicode).map_err(|error| match error {
        LoadError::Io(..) => PyOSError::new_err(error.to_string()),
        _ => PyValueError::new_err(error.to_string()),
    })
}

fn build_options(language: &str, lowercase: bool, normalize_unicode: bool) -> BuildOptions {
    BuildOptions {
        language: language.to_owned(),
        lowercase,
        normalize_unicode,
    }
}

fn strings<C: FromIterator<String>>(values: &Bound<'_, PyAny>) -> PyResult<C> {
    let invalid =
        |_| PyValueError::new_err("categories and stopwords must be iterables of strings");
    values
        .try_iter()
        .map_err(invalid)?
        .map(|value| value.and_then(|item| item.extract()).map_err(invalid))
        .collect()
}

fn category_filter(
    accepted_categories: Option<&Bound<'_, PyAny>>,
    accepted_semtypes: Option<&Bound<'_, PyAny>>,
) -> PyResult<Option<HashSet<String>>> {
    if accepted_categories.is_some() && accepted_semtypes.is_some() {
        return Err(PyValueError::new_err(
            "supply only one of accepted_categories and accepted_semtypes",
        ));
    }
    accepted_categories
        .or(accepted_semtypes)
        .map(strings)
        .transpose()
}

fn span_rules(
    stopwords: Option<&Bound<'_, PyAny>>,
    stop_at_invalid_middle: bool,
) -> PyResult<SpanRules> {
    Ok(SpanRules {
        stopwords: stopwords
            .map(strings::<Vec<String>>)
            .transpose()?
            .map(collect_stopwords)
            .unwrap_or_default(),
        stop_at_invalid_middle,
        ..Default::default()
    })
}

/// Match groups with character offsets, computed with the GIL released by the caller.
fn char_offsets<'a>(text: &str, entries: impl Iterator<Item = &'a MatchEntry>) -> CharOffsets {
    CharOffsets::for_offsets(text, entries.flat_map(|entry| [entry.start, entry.end]))
}

fn nonnegative_size(value: &Bound<'_, PyAny>) -> PyResult<usize> {
    value.extract().map_err(|_| {
        PyValueError::new_err("size must be a nonnegative integer that fits in a platform index")
    })
}

#[pymethods]
impl Matcher {
    /// Load UTF-8 MRCONSO and MRSTY files and build the index with the GIL released.
    ///
    /// prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
    /// don't change.
    #[staticmethod]
    #[pyo3(signature = (mrconso, mrsty, *, language="ENG", lowercase=false, normalize_unicode=false,
        prefix_filter=true))]
    #[allow(clippy::too_many_arguments)]
    fn from_rrf(
        py: Python<'_>,
        mrconso: PathBuf,
        mrsty: PathBuf,
        language: &str,
        lowercase: bool,
        normalize_unicode: bool,
        prefix_filter: bool,
    ) -> PyResult<Self> {
        let options = build_options(language, lowercase, normalize_unicode);
        let inner = py.detach(|| {
            let store = load_rrf_files(&mrconso, &mrsty, options).map_err(rrf_error)?;
            mantis_extractor::Matcher::new_with(store, &IndexOptions { prefix_filter })
                .map_err(index_error)
        })?;
        Ok(Self { inner })
    }

    /// Load the files a mapping file describes and build the index with the GIL released.
    ///
    /// mapping is a TOML file that names UTF-8 delimited text files and their columns. Paths in
    /// it resolve against its folder. A file that can't be read raises OSError; a bad mapping
    /// or row raises ValueError.
    ///
    /// prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
    /// don't change.
    #[staticmethod]
    #[pyo3(signature = (mapping, *, lowercase=false, normalize_unicode=false, prefix_filter=true))]
    fn from_mapping(
        py: Python<'_>,
        mapping: PathBuf,
        lowercase: bool,
        normalize_unicode: bool,
        prefix_filter: bool,
    ) -> PyResult<Self> {
        let inner = py.detach(|| {
            let store = load_from_mapping(&mapping, lowercase, normalize_unicode)?;
            mantis_extractor::Matcher::new_with(store, &IndexOptions { prefix_filter })
                .map_err(index_error)
        })?;
        Ok(Self { inner })
    }

    /// Open an index built by build_index, with the GIL released.
    ///
    /// path is normally the pointer file. A pointer that records a check of its data file opens
    /// without reading the whole file; validate=True checks the checksum and structure anyway.
    /// Never modify an index data file in place while it is open.
    #[staticmethod]
    #[pyo3(signature = (path, *, validate=false))]
    fn open(py: Python<'_>, path: PathBuf, validate: bool) -> PyResult<Self> {
        let inner = py
            .detach(|| mantis_extractor::Matcher::open(&path, validate))
            .map_err(index_error)?;
        Ok(Self { inner })
    }

    /// Re-read the pointer file and switch to a rebuilt index. Returns whether it changed.
    ///
    /// Matches already running finish on the old index. Matchers built with from_rrf, or opened
    /// from a data file, return False.
    fn reload(&self, py: Python<'_>) -> PyResult<bool> {
        py.detach(|| self.inner.reload()).map_err(index_error)
    }

    /// Match plain text with the GIL released. Each group contains concepts for one span.
    /// Offsets are Python string indices. Supply at most one of the two category filters.
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (text, *, threshold=0.9, similarity_name="jaccard", window=5, min_match_length=3,
        overlapping_criteria="score", accepted_categories=None, accepted_semtypes=None,
        keep_uppercase=false, rank_by_similarity=true, best_match=true, ignore_syntax=false,
        stopwords=None))]
    fn r#match(
        &self,
        py: Python<'_>,
        text: &str,
        threshold: f64,
        similarity_name: &str,
        #[pyo3(from_py_with = nonnegative_size)] window: usize,
        #[pyo3(from_py_with = nonnegative_size)] min_match_length: usize,
        overlapping_criteria: &str,
        accepted_categories: Option<&Bound<'_, PyAny>>,
        accepted_semtypes: Option<&Bound<'_, PyAny>>,
        keep_uppercase: bool,
        rank_by_similarity: bool,
        best_match: bool,
        ignore_syntax: bool,
        stopwords: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<Vec<Vec<ConceptMatch>>> {
        let accepted_categories = category_filter(accepted_categories, accepted_semtypes)?;
        let options = MatchOptions {
            threshold,
            measure: similarity_name.parse().map_err(PyValueError::new_err)?,
            window,
            min_match_length,
            overlapping_criteria: overlapping_criteria
                .parse()
                .map_err(PyValueError::new_err)?,
            accepted_categories,
            keep_uppercase,
            rank_by_similarity,
            best_match,
            ignore_syntax,
            span_rules: span_rules(stopwords, true)?,
        };
        let (groups, offsets) = py
            .detach(|| {
                self.inner.match_text(text, &options).map(|groups| {
                    let offsets = char_offsets(text, groups.iter().flatten());
                    (groups, offsets)
                })
            })
            .map_err(|e| PyValueError::new_err(e.to_string()))?;
        groups
            .into_iter()
            .map(|group| {
                group
                    .into_iter()
                    .map(|entry| ConceptMatch::from_entry(py, entry, &offsets, None))
                    .collect()
            })
            .collect()
    }
}

/// An immutable, loaded vocabulary that several sources and extractors can share.
///
/// Built in memory with from_rrf or from_mapping, or opened from an index file with open.
/// reload switches every source that uses the vocabulary to a rebuilt index.
#[pyclass(frozen, module = "mantis_extractor._core")]
struct Vocabulary {
    inner: Arc<mantis_extractor::Vocabulary>,
}

#[pymethods]
impl Vocabulary {
    /// Load UTF-8 MRCONSO and MRSTY files and build the index with the GIL released.
    ///
    /// prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
    /// don't change.
    #[staticmethod]
    #[pyo3(signature = (mrconso, mrsty, *, language="ENG", lowercase=false, normalize_unicode=false,
        prefix_filter=true))]
    #[allow(clippy::too_many_arguments)]
    fn from_rrf(
        py: Python<'_>,
        mrconso: PathBuf,
        mrsty: PathBuf,
        language: &str,
        lowercase: bool,
        normalize_unicode: bool,
        prefix_filter: bool,
    ) -> PyResult<Self> {
        let options = build_options(language, lowercase, normalize_unicode);
        let inner = py.detach(|| {
            let store = load_rrf_files(&mrconso, &mrsty, options).map_err(rrf_error)?;
            mantis_extractor::Vocabulary::new_with(store, &IndexOptions { prefix_filter })
                .map_err(index_error)
        })?;
        Ok(Self {
            inner: Arc::new(inner),
        })
    }

    /// Load the files a mapping file describes and build the index with the GIL released.
    ///
    /// mapping is a TOML file that names UTF-8 delimited text files and their columns. Paths in
    /// it resolve against its folder. A file that can't be read raises OSError; a bad mapping
    /// or row raises ValueError.
    ///
    /// prefix_filter=False leaves out the data that speeds up matching at high thresholds. Results
    /// don't change.
    #[staticmethod]
    #[pyo3(signature = (mapping, *, lowercase=false, normalize_unicode=false, prefix_filter=true))]
    fn from_mapping(
        py: Python<'_>,
        mapping: PathBuf,
        lowercase: bool,
        normalize_unicode: bool,
        prefix_filter: bool,
    ) -> PyResult<Self> {
        let inner = py.detach(|| {
            let store = load_from_mapping(&mapping, lowercase, normalize_unicode)?;
            mantis_extractor::Vocabulary::new_with(store, &IndexOptions { prefix_filter })
                .map_err(index_error)
        })?;
        Ok(Self {
            inner: Arc::new(inner),
        })
    }

    /// Open an index built by build_index, with the GIL released.
    ///
    /// path is normally the pointer file. A pointer that records a check of its data file opens
    /// without reading the whole file; validate=True checks the checksum and structure anyway.
    /// Never modify an index data file in place while it is open.
    #[staticmethod]
    #[pyo3(signature = (path, *, validate=false))]
    fn open(py: Python<'_>, path: PathBuf, validate: bool) -> PyResult<Self> {
        let inner = py
            .detach(|| mantis_extractor::Vocabulary::open(&path, validate))
            .map_err(index_error)?;
        Ok(Self {
            inner: Arc::new(inner),
        })
    }

    /// Re-read the pointer file and switch to a rebuilt index, with the GIL released. Returns
    /// whether it changed.
    ///
    /// Every source using this vocabulary sees the new index. Matches already running finish
    /// on the old one. Vocabularies built with from_rrf, or opened from a data file, return
    /// False.
    fn reload(&self, py: Python<'_>) -> PyResult<bool> {
        py.detach(|| self.inner.reload()).map_err(index_error)
    }

    /// The source name stored in the index, or None. Vocabularies built with from_rrf have none.
    #[getter]
    fn source_name(&self) -> Option<String> {
        self.inner.source_name()
    }

    /// Private, for tests: whether the current index holds the prefix filter's data.
    fn _prefix_filter(&self) -> bool {
        self.inner.prefix_filter()
    }

    /// For the spaCy component: the current index's data file size and body checksum, or
    /// None for a vocabulary built in memory. Two different builds give different values.
    fn _identity(&self) -> Option<(u64, u32)> {
        self.inner
            .info()
            .map(|info| (info.file_size, info.checksum))
    }
}

/// A named vocabulary with its own matching settings, for an Extractor.
///
/// name defaults to the vocabulary's stored source name. Names use only A-Z, a-z, 0-9, '_', '-'
/// and '.', and are checked when the Extractor is built, as are the options.
#[pyclass(frozen, module = "mantis_extractor._core")]
struct Source {
    inner: mantis_extractor::Source,
    /// The Python object passed in, so the vocabulary property returns that same object.
    vocabulary: Py<Vocabulary>,
}

#[pymethods]
impl Source {
    #[new]
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (vocabulary, name=None, *, threshold=0.9, similarity_name="jaccard",
        window=5, min_match_length=3, overlapping_criteria="score", accepted_categories=None,
        accepted_semtypes=None, keep_uppercase=false, rank_by_similarity=true))]
    fn new(
        vocabulary: Bound<'_, Vocabulary>,
        name: Option<String>,
        threshold: f64,
        similarity_name: &str,
        #[pyo3(from_py_with = nonnegative_size)] window: usize,
        #[pyo3(from_py_with = nonnegative_size)] min_match_length: usize,
        overlapping_criteria: &str,
        accepted_categories: Option<&Bound<'_, PyAny>>,
        accepted_semtypes: Option<&Bound<'_, PyAny>>,
        keep_uppercase: bool,
        rank_by_similarity: bool,
    ) -> PyResult<Self> {
        let options = SourceOptions {
            threshold,
            measure: similarity_name.parse().map_err(PyValueError::new_err)?,
            window,
            min_match_length,
            overlapping_criteria: overlapping_criteria
                .parse()
                .map_err(PyValueError::new_err)?,
            accepted_categories: category_filter(accepted_categories, accepted_semtypes)?,
            keep_uppercase,
            rank_by_similarity,
        };
        Ok(Self {
            inner: mantis_extractor::Source {
                name,
                vocabulary: Arc::clone(&vocabulary.get().inner),
                options,
            },
            vocabulary: vocabulary.unbind(),
        })
    }

    /// The name given, else the vocabulary's stored source name, else None.
    #[getter]
    fn name(&self) -> Option<String> {
        self.inner
            .name
            .clone()
            .or_else(|| self.inner.vocabulary.source_name())
    }

    /// The vocabulary this source matches against: the same object that was passed in.
    #[getter]
    fn vocabulary(&self, py: Python<'_>) -> Py<Vocabulary> {
        self.vocabulary.clone_ref(py)
    }
}

/// Several sources over one tokenization. Immutable and safe to share across threads.
///
/// Results are each source's groups, in source order. With best_match, overlaps are resolved
/// within each source, or across sources with cross_source: "score" (every source must use the
/// same similarity), "length" or "source_order". Ties go to the earlier source.
///
/// An Extractor with no sources is allowed and matches nothing; creating one emits a
/// UserWarning, which the standard warnings filters can silence.
#[pyclass(frozen, module = "mantis_extractor._core")]
struct Extractor {
    inner: mantis_extractor::Extractor,
}

#[pymethods]
impl Extractor {
    #[new]
    #[pyo3(signature = (sources, *, stopwords=None, cross_source=None,
        stop_at_invalid_middle=true))]
    fn new(
        py: Python<'_>,
        sources: Vec<PyRef<'_, Source>>,
        stopwords: Option<&Bound<'_, PyAny>>,
        cross_source: Option<&str>,
        stop_at_invalid_middle: bool,
    ) -> PyResult<Self> {
        if sources.is_empty() {
            // Like spaCy, report a problem the user should see with warnings.warn, not logging.
            PyErr::warn(
                py,
                &py.get_type::<PyUserWarning>(),
                c"Extractor has no sources; it will match nothing",
                1,
            )?;
        }
        let cross_source = cross_source
            .map(str::parse)
            .transpose()
            .map_err(PyValueError::new_err)?;
        let inner = sources
            .iter()
            .fold(mantis_extractor::Extractor::builder(), |builder, source| {
                builder.source(source.inner.clone())
            })
            .span_rules(span_rules(stopwords, stop_at_invalid_middle)?)
            .cross_source(cross_source)
            .build()
            .map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(Self { inner })
    }

    /// Source names in declaration order.
    #[getter]
    fn source_names<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyTuple>> {
        PyTuple::new(py, self.inner.source_names())
    }

    /// Match plain text with every source, with the GIL released once for all of them.
    ///
    /// Each group holds one source's concepts for one span; entries carry source and
    /// qualified_id. Offsets are Python string indices.
    #[pyo3(signature = (text, *, best_match=true, ignore_syntax=false))]
    fn r#match(
        &self,
        py: Python<'_>,
        text: &str,
        best_match: bool,
        ignore_syntax: bool,
    ) -> PyResult<Vec<Vec<ConceptMatch>>> {
        let call = CallOptions {
            best_match,
            ignore_syntax,
        };
        let (groups, offsets) = py
            .detach(|| {
                self.inner.match_text(text, &call).map(|groups| {
                    let offsets = char_offsets(text, groups.iter().flat_map(|g| &g.entries));
                    (groups, offsets)
                })
            })
            .map_err(|e| PyValueError::new_err(e.to_string()))?;
        groups
            .into_iter()
            .map(|group| {
                let source = self.inner.source_name(group.source);
                group
                    .entries
                    .into_iter()
                    .map(|entry| ConceptMatch::from_entry(py, entry, &offsets, source))
                    .collect()
            })
            .collect()
    }

    /// Private, for the spaCy component: match one document given as a token array.
    ///
    /// tokens is a 2-D, C-contiguous uint64 buffer with one row per token and _TOKEN_COLUMNS
    /// columns: IDX, LENGTH, IS_PUNCT, IS_SPACE, IS_BRACKET, LIKE_NUM, IS_STOP, POS, LEMMA.
    /// pos gives the POS values of ADP, DET and CONJ; negations pairs each negation word's
    /// lemma value with the word. Returns (first token, end token, group) triples, with end
    /// exclusive.
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (text, tokens, pos, negations, *, use_is_stop, best_match=true,
        ignore_syntax=false))]
    fn _match_token_array(
        &self,
        py: Python<'_>,
        text: PyBackedStr,
        tokens: &Bound<'_, PyAny>,
        pos: [u64; 3],
        negations: Vec<(u64, String)>,
        use_is_stop: bool,
        best_match: bool,
        ignore_syntax: bool,
    ) -> PyResult<Vec<TokenGroup>> {
        let docs = vec![(text, token_rows(tokens)?)];
        let codes = Codes {
            pos,
            negations,
            use_is_stop,
        };
        let call = CallOptions {
            best_match,
            ignore_syntax,
        };
        let mut results = self.match_arrays(py, docs, &codes, &call)?;
        Ok(results.pop().unwrap_or_default())
    }

    /// Private, for the spaCy component: _match_token_array for several documents, given as
    /// (text, tokens) pairs, with the GIL released once for all of them.
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (docs, pos, negations, *, use_is_stop, best_match=true,
        ignore_syntax=false))]
    fn _match_token_arrays(
        &self,
        py: Python<'_>,
        docs: Vec<(PyBackedStr, Bound<'_, PyAny>)>,
        pos: [u64; 3],
        negations: Vec<(u64, String)>,
        use_is_stop: bool,
        best_match: bool,
        ignore_syntax: bool,
    ) -> PyResult<Vec<Vec<TokenGroup>>> {
        let docs = docs
            .into_iter()
            .map(|(text, tokens)| Ok((text, token_rows(&tokens)?)))
            .collect::<PyResult<Vec<_>>>()?;
        let codes = Codes {
            pos,
            negations,
            use_is_stop,
        };
        let call = CallOptions {
            best_match,
            ignore_syntax,
        };
        self.match_arrays(py, docs, &codes, &call)
    }
}

/// One group for the spaCy component: first token, end token (exclusive) and the entries.
type TokenGroup = (usize, usize, Vec<ConceptMatch>);

/// Copy a 2-D uint64 token array; the copy lets matching run without the GIL.
fn token_rows(tokens: &Bound<'_, PyAny>) -> PyResult<Vec<u64>> {
    let invalid = || {
        PyValueError::new_err(format!(
            "tokens must be a 2-D, C-contiguous uint64 array with {COLUMNS} columns"
        ))
    };
    let buffer = PyBuffer::<u64>::get(tokens).map_err(|_| invalid())?;
    let shape = buffer.shape();
    let rows_ok = match shape {
        [_, columns] => *columns == COLUMNS,
        // A Doc with no tokens can give an empty array of any shape.
        _ => buffer.item_count() == 0,
    };
    if !rows_ok || !buffer.is_c_contiguous() {
        return Err(invalid());
    }
    buffer.to_vec(tokens.py())
}

/// Where a group's byte range starts and ends, as token indices.
fn token_span(
    tokens: &[mantis_extractor::Token<'_>],
    group: &SourceGroup,
) -> Option<(usize, usize)> {
    let entry = group.entries.first()?;
    let first = tokens
        .binary_search_by_key(&entry.start, |t| t.start)
        .ok()?;
    let last = tokens.binary_search_by_key(&entry.end, |t| t.end).ok()?;
    Some((first, last + 1))
}

impl Extractor {
    fn match_arrays(
        &self,
        py: Python<'_>,
        docs: Vec<(PyBackedStr, Vec<u64>)>,
        codes: &Codes,
        call: &CallOptions,
    ) -> PyResult<Vec<Vec<TokenGroup>>> {
        type Found = Vec<(usize, usize, usize, usize, SourceGroup)>;
        let found: Vec<Found> = py
            .detach(|| {
                docs.iter()
                    .map(|(text, rows)| {
                        let decoded = token_array::decode(text, rows, codes)?;
                        let groups = self
                            .inner
                            .match_tokens(text, &decoded.tokens, call)
                            .map_err(|e| e.to_string())?;
                        groups
                            .into_iter()
                            .map(|group| {
                                let (first, end) = token_span(&decoded.tokens, &group)
                                    .ok_or("match does not align with tokens")?;
                                Ok((
                                    first,
                                    end,
                                    decoded.char_starts[first],
                                    decoded.char_ends[end - 1],
                                    group,
                                ))
                            })
                            .collect::<Result<Found, String>>()
                    })
                    .collect::<Result<Vec<Found>, String>>()
            })
            .map_err(PyValueError::new_err)?;
        found
            .into_iter()
            .map(|groups| {
                groups
                    .into_iter()
                    .map(|(first, end, start_char, end_char, group)| {
                        let source = self.inner.source_name(group.source);
                        let entries = group
                            .entries
                            .into_iter()
                            .map(|entry| ConceptMatch::at(py, entry, start_char, end_char, source))
                            .collect::<PyResult<_>>()?;
                        Ok((first, end, entries))
                    })
                    .collect()
            })
            .collect()
    }
}

/// Build an index from UTF-8 MRCONSO and MRSTY files and swap it in at output, with the GIL
/// released.
///
/// output is the pointer file; the data file is written beside it. The swap uses Rust's
/// rename, never os.replace. Older data files of the same pointer are deleted, except the one
/// that was replaced. source_name may use only A-Z, a-z, 0-9, '_', '-' and '.', and is checked
/// before the files are read.
///
/// prefix_filter=False leaves out the data that speeds up matching at high thresholds, for a
/// smaller file. Results don't change.
#[pyfunction]
#[pyo3(signature = (mrconso, mrsty, output, *, language="ENG", lowercase=false,
    normalize_unicode=false, source_name=None, prefix_filter=true))]
#[allow(clippy::too_many_arguments)]
fn build_index(
    py: Python<'_>,
    mrconso: PathBuf,
    mrsty: PathBuf,
    output: PathBuf,
    language: &str,
    lowercase: bool,
    normalize_unicode: bool,
    source_name: Option<String>,
    prefix_filter: bool,
) -> PyResult<()> {
    // Fail before loading a large vocabulary.
    if let Some(name) = &source_name {
        mantis_extractor::check_source_name(name).map_err(index_error)?;
    }
    let options = build_options(language, lowercase, normalize_unicode);
    py.detach(|| {
        let store = load_rrf_files(&mrconso, &mrsty, options).map_err(rrf_error)?;
        let options = IndexOptions { prefix_filter };
        mantis_extractor::build_index_with(&store, &output, source_name.as_deref(), &options)
            .map_err(index_error)
    })?;
    Ok(())
}

/// Build an index file from the files a mapping file describes, with the GIL released.
///
/// output is the pointer file; the data file is written beside it, as with build_index.
/// source_name is checked, and the mapping read and checked, before any data file is read. A
/// file that can't be read raises OSError; a bad mapping, row or name raises ValueError.
/// prefix_filter is as for build_index.
#[pyfunction]
#[pyo3(signature = (mapping, output, *, lowercase=false, normalize_unicode=false,
    source_name=None, prefix_filter=true))]
#[allow(clippy::too_many_arguments)]
fn build_index_from_mapping(
    py: Python<'_>,
    mapping: PathBuf,
    output: PathBuf,
    lowercase: bool,
    normalize_unicode: bool,
    source_name: Option<String>,
    prefix_filter: bool,
) -> PyResult<()> {
    // Fail before loading a large vocabulary.
    if let Some(name) = &source_name {
        mantis_extractor::check_source_name(name).map_err(index_error)?;
    }
    py.detach(|| {
        let store = load_from_mapping(&mapping, lowercase, normalize_unicode)?;
        let options = IndexOptions { prefix_filter };
        mantis_extractor::build_index_with(&store, &output, source_name.as_deref(), &options)
            .map_err(index_error)
    })?;
    Ok(())
}

/// Fully check an index (checksum and structure) with the GIL released, and record the check.
///
/// path may be a pointer file or a data file. With pointer, also write a pointer file there
/// that names the checked data file, so later opens of a copied or downloaded data file are
/// fast.
#[pyfunction]
#[pyo3(signature = (path, *, pointer=None))]
fn validate_index(py: Python<'_>, path: PathBuf, pointer: Option<PathBuf>) -> PyResult<()> {
    py.detach(|| mantis_extractor::validate_index(&path, pointer.as_deref()))
        .map_err(index_error)?;
    Ok(())
}

/// The `mantis_extractor._core` extension module.
#[pymodule]
mod _core {
    use pyo3::prelude::*;

    #[pymodule_export]
    use super::{
        ConceptMatch, Extractor, Matcher, Source, Vocabulary, build_index,
        build_index_from_mapping, validate_index,
    };

    /// The index format this library writes. It is separate from version(): a new library version
    /// opens existing indexes unless the index format changed.
    #[pymodule_export]
    const INDEX_FORMAT_VERSION: u32 = mantis_extractor::INDEX_FORMAT_VERSION;

    /// Private, for tests: the core's default threshold, which the signatures above repeat.
    #[pymodule_export]
    const _DEFAULT_THRESHOLD: f64 = mantis_extractor::DEFAULT_THRESHOLD;

    /// The core's default for prefix_filter, which the signatures above repeat.
    #[pymodule_export]
    const _DEFAULT_PREFIX_FILTER: bool = mantis_extractor::DEFAULT_PREFIX_FILTER;

    /// Private, for the spaCy component: the number of columns of a token array.
    #[pymodule_export]
    const _TOKEN_COLUMNS: usize = super::COLUMNS;

    /// Private, for the spaCy component: the lemmas the span rules treat as negations
    /// (reference §5a). The component passes their spaCy hashes to the token-array methods.
    #[pyfunction]
    fn _negation_words() -> Vec<&'static str> {
        mantis_extractor::QUICKUMLS_NEGATIONS.to_vec()
    }

    /// Return the version of the Rust core library.
    #[pyfunction]
    fn version() -> &'static str {
        mantis_extractor::VERSION
    }
}

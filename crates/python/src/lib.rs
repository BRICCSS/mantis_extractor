//! Python bindings for Speed Metal Oxide, built by maturin into
//! `speed_metal_oxide._core`. Keep this layer thin: matching logic belongs
//! in the core crate.

use std::collections::HashSet;
use std::path::PathBuf;
use std::sync::Arc;

use pyo3::exceptions::{PyOSError, PyUserWarning, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PySet, PyTuple};
use speed_metal_oxide::{
    BuildOptions, CallOptions, CharOffsets, IndexError, MatchEntry, MatchOptions, RrfFileError,
    SourceOptions, SpanRules, collect_stopwords, load_rrf_files,
};

/// One immutable concept match in an original document.
#[pyclass(frozen, get_all, module = "speed_metal_oxide._core")]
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
        Ok(Self {
            start: offset(entry.start)?,
            end: offset(entry.end)?,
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
/// Built in memory with from_rrf, or opened from an index file with open. An opened matcher
/// picks up a rebuilt index when reload is called.
#[pyclass(frozen, module = "speed_metal_oxide._core")]
struct Matcher {
    inner: speed_metal_oxide::Matcher,
}

/// File and swap errors raise OSError; invalid, damaged or wrong-version indexes and format
/// limits raise ValueError.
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

fn span_rules(stopwords: Option<&Bound<'_, PyAny>>) -> PyResult<SpanRules> {
    Ok(SpanRules {
        stopwords: stopwords
            .map(strings::<Vec<String>>)
            .transpose()?
            .map(collect_stopwords)
            .unwrap_or_default(),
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
    #[staticmethod]
    #[pyo3(signature = (mrconso, mrsty, *, language="ENG", lowercase=false, normalize_unicode=false))]
    fn from_rrf(
        py: Python<'_>,
        mrconso: PathBuf,
        mrsty: PathBuf,
        language: &str,
        lowercase: bool,
        normalize_unicode: bool,
    ) -> PyResult<Self> {
        let options = build_options(language, lowercase, normalize_unicode);
        let inner = py.detach(|| {
            let store = load_rrf_files(&mrconso, &mrsty, options).map_err(rrf_error)?;
            speed_metal_oxide::Matcher::new(store).map_err(index_error)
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
            .detach(|| speed_metal_oxide::Matcher::open(&path, validate))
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
    #[pyo3(signature = (text, *, threshold=0.7, similarity_name="jaccard", window=5, min_match_length=3,
        overlapping_criteria="score", accepted_categories=None, accepted_semtypes=None,
        keep_uppercase=false, best_match=true, ignore_syntax=false, stopwords=None))]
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
            best_match,
            ignore_syntax,
            span_rules: span_rules(stopwords)?,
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
/// Built in memory with from_rrf, or opened from an index file with open. reload switches every
/// source that uses the vocabulary to a rebuilt index.
#[pyclass(frozen, module = "speed_metal_oxide._core")]
struct Vocabulary {
    inner: Arc<speed_metal_oxide::Vocabulary>,
}

#[pymethods]
impl Vocabulary {
    /// Load UTF-8 MRCONSO and MRSTY files and build the index with the GIL released.
    #[staticmethod]
    #[pyo3(signature = (mrconso, mrsty, *, language="ENG", lowercase=false, normalize_unicode=false))]
    fn from_rrf(
        py: Python<'_>,
        mrconso: PathBuf,
        mrsty: PathBuf,
        language: &str,
        lowercase: bool,
        normalize_unicode: bool,
    ) -> PyResult<Self> {
        let options = build_options(language, lowercase, normalize_unicode);
        let inner = py.detach(|| {
            let store = load_rrf_files(&mrconso, &mrsty, options).map_err(rrf_error)?;
            speed_metal_oxide::Vocabulary::new(store).map_err(index_error)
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
            .detach(|| speed_metal_oxide::Vocabulary::open(&path, validate))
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
}

/// A named vocabulary with its own matching settings, for an Extractor.
///
/// name defaults to the vocabulary's stored source name. Names use only A-Z, a-z, 0-9, '_', '-'
/// and '.', and are checked when the Extractor is built, as are the options.
#[pyclass(frozen, module = "speed_metal_oxide._core")]
struct Source {
    inner: speed_metal_oxide::Source,
    /// The Python object passed in, so the vocabulary property returns that same object.
    vocabulary: Py<Vocabulary>,
}

#[pymethods]
impl Source {
    #[new]
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (vocabulary, name=None, *, threshold=0.7, similarity_name="jaccard",
        window=5, min_match_length=3, overlapping_criteria="score", accepted_categories=None,
        accepted_semtypes=None, keep_uppercase=false))]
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
        };
        Ok(Self {
            inner: speed_metal_oxide::Source {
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
#[pyclass(frozen, module = "speed_metal_oxide._core")]
struct Extractor {
    inner: speed_metal_oxide::Extractor,
}

#[pymethods]
impl Extractor {
    #[new]
    #[pyo3(signature = (sources, *, stopwords=None, cross_source=None))]
    fn new(
        py: Python<'_>,
        sources: Vec<PyRef<'_, Source>>,
        stopwords: Option<&Bound<'_, PyAny>>,
        cross_source: Option<&str>,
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
            .fold(
                speed_metal_oxide::Extractor::builder(),
                |builder, source| builder.source(source.inner.clone()),
            )
            .span_rules(span_rules(stopwords)?)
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
}

/// Build an index from UTF-8 MRCONSO and MRSTY files and swap it in at output, with the GIL
/// released.
///
/// output is the pointer file; the data file is written beside it. The swap uses Rust's
/// rename, never os.replace. Older data files of the same pointer are deleted, except the one
/// that was replaced. source_name may use only A-Z, a-z, 0-9, '_', '-' and '.', and is checked
/// before the files are read.
#[pyfunction]
#[pyo3(signature = (mrconso, mrsty, output, *, language="ENG", lowercase=false,
    normalize_unicode=false, source_name=None))]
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
) -> PyResult<()> {
    // Fail before loading a large vocabulary.
    if let Some(name) = &source_name {
        speed_metal_oxide::check_source_name(name).map_err(index_error)?;
    }
    let options = build_options(language, lowercase, normalize_unicode);
    py.detach(|| {
        let store = load_rrf_files(&mrconso, &mrsty, options).map_err(rrf_error)?;
        speed_metal_oxide::build_index(&store, &output, source_name.as_deref()).map_err(index_error)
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
    py.detach(|| speed_metal_oxide::validate_index(&path, pointer.as_deref()))
        .map_err(index_error)?;
    Ok(())
}

/// The `speed_metal_oxide._core` extension module.
#[pymodule]
mod _core {
    use pyo3::prelude::*;

    #[pymodule_export]
    use super::{
        ConceptMatch, Extractor, Matcher, Source, Vocabulary, build_index, validate_index,
    };

    /// Return the version of the Rust core library.
    #[pyfunction]
    fn version() -> &'static str {
        speed_metal_oxide::VERSION
    }
}

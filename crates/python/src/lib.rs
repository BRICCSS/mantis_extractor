//! Python bindings for Speed Metal Oxide, built by maturin into
//! `speed_metal_oxide._core`. Keep this layer thin: matching logic belongs
//! in the core crate.

use std::path::PathBuf;

use pyo3::exceptions::{PyOSError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PySet, PyTuple};
use speed_metal_oxide::{
    BuildOptions, CharOffsets, MatchEntry, MatchOptions, RrfFileError, SpanRules,
    collect_stopwords, load_rrf_files,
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
}

impl ConceptMatch {
    fn from_entry(py: Python<'_>, entry: MatchEntry, offsets: &CharOffsets) -> PyResult<Self> {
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

    /// Return a QuickUMLS dictionary with a fresh semtypes set and an integer preferred flag.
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
        Ok(dict)
    }
}

/// An immutable, in-memory vocabulary matcher that can be shared across threads.
#[pyclass(frozen, module = "speed_metal_oxide._core")]
struct Matcher {
    inner: speed_metal_oxide::Matcher,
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
        let options = BuildOptions {
            language: language.to_owned(),
            lowercase,
            normalize_unicode,
        };
        let inner = py
            .detach(|| {
                load_rrf_files(&mrconso, &mrsty, options).map(speed_metal_oxide::Matcher::new)
            })
            .map_err(|e| match e {
                RrfFileError::Io(..) => PyOSError::new_err(e.to_string()),
                RrfFileError::Row(..) => PyValueError::new_err(e.to_string()),
            })?;
        Ok(Self { inner })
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
        if accepted_categories.is_some() && accepted_semtypes.is_some() {
            return Err(PyValueError::new_err(
                "supply only one of accepted_categories and accepted_semtypes",
            ));
        }
        let options = MatchOptions {
            threshold,
            measure: similarity_name.parse().map_err(PyValueError::new_err)?,
            window,
            min_match_length,
            overlapping_criteria: overlapping_criteria
                .parse()
                .map_err(PyValueError::new_err)?,
            accepted_categories: accepted_categories
                .or(accepted_semtypes)
                .map(strings)
                .transpose()?,
            keep_uppercase,
            best_match,
            ignore_syntax,
            span_rules: SpanRules {
                stopwords: stopwords
                    .map(strings::<Vec<String>>)
                    .transpose()?
                    .map(collect_stopwords)
                    .unwrap_or_default(),
                ..Default::default()
            },
        };
        let (groups, offsets) = py
            .detach(|| {
                self.inner.match_text(text, &options).map(|groups| {
                    let bytes = groups
                        .iter()
                        .flatten()
                        .flat_map(|entry| [entry.start, entry.end]);
                    let offsets = CharOffsets::for_offsets(text, bytes);
                    (groups, offsets)
                })
            })
            .map_err(|e| PyValueError::new_err(e.to_string()))?;
        groups
            .into_iter()
            .map(|group| {
                group
                    .into_iter()
                    .map(|entry| ConceptMatch::from_entry(py, entry, &offsets))
                    .collect()
            })
            .collect()
    }
}

/// The `speed_metal_oxide._core` extension module.
#[pymodule]
mod _core {
    use pyo3::prelude::*;

    #[pymodule_export]
    use super::{ConceptMatch, Matcher};

    /// Return the version of the Rust core library.
    #[pyfunction]
    fn version() -> &'static str {
        speed_metal_oxide::VERSION
    }
}

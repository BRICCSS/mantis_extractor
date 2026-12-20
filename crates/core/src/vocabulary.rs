//! A loaded vocabulary: one index, built in memory or opened from a file, that matchers and
//! extractors share.

use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError, RwLock};

use crate::index::{Index, IndexError, info_of, open_index, reopen_index};
use crate::{BuildOptions, ConceptStore, IndexInfo, IndexOptions, RetrievalAlgorithm};

/// One vocabulary and its candidate index, built in memory or opened from an index file.
///
/// Both paths read the same byte layout through the same code. A vocabulary is immutable except
/// for [`reload`](Vocabulary::reload), and is safe to share between threads, matchers and
/// extractors, normally as `Arc<Vocabulary>`. A reload switches every user of the vocabulary to
/// the rebuilt index; matching calls that are already running finish on the index they started
/// with.
///
/// Candidates are found with [`RetrievalAlgorithm::Auto`] unless
/// [`Vocabulary::with_retrieval`] chooses another. Every algorithm gives the same results.
pub struct Vocabulary {
    index: RwLock<Arc<Index>>,
    origin: Option<Origin>,
    retrieval: RetrievalAlgorithm,
}

/// Where a vocabulary opened from a file came from.
struct Origin {
    /// The pointer file, when opened through one. Only these can reload.
    pointer: Option<PathBuf>,
    validate: bool,
    /// The data file in use. The lock also serializes reloads.
    data_file: Mutex<PathBuf>,
}

/// The index and retrieval algorithm one matching call uses from start to finish.
pub(crate) struct Snapshot {
    pub(crate) index: Arc<Index>,
    pub(crate) retrieval: RetrievalAlgorithm,
}

impl Vocabulary {
    /// Build the retrieval index for a loaded vocabulary in memory.
    ///
    /// # Errors
    ///
    /// [`IndexError::Limit`] if the vocabulary exceeds a limit of the index format: more than
    /// [`crate::MAX_TERMS`] distinct normalized terms, [`crate::MAX_CONCEPTS`] concepts or
    /// [`crate::MAX_CATEGORIES`] categories.
    pub fn new(store: ConceptStore) -> Result<Self, IndexError> {
        Self::new_with(store, &IndexOptions::default())
    }

    /// [`Vocabulary::new`] with a choice of what the index stores. Results don't change.
    ///
    /// # Errors
    ///
    /// As for [`Vocabulary::new`].
    pub fn new_with(store: ConceptStore, options: &IndexOptions) -> Result<Self, IndexError> {
        Ok(Self::from_index(Index::from_store(&store, options)?, None))
    }

    /// Open an index file built by [`build_index`](crate::build_index).
    ///
    /// `path` is normally the pointer file. A pointer whose record of the last full check
    /// matches its data file is trusted: only the header and section table are checked, and
    /// every read stays bounds-checked. Otherwise, or with `validate`, the checksum and the
    /// whole structure are checked first. `path` may also be a data file, which has no record
    /// and is always fully checked; such a vocabulary can't [`reload`](Vocabulary::reload).
    ///
    /// The data file is memory-mapped and shared with every other process that opens it.
    /// **Never modify an index data file in place** (for example by copying over it) while any
    /// process has it open: that is undefined behavior. Rebuild with
    /// [`build_index`](crate::build_index), which writes a new data file and swaps the pointer.
    pub fn open(path: impl AsRef<Path>, validate: bool) -> Result<Self, IndexError> {
        let opened = open_index(path.as_ref(), validate)?;
        let origin = Origin {
            pointer: opened.pointer,
            validate,
            data_file: Mutex::new(opened.data_file),
        };
        Ok(Self::from_index(opened.index, Some(origin)))
    }

    /// A vocabulary over an index already in memory, with nothing to reload.
    #[cfg(test)]
    pub(crate) fn in_memory(index: Index) -> Self {
        Self::from_index(index, None)
    }

    fn from_index(index: Index, origin: Option<Origin>) -> Self {
        Self {
            index: RwLock::new(Arc::new(index)),
            origin,
            retrieval: RetrievalAlgorithm::default(),
        }
    }

    /// Use this retrieval algorithm for every later match. Results don't change; only speed
    /// does.
    #[must_use]
    pub fn with_retrieval(mut self, retrieval: RetrievalAlgorithm) -> Self {
        self.retrieval = retrieval;
        self
    }

    /// The retrieval algorithm matches against this vocabulary use.
    pub fn retrieval(&self) -> RetrievalAlgorithm {
        self.retrieval
    }

    /// Re-read the pointer file and switch to the data file it names, if that changed.
    ///
    /// Returns whether the index changed. A vocabulary built in memory, or opened from a data
    /// file directly, has nothing to reload and returns `false`. Calls already matching finish
    /// on the old index, which is released when the last of them returns.
    pub fn reload(&self) -> Result<bool, IndexError> {
        let Some(Origin {
            pointer: Some(pointer),
            validate,
            data_file,
        }) = &self.origin
        else {
            return Ok(false);
        };
        let mut data_file = data_file.lock().unwrap_or_else(PoisonError::into_inner);
        let Some((index, new_file)) = reopen_index(pointer, &data_file, *validate)? else {
            return Ok(false);
        };
        *self.index.write().unwrap_or_else(PoisonError::into_inner) = Arc::new(index);
        *data_file = new_file;
        Ok(true)
    }

    /// The normalization settings the current index was built with (R8.4).
    pub fn build_options(&self) -> BuildOptions {
        self.current().options().clone()
    }

    /// Whether the current index holds data for the prefix filter
    /// ([`IndexOptions::prefix_filter`]).
    pub fn prefix_filter(&self) -> bool {
        self.current().filter().is_some()
    }

    /// The source name stored in the current index, if it was built with one. A vocabulary
    /// built in memory has none.
    pub fn source_name(&self) -> Option<String> {
        self.current().header().source_name.clone()
    }

    /// The header of the current index and its data file, for a vocabulary opened from a file.
    /// A vocabulary built in memory returns `None`.
    pub fn info(&self) -> Option<IndexInfo> {
        let origin = self.origin.as_ref()?;
        let data_file = origin
            .data_file
            .lock()
            .unwrap_or_else(PoisonError::into_inner);
        Some(info_of(&self.current(), &data_file))
    }

    fn current(&self) -> Arc<Index> {
        Arc::clone(&self.index.read().unwrap_or_else(PoisonError::into_inner))
    }

    /// The index to use for one whole matching call.
    pub(crate) fn snapshot(&self) -> Snapshot {
        Snapshot {
            index: self.current(),
            retrieval: self.retrieval,
        }
    }
}

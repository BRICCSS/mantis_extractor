//! The logical index shared by every candidate format, and exact CPMerge-style retrieval over it.
//!
//! Every format stores the same arrays, so the comparison is about the container, not the
//! layout. Term IDs are assigned in (trigram multiset size, term text) order, so the terms of one
//! size form a contiguous ID range and each posting list, sorted by ID, is also sorted by size.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use serde::{Deserialize, Serialize};
use speed_metal_oxide::{ConceptStore, Measure};

/// Version of the evaluation layouts. Bumped when any layout changes.
pub const FORMAT_VERSION: u32 = 1;

/// Errors from opening or reading an index. Messages never contain index or query text.
#[derive(Debug)]
pub enum Error {
    /// The file could not be read.
    Io(std::io::ErrorKind),
    /// The file is not a valid index of this format and version.
    Invalid(&'static str),
    /// The underlying library reported an error (kind only).
    Library(String),
}

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Io(kind) => write!(f, "I/O error: {kind:?}"),
            Self::Invalid(what) => write!(f, "invalid index: {what}"),
            Self::Library(what) => write!(f, "library error: {what}"),
        }
    }
}

impl std::error::Error for Error {}

impl From<std::io::Error> for Error {
    fn from(e: std::io::Error) -> Self {
        Self::Io(e.kind())
    }
}

pub type Result<T> = std::result::Result<T, Error>;

/// Build settings and identity recorded in every index (the D4 header requirements).
#[derive(
    Clone,
    Debug,
    PartialEq,
    Serialize,
    Deserialize,
    rkyv::Archive,
    rkyv::Serialize,
    rkyv::Deserialize,
)]
pub struct Meta {
    pub format_version: u32,
    pub library_version: String,
    pub source_name: String,
    pub language: String,
    pub lowercase: bool,
    pub normalize_unicode: bool,
}

/// The whole index as owned arrays. `postcard` and `rkyv` serialize this struct directly; the
/// custom layout and `redb` store the same arrays.
#[derive(
    Clone, Debug, Serialize, Deserialize, rkyv::Archive, rkyv::Serialize, rkyv::Deserialize,
)]
pub struct Model {
    pub meta: Meta,
    /// Normalized terms, ordered by (trigram multiset size, text).
    pub terms: Vec<String>,
    /// `size_start[l]` is the first term ID whose size is at least `l`; the last entry is the
    /// number of terms.
    pub size_start: Vec<u32>,
    /// Offsets into `links`, one per term plus one.
    pub link_offsets: Vec<u32>,
    /// `concept << 1 | preferred` for each term's concepts.
    pub links: Vec<u32>,
    pub concept_ids: Vec<String>,
    /// Offsets into `cats`, one per concept plus one.
    pub cat_offsets: Vec<u32>,
    pub cats: Vec<u32>,
    pub category_names: Vec<String>,
    /// Distinct retrieval trigrams in byte order.
    pub grams: Vec<String>,
    /// Offsets into `postings`, one per gram plus one.
    pub posting_offsets: Vec<u32>,
    /// Term IDs, ascending within each gram's list.
    pub postings: Vec<u32>,
}

/// Padded character trigrams with SimString's occurrence suffixes (reference §2).
/// A copy of the core's private `ngrams::retrieval_grams`; tests check it against the core's
/// public `InvertedIndex`.
pub fn retrieval_grams(text: &str) -> HashSet<String> {
    let mut chars: Vec<_> = text.chars().collect();
    if chars.len() < 3 {
        chars.resize(3, '\u{1}');
    }
    let mut counts = HashMap::new();
    let mut grams = HashSet::new();
    for window in chars.windows(3) {
        let count = counts.entry(window).or_insert(0usize);
        *count += 1;
        let mut gram: String = window.iter().collect();
        if *count > 1 {
            gram.push_str(&count.to_string());
        }
        grams.insert(gram);
    }
    grams
}

/// The core's retrieval similarity from counts (a copy of a crate-private function).
pub fn similarity(measure: Measure, common: usize, left: usize, right: usize) -> f64 {
    let (n, x, y) = (common as f64, left as f64, right as f64);
    match measure {
        Measure::Jaccard => n / (x + y - n),
        Measure::Dice => 2.0 * n / (x + y),
        Measure::Cosine => n / (x * y).sqrt(),
        Measure::Overlap => n / x.min(y),
    }
}

impl Model {
    /// Build the arrays from a core concept store.
    pub fn from_store(store: &ConceptStore, source_name: &str) -> Self {
        let options = store.options();
        let meta = Meta {
            format_version: FORMAT_VERSION,
            library_version: speed_metal_oxide::VERSION.to_owned(),
            source_name: source_name.to_owned(),
            language: options.language.clone(),
            lowercase: options.lowercase,
            normalize_unicode: options.normalize_unicode,
        };
        // Order core term IDs by (size, text). Core IDs are already in text order.
        let mut order: Vec<(u32, u32)> = store
            .terms()
            .enumerate()
            .map(|(id, term)| (retrieval_grams(term).len() as u32, id as u32))
            .collect();
        order.sort_unstable();
        let max_size = order.last().map_or(0, |&(size, _)| size as usize);
        // size_start[l] = number of terms smaller than l.
        let size_start: Vec<u32> = (0..=max_size + 1)
            .map(|l| order.partition_point(|&(size, _)| (size as usize) < l) as u32)
            .collect();

        let mut terms = Vec::with_capacity(order.len());
        let mut link_offsets = vec![0u32];
        let mut links = Vec::new();
        let mut concept_index = HashMap::<String, u32>::new();
        let mut concept_ids = Vec::new();
        let mut concept_cats: Vec<Vec<u32>> = Vec::new();
        let mut category_index = HashMap::<String, u32>::new();
        let mut category_names = Vec::new();
        let mut postings_by_gram = HashMap::<String, Vec<u32>>::new();
        for (new_id, &(_, old_id)) in order.iter().enumerate() {
            let term = store.term(old_id as usize).expect("term ID from the store");
            for (concept, preferred, categories) in store.concepts(old_id as usize) {
                let index = match concept_index.get(concept) {
                    Some(&index) => index,
                    None => {
                        let index = concept_ids.len() as u32;
                        concept_index.insert(concept.to_owned(), index);
                        concept_ids.push(concept.to_owned());
                        let cats = categories
                            .iter()
                            .map(|name| {
                                *category_index.entry(name.clone()).or_insert_with(|| {
                                    category_names.push(name.clone());
                                    category_names.len() as u32 - 1
                                })
                            })
                            .collect();
                        concept_cats.push(cats);
                        index
                    }
                };
                links.push(index << 1 | u32::from(preferred));
            }
            link_offsets.push(links.len() as u32);
            for gram in retrieval_grams(term) {
                postings_by_gram
                    .entry(gram)
                    .or_default()
                    .push(new_id as u32);
            }
            terms.push(term.to_owned());
        }
        let mut cat_offsets = vec![0u32];
        let mut cats = Vec::new();
        for list in concept_cats {
            cats.extend(list);
            cat_offsets.push(cats.len() as u32);
        }
        let mut grams: Vec<(String, Vec<u32>)> = postings_by_gram.into_iter().collect();
        grams.sort_unstable_by(|a, b| a.0.cmp(&b.0));
        let mut posting_offsets = vec![0u32];
        let mut postings = Vec::new();
        let mut gram_names = Vec::with_capacity(grams.len());
        for (gram, list) in grams {
            postings.extend(list);
            posting_offsets.push(postings.len() as u32);
            gram_names.push(gram);
        }
        Self {
            meta,
            terms,
            size_start,
            link_offsets,
            links,
            concept_ids,
            cat_offsets,
            cats,
            category_names,
            grams: gram_names,
            posting_offsets,
            postings,
        }
    }
}

/// A list of term IDs in ascending order.
pub trait PostingList {
    fn len(&self) -> usize;
    /// The ID at `i`, for `i < len()`.
    fn get(&self, i: usize) -> u32;
}

impl PostingList for &[u32] {
    fn len(&self) -> usize {
        <[u32]>::len(self)
    }
    fn get(&self, i: usize) -> u32 {
        self[i]
    }
}

/// Little-endian `u32` values in a byte slice whose length is a multiple of four.
pub struct LeBytes<'a>(pub &'a [u8]);

impl PostingList for LeBytes<'_> {
    fn len(&self) -> usize {
        self.0.len() / 4
    }
    fn get(&self, i: usize) -> u32 {
        let b = &self.0[4 * i..4 * i + 4];
        u32::from_le_bytes([b[0], b[1], b[2], b[3]])
    }
}

/// Read access that every format provides. Accessors return errors instead of panicking.
pub trait IndexView {
    type List<'a>: PostingList
    where
        Self: 'a;

    fn meta(&self) -> Result<Meta>;
    fn num_terms(&self) -> usize;
    /// The largest term size in the index.
    fn max_size(&self) -> usize;
    /// First term ID with size at least `l`, for `l <= max_size() + 1`.
    fn size_start(&self, l: usize) -> Result<u32>;
    fn postings<'a>(&'a self, gram: &str) -> Result<Option<Self::List<'a>>>;
    fn term(&self, id: u32) -> Result<Cow<'_, str>>;
    /// (concept ID, preferred, categories) for a term.
    fn concepts(&self, id: u32) -> Result<Vec<(String, bool, Vec<String>)>>;
}

fn lower_bound<L: PostingList>(list: &L, (mut lo, mut hi): (usize, usize), id: u32) -> usize {
    while lo < hi {
        let mid = lo + (hi - lo) / 2;
        if list.get(mid) < id {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    lo
}

/// Exact threshold retrieval in the style of CPMerge (Okazaki and Tsujii 2010): for each
/// candidate size, merge the shortest lists that every answer must appear in, then confirm the
/// candidates by binary search in the remaining lists, pruning early. Returns term IDs in
/// ascending order, identical to the core's `InvertedIndex` up to term numbering.
pub fn retrieve<V: IndexView>(
    view: &V,
    query: &str,
    measure: Measure,
    threshold: f64,
) -> Result<Vec<u32>> {
    if threshold <= 0.0 {
        return Ok((0..view.num_terms() as u32).collect());
    }
    let grams = retrieval_grams(query);
    let qn = grams.len();
    let mut lists = Vec::with_capacity(qn);
    for gram in &grams {
        if let Some(list) = view.postings(gram)? {
            lists.push(list);
        }
    }
    let mut out = Vec::new();
    let mut ranges: Vec<(usize, usize, usize)> = Vec::with_capacity(lists.len());
    for l in 1..=view.max_size() {
        // Smallest overlap that can reach the threshold for this size.
        let Some(tau) = (1..=qn.min(l)).find(|&c| similarity(measure, c, qn, l) >= threshold)
        else {
            continue;
        };
        let lo = view.size_start(l)?;
        let hi = view.size_start(l + 1)?;
        if hi <= lo {
            continue;
        }
        ranges.clear();
        for (index, list) in lists.iter().enumerate() {
            let a = lower_bound(list, (0, list.len()), lo);
            let b = lower_bound(list, (a, list.len()), hi);
            if b > a {
                ranges.push((index, a, b));
            }
        }
        let k = ranges.len();
        if k < tau {
            continue;
        }
        ranges.sort_unstable_by_key(|&(_, a, b)| b - a);
        // An answer appears in at least tau of the qn lists, so in at least one of any
        // qn - tau + 1 of them. Lists with no IDs in range are the shortest; skip them.
        let missing = qn - k;
        let signature = (qn - tau + 1).saturating_sub(missing);
        let mut candidates: Vec<u32> = Vec::new();
        for &(index, a, b) in &ranges[..signature] {
            let list = &lists[index];
            candidates.extend((a..b).map(|i| list.get(i)));
        }
        candidates.sort_unstable();
        let mut counted: Vec<(u32, usize)> = Vec::new();
        for id in candidates {
            match counted.last_mut() {
                Some((last, count)) if *last == id => *count += 1,
                _ => counted.push((id, 1)),
            }
        }
        for (j, &(index, a, b)) in ranges.iter().enumerate().skip(signature) {
            let list = &lists[index];
            let remaining_after = k - j - 1;
            counted.retain_mut(|(id, count)| {
                let at = lower_bound(list, (a, b), *id);
                if at < b && list.get(at) == *id {
                    *count += 1;
                }
                *count >= tau || *count + remaining_after >= tau
            });
            if counted.is_empty() {
                break;
            }
        }
        out.extend(
            counted
                .into_iter()
                .filter(|&(_, count)| {
                    count >= tau && similarity(measure, count, qn, l) >= threshold
                })
                .map(|(id, _)| id),
        );
    }
    out.sort_unstable();
    Ok(out)
}

/// Owned arrays implement the view directly (used by `postcard` and as the test reference).
impl IndexView for Model {
    type List<'a> = &'a [u32];

    fn meta(&self) -> Result<Meta> {
        Ok(self.meta.clone())
    }
    fn num_terms(&self) -> usize {
        self.terms.len()
    }
    fn max_size(&self) -> usize {
        self.size_start.len().saturating_sub(2)
    }
    fn size_start(&self, l: usize) -> Result<u32> {
        self.size_start
            .get(l)
            .copied()
            .ok_or(Error::Invalid("size table"))
    }
    fn postings<'a>(&'a self, gram: &str) -> Result<Option<&'a [u32]>> {
        let Ok(g) = self
            .grams
            .binary_search_by(|probe| probe.as_str().cmp(gram))
        else {
            return Ok(None);
        };
        let a = *self
            .posting_offsets
            .get(g)
            .ok_or(Error::Invalid("posting offsets"))? as usize;
        let b = *self
            .posting_offsets
            .get(g + 1)
            .ok_or(Error::Invalid("posting offsets"))? as usize;
        self.postings
            .get(a..b)
            .map(Some)
            .ok_or(Error::Invalid("postings"))
    }
    fn term(&self, id: u32) -> Result<Cow<'_, str>> {
        self.terms
            .get(id as usize)
            .map(|t| Cow::Borrowed(t.as_str()))
            .ok_or(Error::Invalid("term ID"))
    }
    fn concepts(&self, id: u32) -> Result<Vec<(String, bool, Vec<String>)>> {
        let id = id as usize;
        let a = *self
            .link_offsets
            .get(id)
            .ok_or(Error::Invalid("link offsets"))? as usize;
        let b = *self
            .link_offsets
            .get(id + 1)
            .ok_or(Error::Invalid("link offsets"))? as usize;
        let links = self.links.get(a..b).ok_or(Error::Invalid("links"))?;
        links
            .iter()
            .map(|&link| {
                let c = (link >> 1) as usize;
                let concept = self
                    .concept_ids
                    .get(c)
                    .ok_or(Error::Invalid("concept ID"))?;
                let x = *self
                    .cat_offsets
                    .get(c)
                    .ok_or(Error::Invalid("category offsets"))? as usize;
                let y = *self
                    .cat_offsets
                    .get(c + 1)
                    .ok_or(Error::Invalid("category offsets"))? as usize;
                let cats = self.cats.get(x..y).ok_or(Error::Invalid("categories"))?;
                let names = cats
                    .iter()
                    .map(|&k| {
                        self.category_names
                            .get(k as usize)
                            .cloned()
                            .ok_or(Error::Invalid("category name"))
                    })
                    .collect::<Result<_>>()?;
                Ok((concept.clone(), link & 1 == 1, names))
            })
            .collect()
    }
}

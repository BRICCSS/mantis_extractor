//! The index byte layout (D4), its writer, its reader and its validator.
//!
//! An index is a header followed by a body. Every integer is little-endian and is read with
//! `from_le_bytes` behind a bounds check, so the layout makes no alignment, endianness or
//! pointer-width assumptions. The same bytes are used in memory (`Matcher::new`) and in a
//! memory-mapped file (`Matcher::open`), through the same reader.
//!
//! # Header
//!
//! | Offset | Bytes | Field |
//! |---:|---:|---|
//! | 0 | 8 | magic `89 4D 41 4E 54 49 53 0A` (`\x89MANTIS\n`) |
//! | 8 | 4 | header length in bytes: a multiple of 8, at least 64 (`u32`) |
//! | 12 | 4 | length of the library version string (`u32`) |
//! | 16 | 4 | length of the language code (`u32`) |
//! | 20 | 4 | length of the source name (`u32`) |
//! | 24 | 4 | flags: bit 0 lowercase, bit 1 normalize_unicode, bit 2 source name present, bit 3 filter sections present (`u32`) |
//! | 28 | 4 | CRC-32 of the header, computed with this field set to zero (`u32`) |
//! | 32 | 8 | body length in bytes (`u64`) |
//! | 40 | 4 | CRC-32 of the body (`u32`) |
//! | 44 | 4 | index format (`u32`): [`INDEX_FORMAT_VERSION`] when written |
//! | 48 | 8 | number of distinct normalized terms (`u64`) |
//! | 56 | 8 | number of distinct concepts (`u64`) |
//! | 64 | | library version, language code and source name (UTF-8, at most 1,024 bytes each), then zero padding to the header length |
//!
//! The magic and the index format keep their place in every format: a reader checks the magic,
//! then the format, and only then decodes the rest with that format's layout, starting with the
//! header CRC. A file needs at least 48 bytes to have a format. This table is index format 0.
//!
//! The library version that built the file is information only, and opening never compares it
//! (R2.10). It lives in the header, not the body, so the body of a build is the same from one
//! library version to the next unless the layout changes. No timestamp is stored: the same input
//! and settings give the same bytes.
//!
//! # Body
//!
//! The body starts at the header length (a multiple of 8). It begins with a section table: the
//! number of sections (`u64`, 18, or 27 with the filter sections), then for each section its offset from the start of the body
//! and its length in bytes (`u64` each). Every section starts at a multiple of 8 bytes from the
//! start of the body. Offsets into arrays and blobs are `u64`; IDs are `u32`.
//!
//! | # | Section | Element | Contents |
//! |---:|---|---|---|
//! | 0 | term offsets | `u64` | terms + 1 byte offsets into section 1 |
//! | 1 | term bytes | UTF-8 | normalized terms; a term's position is its term ID (lexical order) |
//! | 2 | link offsets | `u64` | terms + 1 offsets into section 3 |
//! | 3 | links | `u32` | `concept << 1 \| preferred`, ascending by concept within a term |
//! | 4 | concept offsets | `u64` | concepts + 1 byte offsets into section 5 |
//! | 5 | concept bytes | UTF-8 | concept IDs, strictly ascending |
//! | 6 | category offsets | `u64` | concepts + 1 offsets into section 7 |
//! | 7 | categories | `u32` | category IDs of each concept, strictly ascending |
//! | 8 | category name offsets | `u64` | categories + 1 byte offsets into section 9 |
//! | 9 | category name bytes | UTF-8 | category names, strictly ascending |
//! | 10 | gram offsets | `u64` | grams + 1 byte offsets into section 11 |
//! | 11 | gram bytes | UTF-8 | occurrence-numbered retrieval trigrams, strictly ascending |
//! | 12 | posting offsets | `u64` | grams + 1 offsets into section 13 |
//! | 13 | postings | `u32` | term IDs containing each gram, sorted by (term size, term ID) |
//! | 14 | run offsets | `u64` | grams + 1 offsets into sections 15 and 16 |
//! | 15 | run sizes | `u32` | distinct term sizes in a gram's postings, ascending |
//! | 16 | run starts | `u64` | position in section 13 where each run starts |
//! | 17 | sizes | `u32` | distinct term sizes (trigram multiset sizes), ascending |
//!
//! A gram's postings of one term size are the run with that size: from its run start to the next
//! run start, or to the end of the gram's postings for the last run.
//!
//! # Filter sections
//!
//! Optional data for the prefix and signature filter, which [`filter`](super::filter) explains.
//! The header flag and the section count say whether an index has them. Without them, the file is
//! the same as if the filter didn't exist. Results are the same either way.
//!
//! A gram's rank is its place in the order from the fewest terms to the most, ties by position in
//! section 10. A run here holds the postings of one rank and one term size. It has only the terms
//! that need the gram at the floor, and empty runs are left out.
//!
//! | # | Section | Element | Contents |
//! |---:|---|---|---|
//! | 18 | gram ranks | `u32` | rank of each gram |
//! | 19 | filter run offsets | `u64` | grams + 1 offsets, by rank, into sections 20 and 21 |
//! | 20 | filter run sizes | `u32` | term sizes of a rank's runs, ascending |
//! | 21 | filter run starts | `u64` | runs + 1 offsets into sections 22 to 24 |
//! | 22 | filter postings | `u32` | term IDs, sorted within a run by (position, term ID) |
//! | 23 | filter positions | `u16` | the gram's place among the term's grams in rank order, at most 65,535 |
//! | 24 | filter signatures | `u64` | the term's signature: bit `rank % 64` for each of its grams |
//! | 25 | filter floor | `f64` | the lowest Jaccard threshold served |
//! | 26 | filter overlaps | `u32` | for each size in section 17, the smallest overlap served |

use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::ops::{Range, RangeInclusive};

use super::filter::{self, Filter};
use super::storage::Bytes;
use super::{IndexError, IndexOptions};
use crate::ngrams::{parse_gram, retrieval_grams};
use crate::{BuildOptions, ConceptStore, INDEX_FORMAT_VERSION, OLDEST_READABLE_FORMAT, VERSION};

pub(crate) const MAGIC: [u8; 8] = *b"\x89MANTIS\n";
/// Where the index format is, in every format.
pub(crate) const FORMAT_AT: usize = 44;
/// The index formats this library opens.
pub(crate) const READABLE_FORMATS: RangeInclusive<u32> =
    OLDEST_READABLE_FORMAT..=INDEX_FORMAT_VERSION;
pub(crate) const FIXED_HEADER: usize = 64;
const MAX_HEADER_STRING: usize = 1024;
pub(crate) const MAX_HEADER: usize = FIXED_HEADER + 3 * MAX_HEADER_STRING + 8;

const LOWERCASE: u32 = 1;
const NORMALIZE_UNICODE: u32 = 2;
const HAS_SOURCE: u32 = 4;
const HAS_FILTER: u32 = 8;
const HEADER_CRC_AT: usize = 28;

pub(crate) const MAX_TERMS: u64 = u32::MAX as u64;
pub(crate) const MAX_CONCEPTS: u64 = 1 << 31;
pub(crate) const MAX_CATEGORIES: u64 = u32::MAX as u64;

const TERMS_LIMIT: &str = "the number of distinct normalized terms";
const CONCEPTS_LIMIT: &str = "the number of distinct concepts";
const CATEGORIES_LIMIT: &str = "the number of distinct categories";

const TERM_OFFSETS: usize = 0;
const TERM_BYTES: usize = 1;
const LINK_OFFSETS: usize = 2;
const LINKS: usize = 3;
const CONCEPT_OFFSETS: usize = 4;
const CONCEPT_BYTES: usize = 5;
const CATEGORY_OFFSETS: usize = 6;
const CATEGORIES: usize = 7;
const NAME_OFFSETS: usize = 8;
const NAME_BYTES: usize = 9;
const GRAM_OFFSETS: usize = 10;
const GRAM_BYTES: usize = 11;
const POSTING_OFFSETS: usize = 12;
const POSTINGS: usize = 13;
const RUN_OFFSETS: usize = 14;
const RUN_SIZES: usize = 15;
const RUN_STARTS: usize = 16;
const SIZES: usize = 17;
/// Sections that every index has.
const BASE_SECTIONS: usize = 18;
const FILTER_RANKS: usize = 18;
const FILTER_RUN_OFFSETS: usize = 19;
const FILTER_RUN_SIZES: usize = 20;
const FILTER_RUN_STARTS: usize = 21;
const FILTER_POSTINGS: usize = 22;
const FILTER_POSITIONS: usize = 23;
const FILTER_SIGNATURES: usize = 24;
const FILTER_FLOOR: usize = 25;
const FILTER_OVERLAPS: usize = 26;
/// Sections of an index with filter data.
const SECTIONS: usize = 27;
/// Element size of each section in bytes.
const ELEMENT: [usize; SECTIONS] = [
    8, 1, 8, 4, 8, 1, 8, 4, 8, 1, 8, 1, 8, 4, 8, 4, 8, 4, // base
    4, 8, 4, 8, 4, 2, 8, 8, 4, // filter
];

/// Number of sections, and the length of the section table in bytes.
fn table_size(has_filter: bool) -> (usize, usize) {
    let sections = if has_filter { SECTIONS } else { BASE_SECTIONS };
    (sections, 8 + sections * 16)
}

// ---------------------------------------------------------------------------------------------
// Checked conversions and limits.

/// Error unless `count` is at most `max`.
pub(crate) fn check_count(count: usize, max: u64, what: &'static str) -> Result<(), IndexError> {
    match u64::try_from(count) {
        Ok(count) if count <= max => Ok(()),
        _ => Err(IndexError::Limit { what, limit: max }),
    }
}

/// A position or length as a `u64`.
fn to_u64(value: usize) -> Result<u64, IndexError> {
    u64::try_from(value).map_err(|_| IndexError::Limit {
        what: "an index section",
        limit: u64::MAX,
    })
}

/// A term ID as `u32`. IDs run from 0 to `MAX_TERMS - 1`.
pub(crate) fn term_id(id: usize) -> Result<u32, IndexError> {
    u32::try_from(id)
        .ok()
        .filter(|&id| u64::from(id) < MAX_TERMS)
        .ok_or(IndexError::Limit {
            what: TERMS_LIMIT,
            limit: MAX_TERMS,
        })
}

/// A category ID as `u32`. IDs run from 0 to `MAX_CATEGORIES - 1`.
pub(crate) fn category_id(id: usize) -> Result<u32, IndexError> {
    u32::try_from(id)
        .ok()
        .filter(|&id| u64::from(id) < MAX_CATEGORIES)
        .ok_or(IndexError::Limit {
            what: CATEGORIES_LIMIT,
            limit: MAX_CATEGORIES,
        })
}

/// Pack a concept index and the preferred flag into one `u32`: `concept << 1 | preferred`.
pub(crate) fn pack_link(concept: usize, preferred: bool) -> Result<u32, IndexError> {
    let concept = u32::try_from(concept)
        .ok()
        .filter(|&c| u64::from(c) < MAX_CONCEPTS)
        .ok_or(IndexError::Limit {
            what: CONCEPTS_LIMIT,
            limit: MAX_CONCEPTS,
        })?;
    Ok(concept << 1 | u32::from(preferred))
}

/// Split a packed link into a concept index and the preferred flag.
pub(crate) fn unpack_link(link: u32) -> Result<(usize, bool), Damaged> {
    let concept = usize::try_from(link >> 1).map_err(|_| Damaged)?;
    Ok((concept, link & 1 == 1))
}

/// A term's size: the number of its occurrence-numbered retrieval trigrams.
fn term_size(grams: usize) -> Result<u32, IndexError> {
    u32::try_from(grams).map_err(|_| IndexError::Limit {
        what: "the number of trigrams in one term",
        limit: u64::from(u32::MAX),
    })
}

fn header_string(value: &str, what: &'static str) -> Result<u32, IndexError> {
    u32::try_from(value.len())
        .ok()
        .filter(|&len| len as usize <= MAX_HEADER_STRING)
        .ok_or(IndexError::Limit {
            what,
            limit: MAX_HEADER_STRING as u64,
        })
}

// ---------------------------------------------------------------------------------------------
// Little-endian reads.

#[cfg(test)]
fn le_u32(bytes: &[u8], i: usize) -> Option<u32> {
    let at = i.checked_mul(4)?;
    let b = bytes.get(at..at.checked_add(4)?)?;
    Some(u32::from_le_bytes(b.try_into().ok()?))
}

fn le_u64(bytes: &[u8], i: usize) -> Option<u64> {
    let at = i.checked_mul(8)?;
    let b = bytes.get(at..at.checked_add(8)?)?;
    Some(u64::from_le_bytes(b.try_into().ok()?))
}

fn u32_at(bytes: &[u8], at: usize) -> Option<u32> {
    let b = bytes.get(at..at.checked_add(4)?)?;
    Some(u32::from_le_bytes(b.try_into().ok()?))
}

fn u64_at(bytes: &[u8], at: usize) -> Option<u64> {
    let b = bytes.get(at..at.checked_add(8)?)?;
    Some(u64::from_le_bytes(b.try_into().ok()?))
}

/// A read of index data failed a bounds or format check. Only an index that skipped full
/// validation can produce this.
#[derive(Clone, Copy, Debug, PartialEq, Eq, thiserror::Error)]
#[error("the index is damaged; validate it or rebuild it")]
pub struct Damaged;

/// Little-endian `u32` values in a byte slice whose length is a multiple of four.
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct U32s<'a>(&'a [u8]);

impl<'a> U32s<'a> {
    pub(crate) fn len(&self) -> usize {
        self.0.len() / 4
    }

    pub(crate) fn is_empty(&self) -> bool {
        self.0.is_empty()
    }

    /// The value at `i`. Callers keep `i < len()` by construction; out of range would read as
    /// zero rather than panic.
    #[inline]
    pub(super) fn at(&self, i: usize) -> u32 {
        let start = i.wrapping_mul(4);
        match self.0.get(start..start.wrapping_add(4)) {
            Some(&[a, b, c, d]) => u32::from_le_bytes([a, b, c, d]),
            _ => 0,
        }
    }

    /// The value at `i`, or `None` past the end.
    #[inline]
    pub(super) fn get(&self, i: usize) -> Option<u32> {
        (i < self.len()).then(|| self.at(i))
    }

    /// The values in `range`, or `None` if it isn't in bounds.
    pub(super) fn slice(&self, range: Range<usize>) -> Option<U32s<'a>> {
        let (start, end) = (range.start.checked_mul(4)?, range.end.checked_mul(4)?);
        self.0.get(start..end).map(U32s)
    }

    /// Append every value to `out`, decoding into space reserved up front.
    pub(crate) fn append_to(&self, out: &mut Vec<u32>) {
        let start = out.len();
        out.resize(start + self.len(), 0);
        for (value, bytes) in out[start..].iter_mut().zip(self.0.chunks_exact(4)) {
            *value = u32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]]);
        }
    }

    pub(crate) fn iter(self) -> impl Iterator<Item = u32> + 'a {
        self.0
            .chunks_exact(4)
            .map(|b| u32::from_le_bytes([b[0], b[1], b[2], b[3]]))
    }

    /// Split a sorted size table at the first value for which the predicate is false.
    pub(crate) fn partition_point(&self, mut before: impl FnMut(u32) -> bool) -> usize {
        let (mut lo, mut hi) = (0, self.len());
        while lo < hi {
            let mid = lo + (hi - lo) / 2;
            if before(self.at(mid)) {
                lo = mid + 1;
            } else {
                hi = mid;
            }
        }
        lo
    }

    /// Binary search, assuming ascending values. On unsorted data the answer is unspecified
    /// but the search still ends without reading out of bounds: `base + size` never exceeds
    /// `len()`, so every probe is in range.
    pub(crate) fn binary_search(&self, value: u32) -> Result<usize, usize> {
        let mut size = self.len();
        if size == 0 {
            return Err(0);
        }
        let mut base = 0;
        while size > 1 {
            let half = size / 2;
            let mid = base + half;
            if self.at(mid) <= value {
                base = mid;
            }
            size -= half;
        }
        let found = self.at(base);
        if found == value {
            Ok(base)
        } else {
            Err(base + usize::from(found < value))
        }
    }

    pub(crate) fn contains(&self, value: u32) -> bool {
        self.binary_search(value).is_ok()
    }

    /// Position of the first value at or above `value`, searching forward from `from` by
    /// galloping (doubling steps, then a binary search). For ascending queries against an
    /// ascending list, each search costs about the logarithm of the distance moved. Never
    /// returns more than `len()`, and every probe is in range, whatever the data.
    pub(crate) fn seek(&self, from: usize, value: u32) -> usize {
        let len = self.len();
        if from >= len || self.at(from) >= value {
            return from.min(len);
        }
        // Invariant: at(lo) < value, and hi is len or at(hi) >= value.
        let (mut lo, mut step) = (from, 1);
        let mut hi = from + 1;
        while hi < len && self.at(hi) < value {
            lo = hi;
            step *= 2;
            hi = lo.saturating_add(step);
        }
        let mut hi = hi.min(len);
        lo += 1;
        while lo < hi {
            let mid = lo + (hi - lo) / 2;
            if self.at(mid) < value {
                lo = mid + 1;
            } else {
                hi = mid;
            }
        }
        lo
    }

    /// Whether the value at `i` equals `value`. False past the end.
    pub(crate) fn has_at(&self, i: usize, value: u32) -> bool {
        i < self.len() && self.at(i) == value
    }
}

fn u64s(bytes: &[u8]) -> impl Iterator<Item = u64> + '_ {
    bytes
        .chunks_exact(8)
        .map(|b| u64::from_le_bytes([b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7]]))
}

// ---------------------------------------------------------------------------------------------
// Header.

/// What a header records.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct Header {
    pub(crate) format: u32,
    pub(crate) library_version: String,
    pub(crate) options: BuildOptions,
    pub(crate) source_name: Option<String>,
    pub(crate) term_count: u64,
    pub(crate) concept_count: u64,
    pub(crate) has_filter: bool,
    pub(crate) header_len: usize,
    pub(crate) body_len: u64,
    pub(crate) body_crc: u32,
}

/// Why a file could not be opened as an index.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) enum Problem {
    /// A check failed; the text names it.
    Damaged(&'static str),
    /// The file has an index format this library doesn't read.
    Format(u32),
}

fn header_crc(header: &[u8]) -> u32 {
    let mut hasher = crc32fast::Hasher::new();
    hasher.update(&header[..HEADER_CRC_AT]);
    hasher.update(&[0; 4]);
    hasher.update(&header[HEADER_CRC_AT + 4..]);
    hasher.finalize()
}

/// Lengths of the three header strings and the header length, checked against each other.
fn header_lengths(file: &[u8]) -> Result<(usize, [usize; 3]), Problem> {
    let fixed = file
        .get(..FIXED_HEADER)
        .ok_or(Problem::Damaged("file is shorter than an index header"))?;
    if fixed[..8] != MAGIC {
        return Err(Problem::Damaged("not an index data file"));
    }
    let field = |at| {
        u32_at(fixed, at)
            .and_then(|v| usize::try_from(v).ok())
            .ok_or(Problem::Damaged("header field"))
    };
    let header_len = field(8)?;
    let lengths = [field(12)?, field(16)?, field(20)?];
    let strings = lengths.iter().try_fold(0usize, |sum, &len| {
        (len <= MAX_HEADER_STRING)
            .then(|| sum + len)
            .ok_or(Problem::Damaged("header string length"))
    })?;
    if header_len % 8 != 0 || header_len > MAX_HEADER || header_len < FIXED_HEADER + strings {
        return Err(Problem::Damaged("header length"));
    }
    Ok((header_len, lengths))
}

fn header_text(file: &[u8], at: usize, len: usize) -> Result<&str, Problem> {
    let bytes = file
        .get(at..at + len)
        .ok_or(Problem::Damaged("file is shorter than its header"))?;
    std::str::from_utf8(bytes).map_err(|_| Problem::Damaged("header text is not UTF-8"))
}

/// The index format a file records, after checking only its magic. It is read before anything
/// else, so a later format can lay out the rest of its header differently.
pub(crate) fn read_format(file: &[u8]) -> Result<u32, Problem> {
    let start = file
        .get(..FORMAT_AT + 4)
        .ok_or(Problem::Damaged("file is shorter than an index header"))?;
    if start[..8] != MAGIC {
        return Err(Problem::Damaged("not an index data file"));
    }
    u32_at(start, FORMAT_AT).ok_or(Problem::Damaged("header field"))
}

/// [`read_format`], failing if this library doesn't read that format.
pub(crate) fn check_format(file: &[u8]) -> Result<u32, Problem> {
    let format = read_format(file)?;
    if READABLE_FORMATS.contains(&format) {
        Ok(format)
    } else {
        Err(Problem::Format(format))
    }
}

/// The library version recorded in a file of index format `format`, if that format's layout is
/// known. It isn't checked against the header CRC, so show it only through
/// `printable_version`.
pub(crate) fn built_by(file: &[u8], format: u32) -> Option<String> {
    // Index format 0 is the layout in the module docs.
    if format != 0 {
        return None;
    }
    let (_, [version, ..]) = header_lengths(file).ok()?;
    header_text(file, FIXED_HEADER, version)
        .ok()
        .map(str::to_owned)
}

/// Check the magic and the index format, then decode and check the rest of the header,
/// including its CRC. The library version is not compared.
pub(crate) fn decode_header(file: &[u8]) -> Result<Header, Problem> {
    let format = check_format(file)?;
    let (header_len, [version_len, language_len, source_len]) = header_lengths(file)?;
    let header = file
        .get(..header_len)
        .ok_or(Problem::Damaged("file is shorter than its header"))?;
    let field = |at| u32_at(header, at).ok_or(Problem::Damaged("header field"));
    let wide = |at| u64_at(header, at).ok_or(Problem::Damaged("header field"));
    if field(HEADER_CRC_AT)? != header_crc(header) {
        return Err(Problem::Damaged("header checksum mismatch"));
    }
    let flags = field(24)?;
    if flags & !(LOWERCASE | NORMALIZE_UNICODE | HAS_SOURCE | HAS_FILTER) != 0
        || (flags & HAS_SOURCE == 0 && source_len != 0)
    {
        return Err(Problem::Damaged("header flags"));
    }
    let version = header_text(header, FIXED_HEADER, version_len)?;
    let language = header_text(header, FIXED_HEADER + version_len, language_len)?;
    let source = header_text(
        header,
        FIXED_HEADER + version_len + language_len,
        source_len,
    )?;
    Ok(Header {
        format,
        library_version: version.to_owned(),
        options: BuildOptions {
            language: language.to_owned(),
            lowercase: flags & LOWERCASE != 0,
            normalize_unicode: flags & NORMALIZE_UNICODE != 0,
        },
        source_name: (flags & HAS_SOURCE != 0).then(|| source.to_owned()),
        term_count: wide(48)?,
        concept_count: wide(56)?,
        has_filter: flags & HAS_FILTER != 0,
        header_len,
        body_len: wide(32)?,
        body_crc: field(40)?,
    })
}

// ---------------------------------------------------------------------------------------------
// Writer.

/// A vocabulary flattened into the arrays the layout stores.
pub(crate) struct Parts<'a> {
    terms: Vec<&'a str>,
    link_offsets: Vec<u64>,
    links: Vec<u32>,
    concepts: Vec<&'a str>,
    category_offsets: Vec<u64>,
    categories: Vec<u32>,
    names: Vec<&'a str>,
}

impl<'a> Parts<'a> {
    /// Keep the store's term IDs. Concepts and category names are numbered in sorted order.
    pub(crate) fn from_store(store: &'a ConceptStore) -> Result<Self, IndexError> {
        let terms: Vec<&str> = store.terms().collect();
        check_count(terms.len(), MAX_TERMS, TERMS_LIMIT)?;
        let mut concept_categories: BTreeMap<&str, &[String]> = BTreeMap::new();
        for id in 0..terms.len() {
            for (concept, _, categories) in store.concepts(id) {
                concept_categories.entry(concept).or_insert(categories);
            }
        }
        check_count(concept_categories.len(), MAX_CONCEPTS, CONCEPTS_LIMIT)?;
        let names: Vec<&str> = concept_categories
            .values()
            .flat_map(|names| names.iter().map(String::as_str))
            .collect::<BTreeSet<_>>()
            .into_iter()
            .collect();
        check_count(names.len(), MAX_CATEGORIES, CATEGORIES_LIMIT)?;
        let concepts: Vec<&str> = concept_categories.keys().copied().collect();

        let mut category_offsets = Vec::with_capacity(concepts.len() + 1);
        let mut categories = Vec::new();
        category_offsets.push(0);
        for names_of_concept in concept_categories.values() {
            // Store categories are sorted and distinct, so their IDs are too.
            for name in names_of_concept.iter() {
                if let Ok(id) = names.binary_search(&name.as_str()) {
                    categories.push(category_id(id)?);
                }
            }
            category_offsets.push(to_u64(categories.len())?);
        }

        let mut link_offsets = Vec::with_capacity(terms.len() + 1);
        let mut links = Vec::new();
        let mut term_links = Vec::new();
        link_offsets.push(0);
        for id in 0..terms.len() {
            term_links.clear();
            for (concept, preferred, _) in store.concepts(id) {
                if let Ok(index) = concepts.binary_search(&concept) {
                    term_links.push(pack_link(index, preferred)?);
                }
            }
            term_links.sort_unstable();
            links.extend_from_slice(&term_links);
            link_offsets.push(to_u64(links.len())?);
        }
        Ok(Self {
            terms,
            link_offsets,
            links,
            concepts,
            category_offsets,
            categories,
            names,
        })
    }

    /// Terms with no concepts, in the given order (duplicates allowed). Used by retrieval tests.
    #[cfg(test)]
    pub(crate) fn from_terms(terms: impl Iterator<Item = &'a str>) -> Self {
        let terms: Vec<&str> = terms.collect();
        Self {
            link_offsets: vec![0; terms.len() + 1],
            terms,
            links: Vec::new(),
            concepts: Vec::new(),
            category_offsets: vec![0],
            categories: Vec::new(),
            names: Vec::new(),
        }
    }
}

fn put_u32s(out: &mut Vec<u8>, values: impl IntoIterator<Item = u32>) {
    for v in values {
        out.extend_from_slice(&v.to_le_bytes());
    }
}

fn put_u64s(out: &mut Vec<u8>, values: impl IntoIterator<Item = u64>) {
    for v in values {
        out.extend_from_slice(&v.to_le_bytes());
    }
}

fn string_offsets<S: AsRef<str>>(strings: &[S]) -> Result<Vec<u64>, IndexError> {
    let mut offsets = Vec::with_capacity(strings.len() + 1);
    let mut end = 0u64;
    offsets.push(end);
    for s in strings {
        end = end
            .checked_add(to_u64(s.as_ref().len())?)
            .ok_or(IndexError::Limit {
                what: "an index section",
                limit: u64::MAX,
            })?;
        offsets.push(end);
    }
    Ok(offsets)
}

/// Appends sections to the output and records them in the section table.
struct SectionWriter {
    out: Vec<u8>,
    body_start: usize,
    table: Vec<(u64, u64)>,
}

impl SectionWriter {
    fn add(&mut self, write: impl FnOnce(&mut Vec<u8>)) -> Result<(), IndexError> {
        // The body starts at a multiple of 8, so aligning the absolute position aligns the
        // position within the body.
        let padded = self.out.len().next_multiple_of(8);
        self.out.resize(padded, 0);
        let start = self.out.len();
        write(&mut self.out);
        self.table.push((
            to_u64(start - self.body_start)?,
            to_u64(self.out.len() - start)?,
        ));
        Ok(())
    }

    fn strings<S: AsRef<str>>(&mut self, strings: &[S]) -> Result<(), IndexError> {
        let offsets = string_offsets(strings)?;
        self.add(|out| put_u64s(out, offsets))?;
        self.add(|out| {
            for s in strings {
                out.extend_from_slice(s.as_ref().as_bytes());
            }
        })
    }

    fn filter(&mut self, built: filter::Built, floor: f64) -> Result<(), IndexError> {
        // Reserve the postings' space at once. Growing by doubling would copy the whole index.
        let per_posting = ELEMENT[FILTER_POSTINGS..=FILTER_SIGNATURES]
            .iter()
            .sum::<usize>();
        let runs = built.run_offsets.len() + built.run_starts.len() + built.run_sizes.len();
        let other = 8 * (runs + built.ranks.len() + built.overlaps.len() + SECTIONS);
        self.out
            .reserve_exact(per_posting * built.ids.len() + other);
        self.add(|out| put_u32s(out, built.ranks))?;
        self.add(|out| put_u64s(out, built.run_offsets))?;
        self.add(|out| put_u32s(out, built.run_sizes))?;
        self.add(|out| put_u64s(out, built.run_starts))?;
        self.add(|out| put_u32s(out, built.ids.iter().copied()))?;
        self.add(|out| {
            for position in built.positions {
                out.extend_from_slice(&position.to_le_bytes());
            }
        })?;
        let signatures = built.signatures;
        self.add(|out| put_u64s(out, built.ids.iter().map(|&id| signatures[id as usize])))?;
        self.add(|out| put_u64s(out, [floor.to_bits()]))?;
        self.add(|out| put_u32s(out, built.overlaps))
    }
}

/// Serialize a vocabulary into a complete index: header and body. With `floor`, it includes
/// filter data for Jaccard thresholds from there up.
pub(crate) fn write_index(
    parts: &Parts<'_>,
    options: &BuildOptions,
    source_name: Option<&str>,
    version: &str,
    floor: Option<f64>,
) -> Result<Vec<u8>, IndexError> {
    check_count(parts.terms.len(), MAX_TERMS, TERMS_LIMIT)?;
    check_count(parts.concepts.len(), MAX_CONCEPTS, CONCEPTS_LIMIT)?;
    check_count(parts.names.len(), MAX_CATEGORIES, CATEGORIES_LIMIT)?;
    let version_len = header_string(version, "the library version string length in bytes")?;
    let language_len = header_string(&options.language, "the language code length in bytes")?;
    let source_len = header_string(
        source_name.unwrap_or_default(),
        "the source name length in bytes",
    )?;
    let strings = [version, &options.language, source_name.unwrap_or_default()];
    let header_len =
        (FIXED_HEADER + strings.iter().map(|s| s.len()).sum::<usize>()).next_multiple_of(8);

    // Retrieval postings, grouped by gram and then by term size (M8a).
    let mut sizes = Vec::with_capacity(parts.terms.len());
    let mut lists: HashMap<String, Vec<u32>> = HashMap::new();
    for (id, term) in parts.terms.iter().enumerate() {
        let id = term_id(id)?;
        let grams = retrieval_grams(term);
        sizes.push(term_size(grams.len())?);
        for gram in grams {
            lists.entry(gram).or_default().push(id);
        }
    }
    // Sorting by gram keeps hash order out of the layout (R8.6).
    let mut grams: Vec<(String, Vec<u32>)> = lists.into_iter().collect();
    grams.sort_unstable_by(|a, b| a.0.cmp(&b.0));
    let mut posting_offsets = Vec::with_capacity(grams.len() + 1);
    let mut run_offsets = Vec::with_capacity(grams.len() + 1);
    let mut run_sizes = Vec::new();
    let mut run_starts = Vec::new();
    let mut posting_count = 0usize;
    posting_offsets.push(0);
    run_offsets.push(0);
    for (_, ids) in &mut grams {
        // IDs were pushed in ascending order, so a stable sort by size leaves each run sorted.
        ids.sort_by_key(|&id| sizes[id as usize]);
        for (pos, &id) in ids.iter().enumerate() {
            let size = sizes[id as usize];
            if pos == 0 || sizes[ids[pos - 1] as usize] != size {
                run_sizes.push(size);
                run_starts.push(to_u64(posting_count + pos)?);
            }
        }
        posting_count += ids.len();
        posting_offsets.push(to_u64(posting_count)?);
        run_offsets.push(to_u64(run_sizes.len())?);
    }
    let mut distinct_sizes = sizes.clone();
    distinct_sizes.sort_unstable();
    distinct_sizes.dedup();
    let gram_names: Vec<&str> = grams.iter().map(|(gram, _)| gram.as_str()).collect();

    let (sections, table_len) = table_size(floor.is_some());
    let mut writer = SectionWriter {
        out: vec![0; header_len + table_len],
        body_start: header_len,
        table: Vec::with_capacity(sections),
    };
    writer.strings(&parts.terms)?;
    writer.add(|out| put_u64s(out, parts.link_offsets.iter().copied()))?;
    writer.add(|out| put_u32s(out, parts.links.iter().copied()))?;
    writer.strings(&parts.concepts)?;
    writer.add(|out| put_u64s(out, parts.category_offsets.iter().copied()))?;
    writer.add(|out| put_u32s(out, parts.categories.iter().copied()))?;
    writer.strings(&parts.names)?;
    writer.strings(&gram_names)?;
    writer.add(|out| put_u64s(out, posting_offsets))?;
    writer.add(|out| {
        for (_, ids) in &grams {
            put_u32s(out, ids.iter().copied());
        }
    })?;
    writer.add(|out| put_u64s(out, run_offsets))?;
    writer.add(|out| put_u32s(out, run_sizes))?;
    writer.add(|out| put_u64s(out, run_starts))?;
    writer.add(|out| put_u32s(out, distinct_sizes.iter().copied()))?;
    if let Some(floor) = floor {
        let lists: Vec<&[u32]> = grams.iter().map(|(_, ids)| ids.as_slice()).collect();
        let built = filter::build(&lists, &sizes, &distinct_sizes, floor);
        drop(lists);
        drop((grams, sizes));
        writer.filter(built, floor)?;
    }
    debug_assert_eq!(writer.table.len(), sections);

    let SectionWriter { mut out, table, .. } = writer;
    let mut table_bytes = Vec::with_capacity(table_len);
    put_u64s(&mut table_bytes, [to_u64(sections)?]);
    for (offset, len) in table {
        put_u64s(&mut table_bytes, [offset, len]);
    }
    out[header_len..header_len + table_len].copy_from_slice(&table_bytes);
    let body_len = to_u64(out.len() - header_len)?;
    let body_crc = crc32fast::hash(&out[header_len..]);

    let header = &mut out[..header_len];
    let flags = u32::from(options.lowercase) * LOWERCASE
        + u32::from(options.normalize_unicode) * NORMALIZE_UNICODE
        + u32::from(source_name.is_some()) * HAS_SOURCE
        + u32::from(floor.is_some()) * HAS_FILTER;
    header[..8].copy_from_slice(&MAGIC);
    let header_len_u32 = u32::try_from(header_len).map_err(|_| IndexError::Limit {
        what: "the header length",
        limit: u64::from(u32::MAX),
    })?;
    for (at, value) in [
        (8, header_len_u32),
        (12, version_len),
        (16, language_len),
        (20, source_len),
        (24, flags),
        (40, body_crc),
        (FORMAT_AT, INDEX_FORMAT_VERSION),
    ] {
        header[at..at + 4].copy_from_slice(&value.to_le_bytes());
    }
    for (at, value) in [
        (32, body_len),
        (48, to_u64(parts.terms.len())?),
        (56, to_u64(parts.concepts.len())?),
    ] {
        header[at..at + 8].copy_from_slice(&value.to_le_bytes());
    }
    let mut at = FIXED_HEADER;
    for s in strings {
        header[at..at + s.len()].copy_from_slice(s.as_bytes());
        at += s.len();
    }
    let crc = header_crc(header);
    header[HEADER_CRC_AT..HEADER_CRC_AT + 4].copy_from_slice(&crc.to_le_bytes());
    Ok(out)
}

// ---------------------------------------------------------------------------------------------
// Reader.

/// An opened index: owned bytes or a memory-mapped file, read through bounds-checked accessors.
pub(crate) struct Index {
    data: Bytes,
    header: Header,
    sections: [Range<usize>; SECTIONS],
    terms: usize,
    concepts: usize,
    names: usize,
    grams: usize,
    lookup: GramLookup,
}

impl std::fmt::Debug for Index {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.debug_struct("Index")
            .field("bytes", &self.data.len())
            .field("terms", &self.terms)
            .field("concepts", &self.concepts)
            .finish_non_exhaustive()
    }
}

impl Index {
    /// Build an index in memory from a loaded vocabulary.
    pub(crate) fn from_store(
        store: &ConceptStore,
        options: &IndexOptions,
    ) -> Result<Self, IndexError> {
        let bytes = write_index(
            &Parts::from_store(store)?,
            store.options(),
            None,
            VERSION,
            options.floor(),
        )?;
        Self::from_written(bytes)
    }

    /// Open bytes this library just wrote in memory, with the cheap checks only.
    pub(crate) fn from_written(bytes: Vec<u8>) -> Result<Self, IndexError> {
        Self::open(Bytes::Owned(bytes)).map_err(|problem| IndexError::Damaged {
            path: "in-memory index".into(),
            what: match problem {
                Problem::Damaged(what) => what,
                Problem::Format(_) => "index format",
            },
        })
    }

    /// Cheap checks only: magic, index format, header CRC, body length against the data length,
    /// the section table and the counts it implies. Every later read is still bounds-checked.
    pub(crate) fn open(data: Bytes) -> Result<Self, Problem> {
        let header = decode_header(&data)?;
        let body_len = usize::try_from(header.body_len)
            .map_err(|_| Problem::Damaged("body is too large for this platform"))?;
        if data.len().checked_sub(header.header_len) != Some(body_len) {
            return Err(Problem::Damaged("body length does not match the file size"));
        }
        let body = &data[header.header_len..];
        let count = le_u64(body, 0).ok_or(Problem::Damaged("section table"))?;
        let (expected, table_len) = table_size(header.has_filter);
        if count != expected as u64 || body.len() < table_len {
            return Err(Problem::Damaged("section table"));
        }
        let mut sections: [Range<usize>; SECTIONS] = Default::default();
        for (i, section) in sections.iter_mut().enumerate().take(expected) {
            let entry = |k| {
                le_u64(body, 1 + 2 * i + k)
                    .and_then(|v| usize::try_from(v).ok())
                    .ok_or(Problem::Damaged("section table"))
            };
            let (offset, len) = (entry(0)?, entry(1)?);
            let end = offset
                .checked_add(len)
                .filter(|&end| end <= body.len())
                .ok_or(Problem::Damaged("section past the end of the file"))?;
            if offset % 8 != 0 || offset < table_len || len % ELEMENT[i] != 0 {
                return Err(Problem::Damaged("section table"));
            }
            *section = header.header_len + offset..header.header_len + end;
        }
        let mut index = Self {
            data,
            header,
            sections,
            terms: 0,
            concepts: 0,
            names: 0,
            grams: 0,
            lookup: GramLookup::default(),
        };
        let entries = |s: usize| index.sec(s).len() / ELEMENT[s];
        let count_of = |s: usize| {
            entries(s)
                .checked_sub(1)
                .ok_or(Problem::Damaged("offset table"))
        };
        let (terms, concepts) = (count_of(TERM_OFFSETS)?, count_of(CONCEPT_OFFSETS)?);
        let (names, grams) = (count_of(NAME_OFFSETS)?, count_of(GRAM_OFFSETS)?);
        if u64::try_from(terms) != Ok(index.header.term_count)
            || u64::try_from(concepts) != Ok(index.header.concept_count)
            || index.header.term_count > MAX_TERMS
            || index.header.concept_count > MAX_CONCEPTS
            || names as u64 > MAX_CATEGORIES
        {
            return Err(Problem::Damaged("counts"));
        }
        if entries(LINK_OFFSETS) != terms + 1
            || entries(CATEGORY_OFFSETS) != concepts + 1
            || entries(POSTING_OFFSETS) != grams + 1
            || entries(RUN_OFFSETS) != grams + 1
            || entries(RUN_STARTS) != entries(RUN_SIZES)
        {
            return Err(Problem::Damaged("offset table"));
        }
        if index
            .filter()
            .is_some_and(|filter| !filter.fits(grams, entries(SIZES)))
        {
            return Err(Problem::Damaged("filter sections"));
        }
        index.terms = terms;
        index.concepts = concepts;
        index.names = names;
        index.grams = grams;
        index.lookup = GramLookup::new(&index);
        Ok(index)
    }

    pub(crate) fn header(&self) -> &Header {
        &self.header
    }

    pub(crate) fn options(&self) -> &BuildOptions {
        &self.header.options
    }

    pub(crate) fn file_size(&self) -> usize {
        self.data.len()
    }

    pub(crate) fn term_count(&self) -> usize {
        self.terms
    }

    fn sec(&self, s: usize) -> &[u8] {
        self.data.get(self.sections[s].clone()).unwrap_or_default()
    }

    fn offset(&self, s: usize, i: usize) -> Result<usize, Damaged> {
        le_u64(self.sec(s), i)
            .and_then(|v| usize::try_from(v).ok())
            .ok_or(Damaged)
    }

    fn range(&self, s: usize, i: usize) -> Result<Range<usize>, Damaged> {
        let start = self.offset(s, i)?;
        let end = self.offset(s, i.checked_add(1).ok_or(Damaged)?)?;
        if start <= end {
            Ok(start..end)
        } else {
            Err(Damaged)
        }
    }

    fn u32_slice(&self, s: usize, range: Range<usize>) -> Result<U32s<'_>, Damaged> {
        let start = range.start.checked_mul(4).ok_or(Damaged)?;
        let end = range.end.checked_mul(4).ok_or(Damaged)?;
        self.sec(s).get(start..end).map(U32s).ok_or(Damaged)
    }

    fn bytes_of(&self, offsets: usize, bytes: usize, i: usize) -> Result<&[u8], Damaged> {
        self.sec(bytes).get(self.range(offsets, i)?).ok_or(Damaged)
    }

    fn str_of(&self, offsets: usize, bytes: usize, i: usize) -> Result<&str, Damaged> {
        std::str::from_utf8(self.bytes_of(offsets, bytes, i)?).map_err(|_| Damaged)
    }

    /// Normalized term text for a term ID.
    pub(crate) fn term(&self, id: usize) -> Result<&str, Damaged> {
        if id >= self.terms {
            return Err(Damaged);
        }
        self.str_of(TERM_OFFSETS, TERM_BYTES, id)
    }

    /// Packed (concept, preferred) links of a term.
    pub(crate) fn links(&self, id: usize) -> Result<U32s<'_>, Damaged> {
        self.u32_slice(LINKS, self.range(LINK_OFFSETS, id)?)
    }

    /// External concept ID.
    pub(crate) fn concept(&self, concept: usize) -> Result<&str, Damaged> {
        if concept >= self.concepts {
            return Err(Damaged);
        }
        self.str_of(CONCEPT_OFFSETS, CONCEPT_BYTES, concept)
    }

    /// Category IDs of a concept, ascending.
    pub(crate) fn categories(&self, concept: usize) -> Result<U32s<'_>, Damaged> {
        self.u32_slice(CATEGORIES, self.range(CATEGORY_OFFSETS, concept)?)
    }

    /// Name of a category ID.
    pub(crate) fn category_name(&self, category: u32) -> Result<&str, Damaged> {
        let category = usize::try_from(category).map_err(|_| Damaged)?;
        if category >= self.names {
            return Err(Damaged);
        }
        self.str_of(NAME_OFFSETS, NAME_BYTES, category)
    }

    /// Positions of the grams, by packed trigram and occurrence number.
    pub(crate) fn gram_lookup(&self) -> &GramLookup {
        &self.lookup
    }

    /// The gram table as stored, searched by string: the reference for [`GramLookup`].
    #[cfg(test)]
    pub(crate) fn gram_table(&self) -> GramTable<'_> {
        GramTable {
            offsets: self.sec(GRAM_OFFSETS),
            bytes: self.sec(GRAM_BYTES),
            count: self.grams,
        }
    }

    /// Term IDs of the given size that contain a gram, ascending.
    pub(crate) fn postings(&self, gram: usize, size: u32) -> Result<U32s<'_>, Damaged> {
        self.runs(gram)?.of_size(size)
    }

    /// A gram's posting runs, resolved once so each size costs one short binary search.
    pub(crate) fn runs(&self, gram: usize) -> Result<Runs<'_>, Damaged> {
        let runs = self.range(RUN_OFFSETS, gram)?;
        let start = runs.start.checked_mul(8).ok_or(Damaged)?;
        let end = runs.end.checked_mul(8).ok_or(Damaged)?;
        Ok(Runs {
            sizes: self.u32_slice(RUN_SIZES, runs)?,
            starts: self.sec(RUN_STARTS).get(start..end).ok_or(Damaged)?,
            end: self.range(POSTING_OFFSETS, gram)?.end,
            postings: self.sec(POSTINGS),
        })
    }

    /// Distinct term sizes in the vocabulary, ascending.
    pub(crate) fn sizes(&self) -> U32s<'_> {
        U32s(self.sec(SIZES))
    }

    /// Number of terms that contain a gram.
    pub(super) fn gram_frequency(&self, gram: usize) -> Result<usize, Damaged> {
        self.range(POSTING_OFFSETS, gram).map(|range| range.len())
    }

    /// The filter data, if the index has it.
    pub(crate) fn filter(&self) -> Option<Filter<'_>> {
        self.header.has_filter.then(|| Filter {
            ranks: U32s(self.sec(FILTER_RANKS)),
            run_offsets: self.sec(FILTER_RUN_OFFSETS),
            run_sizes: U32s(self.sec(FILTER_RUN_SIZES)),
            run_starts: self.sec(FILTER_RUN_STARTS),
            ids: U32s(self.sec(FILTER_POSTINGS)),
            positions: self.sec(FILTER_POSITIONS),
            signatures: self.sec(FILTER_SIGNATURES),
            floor: self.sec(FILTER_FLOOR),
            overlaps: U32s(self.sec(FILTER_OVERLAPS)),
        })
    }

    // -----------------------------------------------------------------------------------------
    // Full validation.

    /// Check the body CRC and every structural invariant the readers rely on.
    pub(crate) fn validate(&self) -> Result<(), Problem> {
        let body = self.data.get(self.header.header_len..).unwrap_or_default();
        if crc32fast::hash(body) != self.header.body_crc {
            return Err(Problem::Damaged("checksum mismatch"));
        }
        self.check_structure()
            .map_err(|Invalid(what)| Problem::Damaged(what))
    }

    fn check_offsets(
        &self,
        s: usize,
        count: usize,
        target: usize,
        what: &'static str,
    ) -> Result<(), Invalid> {
        let sec = self.sec(s);
        if sec.len() != (count + 1) * 8 {
            return Err(Invalid(what));
        }
        let mut prev = 0u64;
        for (i, value) in u64s(sec).enumerate() {
            if (i == 0 && value != 0) || value < prev {
                return Err(Invalid(what));
            }
            prev = value;
        }
        if u64::try_from(target) != Ok(prev) {
            return Err(Invalid(what));
        }
        Ok(())
    }

    fn check_strings(
        &self,
        offsets: usize,
        bytes: usize,
        count: usize,
        strictly_ascending: bool,
        what: &'static str,
    ) -> Result<(), Invalid> {
        self.check_offsets(offsets, count, self.sec(bytes).len(), what)?;
        let mut prev: Option<&[u8]> = None;
        for i in 0..count {
            let s = self
                .bytes_of(offsets, bytes, i)
                .map_err(|_| Invalid(what))?;
            std::str::from_utf8(s).map_err(|_| Invalid(what))?;
            if strictly_ascending && prev.is_some_and(|p| p >= s) {
                return Err(Invalid(what));
            }
            prev = Some(s);
        }
        Ok(())
    }

    /// Check that each group of `values`, delimited by `offsets`, is strictly ascending and
    /// below `bound` after `key`.
    fn check_groups(
        &self,
        offsets: usize,
        values: usize,
        count: usize,
        bound: usize,
        key: impl Fn(u32) -> u32,
        what: &'static str,
    ) -> Result<(), Invalid> {
        self.check_offsets(offsets, count, self.sec(values).len() / 4, what)?;
        for i in 0..count {
            let range = self.range(offsets, i).map_err(|_| Invalid(what))?;
            let group = self.u32_slice(values, range).map_err(|_| Invalid(what))?;
            let mut prev: Option<u32> = None;
            for value in group.iter().map(&key) {
                if usize::try_from(value).map_or(true, |v| v >= bound)
                    || prev.is_some_and(|p| p >= value)
                {
                    return Err(Invalid(what));
                }
                prev = Some(value);
            }
        }
        Ok(())
    }

    fn check_structure(&self) -> Result<(), Invalid> {
        self.check_strings(TERM_OFFSETS, TERM_BYTES, self.terms, false, "terms")?;
        self.check_strings(
            CONCEPT_OFFSETS,
            CONCEPT_BYTES,
            self.concepts,
            true,
            "concepts",
        )?;
        self.check_strings(NAME_OFFSETS, NAME_BYTES, self.names, true, "categories")?;
        self.check_strings(GRAM_OFFSETS, GRAM_BYTES, self.grams, true, "grams")?;
        self.check_groups(
            LINK_OFFSETS,
            LINKS,
            self.terms,
            self.concepts,
            |link| link >> 1,
            "links",
        )?;
        self.check_groups(
            CATEGORY_OFFSETS,
            CATEGORIES,
            self.concepts,
            self.names,
            |id| id,
            "concept categories",
        )?;
        let sizes = self.sizes();
        let mut prev: Option<u32> = None;
        for size in sizes.iter() {
            if prev.is_some_and(|p| p >= size) {
                return Err(Invalid("sizes"));
            }
            prev = Some(size);
        }
        let postings = self.sec(POSTINGS).len() / 4;
        let runs = self.sec(RUN_SIZES).len() / 4;
        self.check_offsets(POSTING_OFFSETS, self.grams, postings, "postings")?;
        self.check_offsets(RUN_OFFSETS, self.grams, runs, "posting runs")?;
        for gram in 0..self.grams {
            self.check_gram(gram, &sizes)
                .map_err(|_| Invalid("postings"))?;
        }
        match self.filter() {
            Some(filter) => filter.validate(self).map_err(|_| Invalid("filter data")),
            None => Ok(()),
        }
    }

    /// A gram's postings are nonempty runs of strictly increasing sizes that exist in the
    /// vocabulary, each run holding strictly ascending term IDs below the term count.
    fn check_gram(&self, gram: usize, sizes: &U32s<'_>) -> Result<(), Damaged> {
        let list = self.range(POSTING_OFFSETS, gram)?;
        let runs = self.range(RUN_OFFSETS, gram)?;
        if list.is_empty() || runs.is_empty() || self.offset(RUN_STARTS, runs.start)? != list.start
        {
            return Err(Damaged);
        }
        let run_sizes = self.u32_slice(RUN_SIZES, runs.clone())?;
        let mut prev_size: Option<u32> = None;
        for (i, size) in run_sizes.iter().enumerate() {
            if prev_size.is_some_and(|p| p >= size) || !sizes.contains(size) {
                return Err(Damaged);
            }
            prev_size = Some(size);
            let ids = self.postings(gram, size)?;
            // The run found by size must be this run, and nonempty.
            let start = self.offset(RUN_STARTS, runs.start + i)?;
            if ids.is_empty() || start < list.start {
                return Err(Damaged);
            }
            let mut prev: Option<u32> = None;
            for id in ids.iter() {
                if usize::try_from(id).map_or(true, |id| id >= self.terms)
                    || prev.is_some_and(|p| p >= id)
                {
                    return Err(Damaged);
                }
                prev = Some(id);
            }
        }
        Ok(())
    }
}

/// One gram's position in the gram table. An occurrence number of 0 marks an empty slot.
#[derive(Clone, Copy, Debug, Default)]
struct Slot {
    gram: u64,
    occurrence: u32,
    position: u32,
}

/// Positions of an index's grams in its gram table, by packed trigram and occurrence number.
///
/// An open-addressing hash table with linear probing, built in private memory when the index is
/// opened. Its order never reaches any output.
#[derive(Debug, Default)]
pub(crate) struct GramLookup {
    /// A power of two in length, with at least one slot empty, so that every probe ends. Empty
    /// if the gram table couldn't be read.
    slots: Box<[Slot]>,
}

impl GramLookup {
    /// Read every gram once. If one is out of bounds or not UTF-8, the index is damaged and
    /// every later [`find`](Self::find) says so. A string that is never written as a gram can't
    /// equal a query's gram, so it is left out.
    fn new(index: &Index) -> Self {
        Self::read(index).unwrap_or_default()
    }

    fn read(index: &Index) -> Result<Self, Damaged> {
        // At most three quarters full.
        let len = (index.grams + index.grams / 3 + 1).next_power_of_two();
        let mut slots = vec![Slot::default(); len].into_boxed_slice();
        for i in 0..index.grams {
            let text = index.str_of(GRAM_OFFSETS, GRAM_BYTES, i)?;
            let Some((gram, occurrence)) = parse_gram(text) else {
                continue;
            };
            let at = Self::probe(&slots, gram, occurrence);
            // Grams are unique. In a damaged table that repeats one, the first stays.
            if slots[at].occurrence == 0 {
                slots[at] = Slot {
                    gram,
                    occurrence,
                    position: u32::try_from(i).map_err(|_| Damaged)?,
                };
            }
        }
        Ok(Self { slots })
    }

    /// Index of the slot that holds a gram, or of the empty slot where it would go.
    #[inline]
    fn probe(slots: &[Slot], gram: u64, occurrence: u32) -> usize {
        let mask = slots.len() - 1;
        let mixed = (gram ^ u64::from(occurrence) << 32).wrapping_mul(0x9E37_79B9_7F4A_7C15);
        let mut at = (mixed ^ mixed >> 32) as usize & mask;
        loop {
            let slot = &slots[at];
            if slot.occurrence == 0 || (slot.gram == gram && slot.occurrence == occurrence) {
                return at;
            }
            at = (at + 1) & mask;
        }
    }

    /// Position in the gram table of a trigram's `occurrence`-th copy, counted from 1.
    #[inline]
    pub(crate) fn find(&self, gram: u64, occurrence: u32) -> Result<Option<usize>, Damaged> {
        if self.slots.is_empty() {
            return Err(Damaged);
        }
        let slot = self.slots[Self::probe(&self.slots, gram, occurrence)];
        Ok((slot.occurrence != 0).then_some(slot.position as usize))
    }
}

/// The sorted gram strings, searched by binary search.
#[cfg(test)]
#[derive(Clone, Copy, Debug)]
pub(crate) struct GramTable<'a> {
    /// Gram offsets (`u64`), one more than the gram count.
    offsets: &'a [u8],
    bytes: &'a [u8],
    count: usize,
}

#[cfg(test)]
impl GramTable<'_> {
    /// Position of a gram in the sorted table.
    pub(crate) fn find(&self, gram: &str) -> Result<Option<usize>, Damaged> {
        let offset = |i: usize| {
            le_u64(self.offsets, i)
                .and_then(|v| usize::try_from(v).ok())
                .ok_or(Damaged)
        };
        let (mut lo, mut hi) = (0, self.count);
        while lo < hi {
            let mid = lo + (hi - lo) / 2;
            let text = self
                .bytes
                .get(offset(mid)?..offset(mid + 1)?)
                .ok_or(Damaged)?;
            match text.cmp(gram.as_bytes()) {
                std::cmp::Ordering::Less => lo = mid + 1,
                std::cmp::Ordering::Greater => hi = mid,
                std::cmp::Ordering::Equal => return Ok(Some(mid)),
            }
        }
        Ok(None)
    }
}

/// One gram's postings, partitioned into runs by term size.
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct Runs<'a> {
    sizes: U32s<'a>,
    /// Run starts (`u64`), one per size.
    starts: &'a [u8],
    /// End of the gram's postings.
    end: usize,
    postings: &'a [u8],
}

impl<'a> Runs<'a> {
    /// The term sizes of the runs, ascending.
    pub(super) fn sizes(&self) -> U32s<'a> {
        self.sizes
    }

    /// Term IDs of the given size that contain the gram, ascending.
    pub(crate) fn of_size(&self, size: u32) -> Result<U32s<'a>, Damaged> {
        match self.sizes.binary_search(size) {
            Ok(i) => self.run(i),
            Err(_) => Ok(U32s::default()),
        }
    }

    /// Like [`Runs::of_size`] for sizes asked in ascending order: `cursor` starts at 0 and
    /// only moves forward, so a walk over all sizes reads each run once.
    pub(crate) fn next_of_size(&self, cursor: &mut usize, size: u32) -> Result<U32s<'a>, Damaged> {
        let len = self.sizes.len();
        while *cursor < len && self.sizes.at(*cursor) < size {
            *cursor += 1;
        }
        if *cursor < len && self.sizes.at(*cursor) == size {
            self.run(*cursor)
        } else {
            Ok(U32s::default())
        }
    }

    /// Term IDs of the run at position `i`.
    fn run(&self, i: usize) -> Result<U32s<'a>, Damaged> {
        let offset = |i| {
            le_u64(self.starts, i)
                .and_then(|v| usize::try_from(v).ok())
                .ok_or(Damaged)
        };
        let start = offset(i)?;
        let end = if i + 1 < self.sizes.len() {
            offset(i + 1)?
        } else {
            self.end
        };
        let start = start.checked_mul(4).ok_or(Damaged)?;
        let end = end.checked_mul(4).ok_or(Damaged)?;
        self.postings.get(start..end).map(U32s).ok_or(Damaged)
    }
}

/// A structural check failed; the text names the section.
struct Invalid(&'static str);

#[cfg(test)]
#[path = "layout_tests.rs"]
mod robustness;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checked_conversions_at_their_boundaries() {
        // D4: u32 term IDs, 31-bit concepts packed with the preferred flag, never a wrap.
        assert_eq!(pack_link(0, true).unwrap(), 1);
        assert_eq!(pack_link((1 << 31) - 1, true).unwrap(), u32::MAX);
        assert_eq!(pack_link((1 << 31) - 1, false).unwrap(), u32::MAX - 1);
        let error = pack_link(1 << 31, false).unwrap_err();
        assert_eq!(
            error.to_string(),
            "the number of distinct concepts exceeds the index limit of 2147483648"
        );
        assert_eq!(unpack_link(u32::MAX).unwrap(), ((1 << 31) - 1, true));
        assert_eq!(unpack_link(2).unwrap(), (1, false));

        assert_eq!(term_id(0).unwrap(), 0);
        assert_eq!(term_id(u32::MAX as usize - 1).unwrap(), u32::MAX - 1);
        assert!(term_id(u32::MAX as usize).is_err());
        assert!(category_id(u32::MAX as usize - 1).is_ok());
        assert!(category_id(u32::MAX as usize).is_err());
        assert!(check_count(u32::MAX as usize, MAX_TERMS, TERMS_LIMIT).is_ok());
        assert!(check_count(1 << 31, MAX_CONCEPTS, CONCEPTS_LIMIT).is_ok());
        assert!(check_count((1 << 31) + 1, MAX_CONCEPTS, CONCEPTS_LIMIT).is_err());
        #[cfg(target_pointer_width = "64")]
        {
            assert!(term_id(u32::MAX as usize + 1).is_err());
            assert!(pack_link(u32::MAX as usize + 1, true).is_err());
            let error = check_count(u32::MAX as usize + 1, MAX_TERMS, TERMS_LIMIT).unwrap_err();
            assert_eq!(
                error.to_string(),
                "the number of distinct normalized terms exceeds the index limit of 4294967295"
            );
            assert!(term_size(u32::MAX as usize + 1).is_err());
        }
        assert_eq!(term_size(u32::MAX as usize).unwrap(), u32::MAX);
    }

    #[test]
    fn searches_stay_in_bounds_on_any_data() {
        let bytes: Vec<u8> = [2u32, 3, 5, 8, 13, 21, 34]
            .iter()
            .flat_map(|v| v.to_le_bytes())
            .collect();
        let list = U32s(&bytes);
        for value in 0..40 {
            let expected = [2u32, 3, 5, 8, 13, 21, 34].binary_search(&value);
            assert_eq!(list.binary_search(value).is_ok(), expected.is_ok());
            let first = expected.unwrap_or_else(|i| i);
            for from in 0..=first {
                assert_eq!(list.seek(from, value), first, "{from} {value}");
            }
            assert_eq!(list.has_at(first, value), expected.is_ok());
        }
        assert_eq!(list.seek(9, 1), 7);
        assert_eq!(U32s::default().seek(0, 1), 0);
        assert_eq!(U32s::default().binary_search(1), Err(0));
        // Unsorted data gives unspecified answers, but in range.
        let bytes: Vec<u8> = [9u32, 1, 7, 0, 3]
            .iter()
            .flat_map(|v| v.to_le_bytes())
            .collect();
        let list = U32s(&bytes);
        for value in 0..12 {
            assert!(list.binary_search(value).unwrap_or_else(|i| i) <= 5);
            for from in 0..7 {
                assert!(list.seek(from, value) <= 5);
            }
        }
    }

    #[test]
    fn header_strings_have_a_limit() {
        let parts = Parts::from_terms(["x"].into_iter());
        let long = "x".repeat(MAX_HEADER_STRING + 1);
        let error =
            write_index(&parts, &BuildOptions::default(), Some(&long), VERSION, None).unwrap_err();
        assert_eq!(
            error.to_string(),
            "the source name length in bytes exceeds the index limit of 1024"
        );
        let edge = "x".repeat(MAX_HEADER_STRING);
        let options = BuildOptions {
            language: edge.clone(),
            ..Default::default()
        };
        let bytes = write_index(&parts, &options, Some(&edge), VERSION, None).unwrap();
        let header = decode_header(&bytes).unwrap();
        assert_eq!(header.options, options);
        assert_eq!(header.source_name.as_deref(), Some(edge.as_str()));
        assert!(header.header_len <= MAX_HEADER);
    }

    #[test]
    fn header_round_trip_and_empty_index() {
        let options = BuildOptions {
            language: "FRA".into(),
            lowercase: true,
            normalize_unicode: true,
        };
        for (source, floor) in [
            (None, None),
            (Some(""), Some(filter::FLOOR)),
            (Some("umls"), None),
        ] {
            let bytes = write_index(
                &Parts::from_terms([].into_iter()),
                &options,
                source,
                VERSION,
                floor,
            )
            .unwrap();
            let index = Index::from_written(bytes).unwrap();
            index.validate().unwrap();
            let header = index.header();
            assert_eq!(header.library_version, VERSION);
            assert_eq!(header.format, INDEX_FORMAT_VERSION);
            assert_eq!(header.options, options);
            assert_eq!(header.source_name.as_deref(), source);
            assert_eq!(header.has_filter, floor.is_some());
            assert_eq!((header.term_count, header.concept_count), (0, 0));
            assert_eq!(index.term(0), Err(Damaged));
        }
    }
}

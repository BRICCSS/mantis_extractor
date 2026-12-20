//! The prefix and signature filter: optional index sections, their builder, their validator and
//! the retriever that reads them (D4, D13).
//!
//! # How it finds terms
//!
//! Every gram has a rank, from the gram in the fewest terms to the gram in the most. Write the
//! grams of a term and of a query in rank order. If the two share at least `tau` grams, then the
//! first gram they share is among the term's first `size - tau + 1` grams and among the query's
//! first `query size - tau + 1`. So it is enough to look up the query's rarest grams, and to look
//! only at terms that hold them near their start. Frequent grams, whose lists are long, are
//! hardly ever read.
//!
//! Each posting also holds a 64-bit signature of its term: bit `rank % 64` is set for each of
//! its grams. Two sets that differ in `d` grams have signatures that differ in at most `d` bits,
//! which rules out most of the remaining terms without reading them. The others are checked
//! against the term's text.
//!
//! # The floor
//!
//! A posting is written only if some Jaccard threshold from [`FLOOR`] up can need it. The
//! smallest overlap that covers is stored for each term size. A query is served only if no
//! reachable size needs a smaller one. That check is exact, for every measure, so a Dice or
//! Cosine query is served from the threshold that needs the same overlaps. Overlap queries and
//! queries under the floor go to CPMerge, with the same results.

use std::cell::RefCell;
use std::collections::HashSet;
use std::ops::Range;

use super::layout::{Damaged, Index, U32s};
use crate::Measure;
use crate::ngrams::packed_grams;
use crate::retrieve::{CandidateRetriever, CpMerge, min_overlap, reachable_sizes};

/// The lowest Jaccard threshold that filter data serves.
pub(crate) const FLOOR: f64 = 0.7;

/// Query sizes whose plans are kept during a matching call. Longer queries, which come only from
/// very long tokens, are planned each time, so that one of them can't make the table large.
const PLANNED_SIZES: usize = 4096;

/// From this size on, a term is checked against its text at most once per query. It can turn up
/// once for each of the query's rarest grams, and each check reads all of it, so repeats would
/// take quadratic time. Shorter terms are cheaper to check again than to remember.
const REMEMBERED_SIZE: usize = 256;

/// The smallest overlap that a term of `size` grams can need at Jaccard `floor` or above, with
/// any query: `floor * size`, rounded up. Rounding in the product can give one less, never more
/// than the score function needs.
fn floor_overlap(floor: f64, size: u32) -> u32 {
    // The query that needs least has no grams outside the term, so its score is overlap / size.
    let needed = (floor * f64::from(size)).ceil();
    let mut overlap = (needed as u32).clamp(1, size.max(1));
    while overlap > 1 && f64::from(overlap - 1) / f64::from(size) >= floor {
        overlap -= 1;
    }
    overlap
}

/// A gram's position among a term's grams, as stored. Later positions than this can hold are
/// stored as the largest value: such a posting is then read whenever it can matter, and the full
/// check decides.
fn stored_position(position: u32) -> u16 {
    u16::try_from(position).unwrap_or(u16::MAX)
}

/// Filter data for a vocabulary, ready to be written.
pub(super) struct Built {
    /// Per gram: its rank.
    pub(super) ranks: Vec<u32>,
    /// Per rank and one more: its first run.
    pub(super) run_offsets: Vec<u64>,
    /// Per run: the term size.
    pub(super) run_sizes: Vec<u32>,
    /// Per run and one more: its first posting.
    pub(super) run_starts: Vec<u64>,
    /// Per posting: the term ID.
    pub(super) ids: Vec<u32>,
    /// Per posting: the gram's position in the term.
    pub(super) positions: Vec<u16>,
    /// Per term: its signature. Written beside each posting.
    pub(super) signatures: Vec<u64>,
    /// Per distinct term size: the smallest overlap served.
    pub(super) overlaps: Vec<u32>,
}

/// Build filter data from each gram's term IDs, sorted by (size, ID).
///
/// `lists` is in gram order, `sizes` gives each term's size and `distinct` the sizes that occur,
/// ascending.
pub(super) fn build(lists: &[&[u32]], sizes: &[u32], distinct: &[u32], floor: f64) -> Built {
    let mut order: Vec<usize> = (0..lists.len()).collect();
    order.sort_by_key(|&gram| (lists[gram].len(), gram));
    let mut ranks = vec![0u32; lists.len()];
    let mut signatures = vec![0u64; sizes.len()];
    for (rank, &gram) in (0u32..).zip(&order) {
        ranks[gram] = rank;
        for &id in lists[gram] {
            signatures[id as usize] |= 1 << (rank % 64);
        }
    }
    let overlaps: Vec<u32> = distinct.iter().map(|&s| floor_overlap(floor, s)).collect();

    let mut built = Built {
        ranks,
        run_offsets: vec![0],
        run_sizes: Vec::new(),
        run_starts: Vec::new(),
        ids: Vec::new(),
        positions: Vec::new(),
        signatures,
        overlaps,
    };
    // Grams of each term seen so far, in rank order.
    let mut seen = vec![0u32; sizes.len()];
    let mut kept: Vec<(u16, u32)> = Vec::new();
    for &gram in &order {
        for run in lists[gram].chunk_by(|&a, &b| sizes[a as usize] == sizes[b as usize]) {
            let size = sizes[run[0] as usize];
            let at = distinct.partition_point(|&s| s < size);
            let last = size - built.overlaps[at];
            kept.clear();
            for &id in run {
                let position = seen[id as usize];
                seen[id as usize] += 1;
                if position <= last {
                    kept.push((stored_position(position), id));
                }
            }
            if kept.is_empty() {
                continue;
            }
            kept.sort_unstable();
            built.run_sizes.push(size);
            built.run_starts.push(built.ids.len() as u64);
            built.ids.extend(kept.iter().map(|&(_, id)| id));
            built.positions.extend(kept.iter().map(|&(p, _)| p));
        }
        built.run_offsets.push(built.run_sizes.len() as u64);
    }
    built.run_starts.push(built.ids.len() as u64);
    built
}

fn u16_at(bytes: &[u8], i: usize) -> Option<u16> {
    let at = i.checked_mul(2)?;
    let b = bytes.get(at..at.checked_add(2)?)?;
    Some(u16::from_le_bytes(b.try_into().ok()?))
}

fn u64_at(bytes: &[u8], i: usize) -> Option<u64> {
    let at = i.checked_mul(8)?;
    let b = bytes.get(at..at.checked_add(8)?)?;
    Some(u64::from_le_bytes(b.try_into().ok()?))
}

/// An index's filter sections, as slices of the open file.
#[derive(Clone, Copy)]
pub(crate) struct Filter<'a> {
    pub(super) ranks: U32s<'a>,
    /// `u64` values.
    pub(super) run_offsets: &'a [u8],
    pub(super) run_sizes: U32s<'a>,
    /// `u64` values.
    pub(super) run_starts: &'a [u8],
    pub(super) ids: U32s<'a>,
    /// `u16` values.
    pub(super) positions: &'a [u8],
    /// `u64` values.
    pub(super) signatures: &'a [u8],
    /// One `f64`.
    pub(super) floor: &'a [u8],
    pub(super) overlaps: U32s<'a>,
}

impl<'a> Filter<'a> {
    /// The counts that opening an index checks. Every later read is bounds-checked too.
    pub(super) fn fits(&self, grams: usize, sizes: usize) -> bool {
        self.ranks.len() == grams
            && self.run_offsets.len() / 8 == grams + 1
            && self.run_starts.len() / 8 == self.run_sizes.len() + 1
            && self.positions.len() / 2 == self.ids.len()
            && self.signatures.len() / 8 == self.ids.len()
            && self.floor.len() == 8
            && self.overlaps.len() == sizes
    }

    /// Two neighboring `u64` offsets as a range that ends at or before `end`.
    fn range(offsets: &[u8], i: usize, end: usize) -> Result<Range<usize>, Damaged> {
        let at = |i| u64_at(offsets, i).and_then(|v| usize::try_from(v).ok());
        let next = i.checked_add(1).ok_or(Damaged)?;
        match at(i).zip(at(next)) {
            Some((from, to)) if from <= to && to <= end => Ok(from..to),
            _ => Err(Damaged),
        }
    }

    /// The runs of the gram with this rank.
    fn runs(&self, rank: usize) -> Result<Range<usize>, Damaged> {
        Self::range(self.run_offsets, rank, self.run_sizes.len())
    }

    /// The postings of a run.
    fn postings(&self, run: usize) -> Result<Postings<'a>, Damaged> {
        let Range { start, end } = Self::range(self.run_starts, run, self.ids.len())?;
        Ok(Postings {
            ids: self.ids.slice(start..end).ok_or(Damaged)?,
            positions: self.positions.get(2 * start..2 * end).ok_or(Damaged)?,
            signatures: self.signatures.get(8 * start..8 * end).ok_or(Damaged)?,
        })
    }

    /// Check every value against the index's own postings: the ranks, and each posting's term,
    /// position and signature. One pass over all postings, with 24 bytes of memory per term.
    pub(super) fn validate(&self, index: &Index) -> Result<(), Damaged> {
        #[derive(Clone, Copy, Default)]
        struct Term {
            /// Grams seen so far, in rank order.
            seen: u32,
            /// One more than the last rank seen.
            last: u32,
            /// The signature of its grams, and the one stored beside its postings.
            computed: u64,
            stored: u64,
        }
        let check = |ok: bool| if ok { Ok(()) } else { Err(Damaged) };
        let floor = f64::from_bits(u64_at(self.floor, 0).ok_or(Damaged)?);
        check(floor > 0.0 && floor <= 1.0)?;
        for (size, overlap) in index.sizes().iter().zip(self.overlaps.iter()) {
            check(overlap == floor_overlap(floor, size))?;
        }

        // The grams in rank order: every rank once, from the fewest terms to the most.
        let grams = self.ranks.len();
        let mut order = vec![usize::MAX; grams];
        for (gram, rank) in self.ranks.iter().enumerate() {
            let place = order.get_mut(rank as usize).ok_or(Damaged)?;
            check(*place == usize::MAX)?;
            *place = gram;
        }
        let key = |gram: usize| index.gram_frequency(gram).map(|count| (count, gram));
        for pair in order.windows(2) {
            check(key(pair[0])? < key(pair[1])?)?;
        }

        let mut terms = vec![Term::default(); index.term_count()];
        let (mut next_run, mut next_posting) = (0, 0);
        for (rank, &gram) in order.iter().enumerate() {
            let runs = self.runs(rank)?;
            check(runs.start == next_run)?;
            let stamp = u32::try_from(rank + 1).map_err(|_| Damaged)?;
            let postings = index.runs(gram)?;
            for size in postings.sizes().iter() {
                let at = index.sizes().binary_search(size).map_err(|_| Damaged)?;
                let last = (self.overlaps.get(at))
                    .and_then(|overlap| size.checked_sub(overlap))
                    .ok_or(Damaged)?;
                let mut expected = 0;
                for id in postings.of_size(size)?.iter() {
                    let term = terms.get_mut(id as usize).ok_or(Damaged)?;
                    expected += usize::from(term.seen <= last);
                    term.seen += 1;
                    term.last = stamp;
                    term.computed |= 1 << (rank % 64);
                }
                if expected == 0 {
                    continue;
                }
                // The next run must be this one: as many postings, each of a term in the list
                // above, at its position, in strictly ascending order.
                check(next_run < runs.end && self.run_sizes.get(next_run) == Some(size))?;
                let range = Self::range(self.run_starts, next_run, self.ids.len())?;
                check(range.start == next_posting && range.len() == expected)?;
                next_posting = range.end;
                let run = self.postings(next_run)?;
                next_run += 1;
                let mut previous = None;
                for (k, id) in run.ids.iter().enumerate() {
                    let position = u16_at(run.positions, k).ok_or(Damaged)?;
                    let signature = u64_at(run.signatures, k).ok_or(Damaged)?;
                    let term = terms.get_mut(id as usize).ok_or(Damaged)?;
                    let at = term.seen.checked_sub(1).ok_or(Damaged)?;
                    check(term.last == stamp && at <= last && stored_position(at) == position)?;
                    check(previous < Some((position, id)))?;
                    check(signature != 0 && (term.stored == 0 || term.stored == signature))?;
                    previous = Some((position, id));
                    term.stored = signature;
                }
            }
            check(next_run == runs.end)?;
        }
        check(next_run == self.run_sizes.len() && next_posting == self.ids.len())?;
        check((terms.iter()).all(|term| term.stored == 0 || term.stored == term.computed))
    }
}

/// The postings of one gram and one term size, ordered by (position, term ID).
struct Postings<'a> {
    ids: U32s<'a>,
    positions: &'a [u8],
    signatures: &'a [u8],
}

/// What one query size needs, for one measure and threshold.
struct Plan {
    /// Whether the filter data holds every posting these sizes need.
    served: bool,
    /// Each reachable term size and the smallest overlap that reaches the threshold.
    sizes: Vec<(u32, u32)>,
}

/// One distinct trigram of the query. `copies` of 0 marks an empty slot.
#[derive(Clone, Copy, Default)]
struct Slot {
    gram: u64,
    /// Copies in the query.
    copies: u32,
    /// Copies seen in the term with this `stamp`.
    seen: u32,
    stamp: u32,
}

/// The query's trigrams in a small hash table, to count a term's overlap from its text.
#[derive(Default)]
struct Counter {
    slots: Vec<Slot>,
    stamp: u32,
    filled: bool,
}

impl Counter {
    /// Index of the slot that holds a gram, or of the empty slot where it would go.
    #[inline]
    fn slot(&self, gram: u64) -> usize {
        let mask = self.slots.len() - 1;
        let mixed = gram.wrapping_mul(0x9E37_79B9_7F4A_7C15);
        let mut at = (mixed ^ mixed >> 32) as usize & mask;
        while self.slots[at].copies != 0 && self.slots[at].gram != gram {
            at = (at + 1) & mask;
        }
        at
    }

    /// Load a query's sorted trigrams. At most a quarter of the slots are used.
    fn fill(&mut self, grams: &[u64]) {
        self.slots.clear();
        let slots = (4 * grams.len()).next_power_of_two();
        self.slots.resize(slots, Slot::default());
        self.stamp = 0;
        for copies in grams.chunk_by(|a, b| a == b) {
            let at = self.slot(copies[0]);
            self.slots[at].gram = copies[0];
            self.slots[at].copies = u32::try_from(copies.len()).unwrap_or(u32::MAX);
        }
        self.filled = true;
    }

    /// Whether a term of `size` trigrams shares at least `tau` of them with the query. `tau` is
    /// at most `size`.
    fn reaches(&mut self, term: &str, size: usize, tau: usize, scratch: &mut Vec<u64>) -> bool {
        self.stamp += 1;
        let mut left = size - tau;
        if term.is_ascii() && term.len() >= 3 {
            let bytes = term.as_bytes();
            let mut gram = u64::from(bytes[0]) << 21 | u64::from(bytes[1]);
            for &b in &bytes[2..] {
                // The same packing as `packed_grams`: 21 bits for each character.
                gram = (gram << 21 | u64::from(b)) & ((1 << 63) - 1);
                if !self.count(gram) {
                    if left == 0 {
                        return false;
                    }
                    left -= 1;
                }
            }
            return true;
        }
        packed_grams(term, scratch);
        scratch.iter().filter(|&&gram| !self.count(gram)).count() <= left
    }

    /// Match one copy of a trigram in the current term against a copy in the query.
    #[inline]
    fn count(&mut self, gram: u64) -> bool {
        let at = self.slot(gram);
        let slot = &mut self.slots[at];
        if slot.stamp != self.stamp {
            (slot.seen, slot.stamp) = (0, self.stamp);
        }
        slot.seen += 1;
        slot.seen <= slot.copies
    }
}

#[derive(Default)]
struct Buffers {
    grams: Vec<u64>,
    ranks: Vec<u32>,
    cursors: Vec<(usize, usize)>,
    counter: Counter,
    scratch: Vec<u64>,
    /// Long terms of the current size that were checked already. Only asked, never iterated.
    checked: HashSet<u32>,
    /// Plans by query size, for the measure and threshold they were made with.
    plans: Vec<Option<Plan>>,
    plans_for: Option<(Measure, u64)>,
}

/// Retrieval with filter data, for one matching call. Queries the data doesn't serve go to
/// CPMerge.
pub(crate) struct PrefixFilter<'a> {
    index: &'a Index,
    filter: Filter<'a>,
    cpmerge: CpMerge<'a>,
    buffers: RefCell<Buffers>,
}

impl<'a> PrefixFilter<'a> {
    pub(crate) fn new(index: &'a Index, filter: Filter<'a>) -> Self {
        Self {
            index,
            filter,
            cpmerge: CpMerge::new(index),
            buffers: RefCell::default(),
        }
    }

    fn plan(&self, query_size: usize, measure: Measure, threshold: f64) -> Result<Plan, Damaged> {
        let mut plan = Plan {
            served: measure != Measure::Overlap && threshold > 0.0,
            sizes: Vec::new(),
        };
        if !plan.served {
            return Ok(plan);
        }
        let sizes = self.index.sizes();
        for size in reachable_sizes(sizes, measure, threshold, query_size) {
            let Some(tau) = min_overlap(measure, threshold, query_size, size as usize) else {
                continue;
            };
            let tau = u32::try_from(tau).map_err(|_| Damaged)?;
            let at = sizes.binary_search(size).map_err(|_| Damaged)?;
            if tau < self.filter.overlaps.get(at).ok_or(Damaged)? {
                plan.served = false;
                return Ok(plan);
            }
            plan.sizes.push((size, tau));
        }
        Ok(plan)
    }

    /// Whether the filter data answers this query, rather than CPMerge.
    #[cfg(test)]
    pub(crate) fn serves(&self, query: &str, measure: Measure, threshold: f64) -> bool {
        let mut grams = Vec::new();
        packed_grams(query, &mut grams);
        self.plan(grams.len(), measure, threshold).unwrap().served
    }

    /// The matching term IDs, or `None` if the filter data doesn't serve this query.
    fn search(
        &self,
        query: &str,
        measure: Measure,
        threshold: f64,
    ) -> Result<Option<Vec<u32>>, Damaged> {
        let Buffers {
            grams,
            ranks,
            cursors,
            counter,
            scratch,
            checked,
            plans,
            plans_for,
        } = &mut *self.buffers.borrow_mut();
        packed_grams(query, grams);
        let query_size = grams.len();
        let made_for = Some((measure, threshold.to_bits()));
        if *plans_for != made_for {
            plans.clear();
            *plans_for = made_for;
        }
        let long;
        let plan = if query_size <= PLANNED_SIZES {
            if plans.len() <= query_size {
                plans.resize_with(query_size + 1, || None);
            }
            let slot = &mut plans[query_size];
            if slot.is_none() {
                *slot = Some(self.plan(query_size, measure, threshold)?);
            }
            slot.as_ref()
        } else {
            long = self.plan(query_size, measure, threshold)?;
            Some(&long)
        };
        let Some(plan) = plan.filter(|plan| plan.served) else {
            return Ok(None);
        };
        let mut found = Vec::new();
        // The smallest overlap that any size needs bounds how many grams may be missing.
        let Some(least) = plan.sizes.iter().map(|&(_, tau)| tau as usize).min() else {
            return Ok(Some(found));
        };

        let lookup = self.index.gram_lookup();
        ranks.clear();
        for copies in grams.chunk_by(|a, b| a == b) {
            for (occurrence, &gram) in (1..).zip(copies) {
                if let Some(gram) = lookup.find(gram, occurrence)? {
                    ranks.push(self.filter.ranks.get(gram).ok_or(Damaged)?);
                }
            }
        }
        if ranks.len() < least {
            return Ok(Some(found));
        }
        ranks.sort_unstable();
        // Grams that no term has are the rarest of all: they fill the first places.
        let missing = query_size - ranks.len();
        let signature = (ranks.iter()).fold(0u64, |bits, rank| bits | 1 << (rank % 64));
        counter.filled = false;
        cursors.clear();
        for &rank in &ranks[..query_size - least + 1 - missing] {
            let runs = self.filter.runs(rank as usize)?;
            cursors.push((runs.start, runs.end));
        }
        for &(size, tau) in &plan.sizes {
            let (term_size, tau) = (size as usize, tau as usize);
            let most = query_size + term_size - 2 * tau;
            if ranks.len() < tau || missing > most {
                continue;
            }
            // A missing gram has no signature bit, so it isn't among the differing ones.
            let differing = u32::try_from(most - missing).unwrap_or(u32::MAX);
            let prefix = query_size - tau + 1 - missing;
            checked.clear();
            for (cursor, end) in cursors.iter_mut().take(prefix) {
                // Sizes ascend, so each gram's cursor only moves forward through its runs.
                while *cursor < *end && self.filter.run_sizes.at(*cursor) < size {
                    *cursor += 1;
                }
                if *cursor >= *end || self.filter.run_sizes.at(*cursor) != size {
                    continue;
                }
                let run = self.filter.postings(*cursor)?;
                // Postings are in position order: stop after the last position that can matter.
                let last = stored_position(size - tau as u32);
                let (mut kept, mut high) = (0, run.ids.len());
                while kept < high {
                    let middle = kept + (high - kept) / 2;
                    if u16_at(run.positions, middle).ok_or(Damaged)? <= last {
                        kept = middle + 1;
                    } else {
                        high = middle;
                    }
                }
                let signatures = run.signatures.get(..8 * kept).ok_or(Damaged)?;
                for (k, b) in signatures.chunks_exact(8).enumerate() {
                    let other =
                        u64::from_le_bytes([b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7]]);
                    if (other ^ signature).count_ones() > differing {
                        continue;
                    }
                    let id = run.ids.get(k).ok_or(Damaged)?;
                    if term_size >= REMEMBERED_SIZE && !checked.insert(id) {
                        continue;
                    }
                    if !counter.filled {
                        counter.fill(grams);
                    }
                    let term = self.index.term(id as usize)?;
                    if counter.reaches(term, term_size, tau, scratch) {
                        found.push(id);
                    }
                }
            }
        }
        // A term can be found through several of the query's grams.
        found.sort_unstable();
        found.dedup();
        Ok(Some(found))
    }
}

impl CandidateRetriever for PrefixFilter<'_> {
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Result<Vec<u32>, Damaged> {
        match self.search(query, measure, threshold)? {
            Some(found) => Ok(found),
            None => self.cpmerge.retrieve(query, measure, threshold),
        }
    }
}

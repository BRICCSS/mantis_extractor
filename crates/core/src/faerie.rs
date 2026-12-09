//! Faerie-style retrieval (Deng, Li and Feng 2011): one pass over a whole document's gram
//! lists instead of one pass per candidate span.
//!
//! Faerie's insight is that overlapping windows of one document share most of their grams, so
//! the inverted lists of the document's grams can be read once and every vocabulary term
//! ("entity") visited once, with the windows that might match it counted together. Here the
//! windows are the candidate spans the span rules produce (reference §§5–6), each normalized
//! as usual; they need not be contiguous in the text, so a term's hits are counted per span
//! through a gram-to-span map rather than by text position.
//!
//! For each term size of the M4 layout (smallest first, as in CPMerge):
//!
//! 1. Each span gets its minimum overlap `tau` for that size, as in CPMerge. Spans that can't
//!    reach the threshold at this size are inactive. Active spans are grouped by `tau`, so each
//!    group has one exact count bound; overlapping windows of similar length, which share most
//!    of their grams, land in the same group.
//! 2. This size's run of every gram list an active span uses is read once and shared by every
//!    group. Within a group, the lists of the group's grams are merged in one min-heap by term
//!    ID (Faerie's single heap), so a term is handled once per group, with the set of the
//!    document's grams that contain it.
//! 3. Lazy-count pruning: a term must occur in at least `tau` of the group's lists. When the
//!    heap's smallest term can't, the `tau - 1` smallest heads are popped and every popped list
//!    jumps with a galloping seek to the `tau`-th smallest head, as in MergeSkip (Sarawagi and
//!    Kirpal 2004): no term below it can be in `tau` lists.
//! 4. A surviving term's hits are added to each span of the group containing each hit gram,
//!    and the term is kept for every span whose count reaches `tau` and whose score passes the
//!    threshold.
//!
//! Gram multisets are the padded, suffixed trigrams of reference §2, so a span's overlap with
//! a term is the number of its distinct (suffixed) grams the term contains, exactly as CPMerge
//! counts it. Results are therefore identical to CPMerge's for every span (decision D13).
//! Nothing is built at open time; the per-document state is freed when the call returns.

use std::cmp::Reverse;
use std::collections::{BTreeMap, BinaryHeap};

use crate::Measure;
use crate::index::{Damaged, Index, U32s};
use crate::ngrams::retrieval_grams;
use crate::retrieve::min_overlap;

/// Term IDs for each query, in ascending order, identical to CPMerge's answer for that query.
pub(crate) fn retrieve_document(
    index: &Index,
    queries: &[&str],
    measure: Measure,
    threshold: f64,
) -> Result<Vec<Vec<u32>>, Damaged> {
    if threshold <= 0.0 {
        let terms = u32::try_from(index.term_count()).map_err(|_| Damaged)?;
        return Ok(queries.iter().map(|_| (0..terms).collect()).collect());
    }

    // Identical normalized queries (for example a repeated phrase) are answered once.
    let mut distinct: BTreeMap<&str, usize> = BTreeMap::new();
    let slots: Vec<usize> = queries
        .iter()
        .map(|&query| {
            let next = distinct.len();
            *distinct.entry(query).or_insert(next)
        })
        .collect();
    let mut by_slot = vec![""; distinct.len()];
    for (&query, &slot) in &distinct {
        by_slot[slot] = query;
    }

    // The document's grams, each looked up in the index once. A gram missing from the index
    // only counts toward the query size, as in CPMerge.
    let table = index.gram_table();
    let mut doc_grams: BTreeMap<String, Option<usize>> = BTreeMap::new();
    let mut query_size = Vec::with_capacity(by_slot.len());
    let mut query_grams: Vec<Vec<String>> = Vec::with_capacity(by_slot.len());
    for query in &by_slot {
        let mut grams: Vec<_> = retrieval_grams(query).into_iter().collect();
        grams.sort_unstable();
        query_size.push(grams.len());
        for gram in &grams {
            if !doc_grams.contains_key(gram) {
                doc_grams.insert(gram.clone(), table.find(gram)?);
            }
        }
        query_grams.push(grams);
    }
    // Lists are numbered by gram order, so nothing below depends on hash order.
    let mut list_of_gram: BTreeMap<&str, usize> = BTreeMap::new();
    let mut runs = Vec::new();
    for (gram, found) in &doc_grams {
        if let Some(id) = found {
            list_of_gram.insert(gram, runs.len());
            runs.push((index.runs(*id)?, 0usize));
        }
    }
    // For each list, the queries whose grams include it (ascending), and for each query the
    // lists of its grams that occur in the index.
    let mut spans_of_list: Vec<Vec<usize>> = vec![Vec::new(); runs.len()];
    let mut lists_of_slot: Vec<Vec<usize>> = vec![Vec::new(); by_slot.len()];
    for (slot, grams) in query_grams.iter().enumerate() {
        for gram in grams {
            if let Some(&list) = list_of_gram.get(gram.as_str()) {
                spans_of_list[list].push(slot);
                lists_of_slot[slot].push(list);
            }
        }
    }
    drop(query_grams);

    let mut found: Vec<Vec<u32>> = vec![Vec::new(); by_slot.len()];
    let mut buckets: BTreeMap<usize, Vec<usize>> = BTreeMap::new();
    let mut slice_of_list: Vec<U32s<'_>> = vec![U32s::default(); runs.len()];
    let mut fetched = vec![false; runs.len()];
    // Stamps: the bucket a list was last added to, and the bucket a span belongs to.
    let mut list_stamp = vec![0usize; runs.len()];
    let mut slot_stamp = vec![0usize; by_slot.len()];
    let mut stamp = 0usize;
    let mut lists: Vec<(U32s<'_>, usize, usize)> = Vec::new();
    let mut heap = BinaryHeap::new();
    let mut popped: Vec<usize> = Vec::new();
    let mut counts = vec![0usize; by_slot.len()];
    let mut touched: Vec<usize> = Vec::new();

    for size in index.sizes().iter() {
        let size_usize = size as usize;
        // Step 1: the minimum overlap of each span at this size, with spans grouped by it.
        for members in buckets.values_mut() {
            members.clear();
        }
        let mut active = false;
        for (slot, lists) in lists_of_slot.iter().enumerate() {
            // tau is at least 1, so a term needs hits in tau of the span's found grams.
            if let Some(tau) = min_overlap(measure, threshold, query_size[slot], size_usize)
                .filter(|&tau| lists.len() >= tau)
            {
                buckets.entry(tau).or_default().push(slot);
                active = true;
            }
        }
        if !active {
            continue;
        }

        // Step 2: this size's run of each list an active span uses, read once. Cursors only
        // move forward, because sizes ascend.
        fetched.fill(false);
        for members in buckets.values() {
            for &slot in members {
                for &list in &lists_of_slot[slot] {
                    if !fetched[list] {
                        let (list_runs, cursor) = &mut runs[list];
                        slice_of_list[list] = list_runs.next_of_size(cursor, size)?;
                        fetched[list] = true;
                    }
                }
            }
        }

        for (&tau, members) in &buckets {
            if members.is_empty() {
                continue;
            }
            stamp += 1;
            lists.clear();
            for &slot in members {
                slot_stamp[slot] = stamp;
                for &list in &lists_of_slot[slot] {
                    if list_stamp[list] != stamp {
                        list_stamp[list] = stamp;
                        let slice = slice_of_list[list];
                        if !slice.is_empty() {
                            lists.push((slice, 0, list));
                        }
                    }
                }
            }
            if lists.len() < tau {
                continue;
            }
            heap.clear();
            for (i, (slice, _, _)) in lists.iter().enumerate() {
                heap.push(Reverse((slice.at(0), i)));
            }

            // Steps 3 and 4.
            while let Some(&Reverse((top, _))) = heap.peek() {
                popped.clear();
                while let Some(&Reverse((id, i))) = heap.peek() {
                    if id != top {
                        break;
                    }
                    heap.pop();
                    popped.push(i);
                }
                if popped.len() >= tau {
                    for &i in &popped {
                        for &slot in &spans_of_list[lists[i].2] {
                            if slot_stamp[slot] == stamp {
                                if counts[slot] == 0 {
                                    touched.push(slot);
                                }
                                counts[slot] += 1;
                            }
                        }
                    }
                    for &slot in &touched {
                        let common = std::mem::take(&mut counts[slot]);
                        if common >= tau
                            && measure.retrieval_from_counts(common, query_size[slot], size_usize)
                                >= threshold
                        {
                            found[slot].push(top);
                        }
                    }
                    touched.clear();
                    for &i in &popped {
                        let (slice, position, _) = &mut lists[i];
                        *position += 1;
                        if *position < slice.len() {
                            heap.push(Reverse((slice.at(*position), i)));
                        }
                    }
                } else {
                    // Fewer than `tau` lists hold `top`. Take the next smallest heads until
                    // `tau - 1` lists are out of the heap; the next head is the smallest term
                    // that might be in `tau` lists.
                    while popped.len() + 1 < tau {
                        match heap.pop() {
                            Some(Reverse((_, i))) => popped.push(i),
                            None => break,
                        }
                    }
                    let Some(&Reverse((target, _))) = heap.peek() else {
                        // At most `tau - 1` lists remain, so no further term can qualify.
                        break;
                    };
                    for &i in &popped {
                        let (slice, position, _) = &mut lists[i];
                        *position = slice.seek(*position, target);
                        if *position < slice.len() {
                            heap.push(Reverse((slice.at(*position), i)));
                        }
                    }
                }
            }
        }
    }

    for ids in &mut found {
        ids.sort_unstable();
    }
    // Move each answer to its last span and copy it only for repeated queries.
    let mut uses = vec![0usize; found.len()];
    for &slot in &slots {
        uses[slot] += 1;
    }
    Ok(slots
        .into_iter()
        .map(|slot| {
            uses[slot] -= 1;
            if uses[slot] == 0 {
                std::mem::take(&mut found[slot])
            } else {
                found[slot].clone()
            }
        })
        .collect())
}

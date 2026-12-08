//! Candidates 1 and 2: a hand-written memory-mapped layout, optionally with an `fst` map for the
//! gram dictionary.
//!
//! Body = section table, then sections aligned to 8 bytes. Every integer is little-endian `u32`
//! and read with `from_le_bytes`, so there are no alignment or endianness assumptions. All reads
//! are bounds-checked; validation additionally proves the structure is consistent.

use std::borrow::Cow;
use std::fs::File;
use std::io::Write;
use std::path::Path;
use std::sync::Arc;

use crate::formats::{Bytes, header};
use crate::model::{Error, FORMAT_VERSION, IndexView, LeBytes, Meta, Model, Result};

const META: usize = 0;
const TERM_BLOB: usize = 1;
const TERM_OFF: usize = 2;
const SIZE_START: usize = 3;
const LINK_OFF: usize = 4;
const LINKS: usize = 5;
const CONCEPT_BLOB: usize = 6;
const CONCEPT_OFF: usize = 7;
const CAT_OFF: usize = 8;
const CATS: usize = 9;
const CATNAME_BLOB: usize = 10;
const CATNAME_OFF: usize = 11;
const GRAM_BLOB: usize = 12;
const GRAM_OFF: usize = 13;
const POST_OFF: usize = 14;
const POSTINGS: usize = 15;
const FST: usize = 16;
const SECTIONS: usize = 17;
const TABLE_LEN: usize = 8 + SECTIONS * 16;

pub const CUSTOM_ID: u32 = 1;
pub const FST_ID: u32 = 2;

fn le_u32s(values: &[u32]) -> Vec<u8> {
    values.iter().flat_map(|v| v.to_le_bytes()).collect()
}

fn blob(strings: &[String]) -> std::io::Result<(Vec<u8>, Vec<u8>)> {
    let mut bytes = Vec::new();
    let mut offsets = vec![0u32];
    for s in strings {
        bytes.extend_from_slice(s.as_bytes());
        let end = u32::try_from(bytes.len())
            .map_err(|_| std::io::Error::other("string section exceeds 4 GiB"))?;
        offsets.push(end);
    }
    Ok((bytes, le_u32s(&offsets)))
}

/// Serialize the model into one body.
pub fn body(model: &Model, with_fst: bool) -> std::io::Result<Vec<u8>> {
    let mut sections: Vec<Vec<u8>> = vec![Vec::new(); SECTIONS];
    sections[META] = serde_json::to_vec(&model.meta)?;
    (sections[TERM_BLOB], sections[TERM_OFF]) = blob(&model.terms)?;
    sections[SIZE_START] = le_u32s(&model.size_start);
    sections[LINK_OFF] = le_u32s(&model.link_offsets);
    sections[LINKS] = le_u32s(&model.links);
    (sections[CONCEPT_BLOB], sections[CONCEPT_OFF]) = blob(&model.concept_ids)?;
    sections[CAT_OFF] = le_u32s(&model.cat_offsets);
    sections[CATS] = le_u32s(&model.cats);
    (sections[CATNAME_BLOB], sections[CATNAME_OFF]) = blob(&model.category_names)?;
    if with_fst {
        let mut builder = fst::MapBuilder::memory();
        for (i, gram) in model.grams.iter().enumerate() {
            builder
                .insert(gram, i as u64)
                .map_err(std::io::Error::other)?;
        }
        sections[FST] = builder.into_inner().map_err(std::io::Error::other)?;
    } else {
        (sections[GRAM_BLOB], sections[GRAM_OFF]) = blob(&model.grams)?;
    }
    sections[POST_OFF] = le_u32s(&model.posting_offsets);
    sections[POSTINGS] = le_u32s(&model.postings);

    let mut out = vec![0u8; TABLE_LEN];
    out[..4].copy_from_slice(&(SECTIONS as u32).to_le_bytes());
    for (i, section) in sections.iter().enumerate() {
        while !out.len().is_multiple_of(8) {
            out.push(0);
        }
        let at = 8 + i * 16;
        let start = out.len() as u64;
        out[at..at + 8].copy_from_slice(&start.to_le_bytes());
        out[at + 8..at + 16].copy_from_slice(&(section.len() as u64).to_le_bytes());
        out.extend_from_slice(section);
    }
    Ok(out)
}

pub fn write(model: &Model, path: &Path, with_fst: bool) -> std::io::Result<()> {
    let body = body(model, with_fst)?;
    let id = if with_fst { FST_ID } else { CUSTOM_ID };
    let mut file = File::create(path)?;
    file.write_all(&header::write(id, &body))?;
    file.write_all(&body)?;
    file.sync_all()
}

/// Bytes of the fst section, shared with the memory map.
#[derive(Clone)]
pub struct FstBytes {
    data: Arc<Bytes>,
    start: usize,
    end: usize,
}

impl AsRef<[u8]> for FstBytes {
    fn as_ref(&self) -> &[u8] {
        &self.data[self.start..self.end]
    }
}

pub struct Custom {
    data: Arc<Bytes>,
    sections: [(usize, usize); SECTIONS],
    n_terms: usize,
    n_grams: usize,
    size_start: Vec<u32>,
    fst: Option<fst::Map<FstBytes>>,
}

fn word(bytes: &[u8], i: usize) -> Result<u32> {
    let at = i.checked_mul(4).ok_or(Error::Invalid("offset"))?;
    let b = bytes
        .get(at..at + 4)
        .ok_or(Error::Invalid("offset past end"))?;
    Ok(u32::from_le_bytes([b[0], b[1], b[2], b[3]]))
}

impl Custom {
    pub fn open(path: &Path, validate: bool) -> Result<Self> {
        Self::from_bytes(Bytes::map(path)?, validate)
    }

    /// Open from bytes. Without `validate`, only the header and section bounds are checked.
    pub fn from_bytes(data: Bytes, validate: bool) -> Result<Self> {
        let data = Arc::new(data);
        let format_id = match header::body(&data, CUSTOM_ID, false) {
            Ok(_) => CUSTOM_ID,
            Err(Error::Invalid("format ID")) => FST_ID,
            Err(e) => return Err(e),
        };
        let body = header::body(&data, format_id, validate)?;
        let table = body
            .get(..TABLE_LEN)
            .ok_or(Error::Invalid("section table"))?;
        if word(table, 0)? as usize != SECTIONS {
            return Err(Error::Invalid("section count"));
        }
        let mut sections = [(0, 0); SECTIONS];
        for (i, section) in sections.iter_mut().enumerate() {
            let at = 8 + i * 16;
            let off = u64::from_le_bytes(table[at..at + 8].try_into().expect("8 bytes"));
            let len = u64::from_le_bytes(table[at + 8..at + 16].try_into().expect("8 bytes"));
            let start = usize::try_from(off)
                .ok()
                .and_then(|o| o.checked_add(header::LEN))
                .ok_or(Error::Invalid("section offset"))?;
            let end = usize::try_from(len)
                .ok()
                .and_then(|l| start.checked_add(l))
                .filter(|&e| e <= data.len())
                .ok_or(Error::Invalid("section past end"))?;
            *section = (start, end);
        }
        let section = |i: usize| &data[sections[i].0..sections[i].1];
        let n_terms = (section(TERM_OFF).len() / 4).saturating_sub(1);
        let n_grams = (section(POST_OFF).len() / 4).saturating_sub(1);
        let size_start = (0..section(SIZE_START).len() / 4)
            .map(|i| word(section(SIZE_START), i))
            .collect::<Result<Vec<_>>>()?;
        let fst = if format_id == FST_ID {
            let bytes = FstBytes {
                data: Arc::clone(&data),
                start: sections[FST].0,
                end: sections[FST].1,
            };
            Some(fst::Map::new(bytes).map_err(|e| Error::Library(fst_error_kind(&e)))?)
        } else {
            None
        };
        let index = Self {
            data,
            sections,
            n_terms,
            n_grams,
            size_start,
            fst,
        };
        if validate {
            index.validate()?;
        }
        Ok(index)
    }

    fn sec(&self, i: usize) -> &[u8] {
        &self.data[self.sections[i].0..self.sections[i].1]
    }

    fn string(&self, blob: usize, offsets: usize, i: usize) -> Result<&[u8]> {
        let a = word(self.sec(offsets), i)? as usize;
        let b = word(self.sec(offsets), i + 1)? as usize;
        self.sec(blob)
            .get(a..b)
            .ok_or(Error::Invalid("string past end"))
    }

    fn check_offsets(&self, offsets: usize, count: usize, target_len: usize) -> Result<()> {
        let sec = self.sec(offsets);
        if sec.len() != (count + 1) * 4 || word(sec, 0)? != 0 {
            return Err(Error::Invalid("offset table size"));
        }
        let mut prev = 0;
        for i in 1..=count {
            let v = word(sec, i)?;
            if v < prev {
                return Err(Error::Invalid("offsets decrease"));
            }
            prev = v;
        }
        if prev as usize != target_len {
            return Err(Error::Invalid("offsets do not cover section"));
        }
        Ok(())
    }

    fn check_strings(&self, blob: usize, offsets: usize, count: usize, sorted: bool) -> Result<()> {
        self.check_offsets(offsets, count, self.sec(blob).len())?;
        let mut prev: Option<&[u8]> = None;
        for i in 0..count {
            let s = self.string(blob, offsets, i)?;
            std::str::from_utf8(s).map_err(|_| Error::Invalid("UTF-8"))?;
            if sorted && prev.is_some_and(|p| p >= s) {
                return Err(Error::Invalid("strings not sorted"));
            }
            prev = Some(s);
        }
        Ok(())
    }

    /// Prove every invariant the readers rely on, so no read can fail or mislead later.
    fn validate(&self) -> Result<()> {
        let meta: Meta =
            serde_json::from_slice(self.sec(META)).map_err(|_| Error::Invalid("metadata"))?;
        if meta.format_version != FORMAT_VERSION {
            return Err(Error::Invalid("metadata version"));
        }
        let n = self.n_terms;
        self.check_strings(TERM_BLOB, TERM_OFF, n, false)?;
        if self.size_start.len() < 2
            || self.size_start[0] != 0
            || self.size_start.windows(2).any(|w| w[0] > w[1])
            || *self.size_start.last().expect("len >= 2") as usize != n
        {
            return Err(Error::Invalid("size table"));
        }
        let n_links = self.sec(LINKS).len() / 4;
        self.check_offsets(LINK_OFF, n, n_links)?;
        let n_concepts = (self.sec(CONCEPT_OFF).len() / 4).saturating_sub(1);
        self.check_strings(CONCEPT_BLOB, CONCEPT_OFF, n_concepts, false)?;
        for i in 0..n_links {
            if (word(self.sec(LINKS), i)? >> 1) as usize >= n_concepts {
                return Err(Error::Invalid("link target"));
            }
        }
        let n_names = (self.sec(CATNAME_OFF).len() / 4).saturating_sub(1);
        self.check_strings(CATNAME_BLOB, CATNAME_OFF, n_names, false)?;
        let n_cats = self.sec(CATS).len() / 4;
        self.check_offsets(CAT_OFF, n_concepts, n_cats)?;
        for i in 0..n_cats {
            if word(self.sec(CATS), i)? as usize >= n_names {
                return Err(Error::Invalid("category target"));
            }
        }
        match &self.fst {
            Some(map) => {
                map.as_fst()
                    .verify()
                    .map_err(|e| Error::Library(fst_error_kind(&e)))?;
                if map.len() != self.n_grams {
                    return Err(Error::Invalid("fst size"));
                }
                use fst::Streamer;
                let mut stream = map.stream();
                let mut expected = 0u64;
                while let Some((_, value)) = stream.next() {
                    if value != expected {
                        return Err(Error::Invalid("fst values"));
                    }
                    expected += 1;
                }
            }
            None => self.check_strings(GRAM_BLOB, GRAM_OFF, self.n_grams, true)?,
        }
        let n_postings = self.sec(POSTINGS).len() / 4;
        self.check_offsets(POST_OFF, self.n_grams, n_postings)?;
        let post_off = self.sec(POST_OFF);
        let postings = self.sec(POSTINGS);
        for g in 0..self.n_grams {
            let (a, b) = (word(post_off, g)? as usize, word(post_off, g + 1)? as usize);
            let mut prev: Option<u32> = None;
            for i in a..b {
                let id = word(postings, i)?;
                if id as usize >= n || prev.is_some_and(|p| p >= id) {
                    return Err(Error::Invalid("posting list"));
                }
                prev = Some(id);
            }
        }
        Ok(())
    }

    fn gram_index(&self, gram: &str) -> Result<Option<usize>> {
        if let Some(map) = &self.fst {
            return Ok(map.get(gram).map(|v| v as usize));
        }
        let (mut lo, mut hi) = (0, self.n_grams);
        while lo < hi {
            let mid = lo + (hi - lo) / 2;
            match self.string(GRAM_BLOB, GRAM_OFF, mid)?.cmp(gram.as_bytes()) {
                std::cmp::Ordering::Less => lo = mid + 1,
                std::cmp::Ordering::Greater => hi = mid,
                std::cmp::Ordering::Equal => return Ok(Some(mid)),
            }
        }
        Ok(None)
    }
}

pub fn fst_error_kind(e: &fst::Error) -> String {
    match e {
        fst::Error::Fst(inner) => format!("fst: {}", fst_inner_kind(inner)),
        fst::Error::Io(io) => format!("fst I/O: {:?}", io.kind()),
    }
}

fn fst_inner_kind(e: &fst::raw::Error) -> &'static str {
    use fst::raw::Error as E;
    match e {
        E::Version { .. } => "version",
        E::Format { .. } => "format",
        E::ChecksumMismatch { .. } => "checksum mismatch",
        E::ChecksumMissing => "checksum missing",
        E::DuplicateKey { .. } => "duplicate key",
        E::OutOfOrder { .. } => "out of order",
        E::WrongType { .. } => "wrong type",
        E::FromUtf8(_) => "UTF-8",
        _ => "other",
    }
}

impl IndexView for Custom {
    type List<'a> = LeBytes<'a>;

    fn meta(&self) -> Result<Meta> {
        serde_json::from_slice(self.sec(META)).map_err(|_| Error::Invalid("metadata"))
    }
    fn num_terms(&self) -> usize {
        self.n_terms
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
    fn postings<'a>(&'a self, gram: &str) -> Result<Option<LeBytes<'a>>> {
        let Some(g) = self.gram_index(gram)? else {
            return Ok(None);
        };
        let a = word(self.sec(POST_OFF), g)? as usize;
        let b = word(self.sec(POST_OFF), g + 1)? as usize;
        let bytes = a
            .checked_mul(4)
            .zip(b.checked_mul(4))
            .and_then(|(a, b)| self.sec(POSTINGS).get(a..b))
            .ok_or(Error::Invalid("postings past end"))?;
        Ok(Some(LeBytes(bytes)))
    }
    fn term(&self, id: u32) -> Result<Cow<'_, str>> {
        let s = self.string(TERM_BLOB, TERM_OFF, id as usize)?;
        std::str::from_utf8(s)
            .map(Cow::Borrowed)
            .map_err(|_| Error::Invalid("UTF-8"))
    }
    fn concepts(&self, id: u32) -> Result<Vec<(String, bool, Vec<String>)>> {
        let utf8 = |s: &[u8]| {
            std::str::from_utf8(s)
                .map(str::to_owned)
                .map_err(|_| Error::Invalid("UTF-8"))
        };
        let a = word(self.sec(LINK_OFF), id as usize)? as usize;
        let b = word(self.sec(LINK_OFF), id as usize + 1)? as usize;
        (a..b)
            .map(|i| {
                let link = word(self.sec(LINKS), i)?;
                let c = (link >> 1) as usize;
                let concept = utf8(self.string(CONCEPT_BLOB, CONCEPT_OFF, c)?)?;
                let x = word(self.sec(CAT_OFF), c)? as usize;
                let y = word(self.sec(CAT_OFF), c + 1)? as usize;
                let names = (x..y)
                    .map(|k| {
                        let name = word(self.sec(CATS), k)? as usize;
                        utf8(self.string(CATNAME_BLOB, CATNAME_OFF, name)?)
                    })
                    .collect::<Result<_>>()?;
                Ok((concept, link & 1 == 1, names))
            })
            .collect()
    }
}

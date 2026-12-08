//! Candidates 3 and 4: `rkyv` (zero-copy over a memory map) and `postcard` (read fully into
//! owned arrays). Both serialize the `Model` struct directly, after the common header.

use std::borrow::Cow;
use std::fs::File;
use std::io::Write;
use std::path::Path;

use rkyv::rancor;

use crate::formats::{Bytes, header};
use crate::model::{ArchivedModel, Error, IndexView, Meta, Model, PostingList, Result};

pub const RKYV_ID: u32 = 3;
pub const POSTCARD_ID: u32 = 4;

fn write_file(path: &Path, id: u32, body: &[u8]) -> std::io::Result<()> {
    let mut file = File::create(path)?;
    file.write_all(&header::write(id, body))?;
    file.write_all(body)?;
    file.sync_all()
}

pub fn write_rkyv(model: &Model, path: &Path) -> std::io::Result<()> {
    let bytes = rkyv::to_bytes::<rancor::Error>(model).map_err(std::io::Error::other)?;
    write_file(path, RKYV_ID, &bytes)
}

pub fn write_postcard(model: &Model, path: &Path) -> std::io::Result<()> {
    let bytes = postcard::to_stdvec(model).map_err(std::io::Error::other)?;
    write_file(path, POSTCARD_ID, &bytes)
}

/// An rkyv archive in a memory map.
pub struct Rkyv {
    data: Bytes,
}

impl Rkyv {
    /// With `validate`, the checksum and rkyv's `bytecheck` validation run once at open.
    /// Without it, the archive is trusted: later reads use `access_unchecked`, which is
    /// undefined behavior on a damaged file. This is the "trusting open" being measured.
    pub fn open(path: &Path, validate: bool) -> Result<Self> {
        Self::from_bytes(Bytes::map(path)?, validate)
    }

    pub fn from_bytes(data: Bytes, validate: bool) -> Result<Self> {
        let body = header::body(&data, RKYV_ID, validate)?;
        if validate {
            rkyv::access::<ArchivedModel, rancor::Error>(body)
                .map_err(|_| Error::Invalid("rkyv validation"))?;
        }
        Ok(Self { data })
    }

    fn root(&self) -> &ArchivedModel {
        // SAFETY: sound only after validation in `from_bytes`. In trusting mode the file is
        // assumed to be one this tool wrote; that assumption is what the robustness test probes.
        unsafe { rkyv::access_unchecked::<ArchivedModel>(&self.data[header::LEN..]) }
    }
}

/// Posting IDs as archived little-endian integers.
pub struct ArchivedList<'a>(&'a [rkyv::Archived<u32>]);

impl PostingList for ArchivedList<'_> {
    fn len(&self) -> usize {
        self.0.len()
    }
    fn get(&self, i: usize) -> u32 {
        self.0[i].to_native()
    }
}

fn get<'a, T>(slice: &'a [T], i: usize, what: &'static str) -> Result<&'a T> {
    slice.get(i).ok_or(Error::Invalid(what))
}

impl IndexView for Rkyv {
    type List<'a> = ArchivedList<'a>;

    fn meta(&self) -> Result<Meta> {
        rkyv::deserialize::<Meta, rancor::Error>(&self.root().meta)
            .map_err(|_| Error::Invalid("metadata"))
    }
    fn num_terms(&self) -> usize {
        self.root().terms.len()
    }
    fn max_size(&self) -> usize {
        self.root().size_start.len().saturating_sub(2)
    }
    fn size_start(&self, l: usize) -> Result<u32> {
        Ok(get(&self.root().size_start, l, "size table")?.to_native())
    }
    fn postings<'a>(&'a self, gram: &str) -> Result<Option<ArchivedList<'a>>> {
        let root = self.root();
        let Ok(g) = root
            .grams
            .binary_search_by(|probe| probe.as_str().cmp(gram))
        else {
            return Ok(None);
        };
        let a = get(&root.posting_offsets, g, "posting offsets")?.to_native() as usize;
        let b = get(&root.posting_offsets, g + 1, "posting offsets")?.to_native() as usize;
        root.postings
            .get(a..b)
            .map(|s| Some(ArchivedList(s)))
            .ok_or(Error::Invalid("postings past end"))
    }
    fn term(&self, id: u32) -> Result<Cow<'_, str>> {
        Ok(Cow::Borrowed(
            get(&self.root().terms, id as usize, "term ID")?.as_str(),
        ))
    }
    fn concepts(&self, id: u32) -> Result<Vec<(String, bool, Vec<String>)>> {
        let r = self.root();
        let a = get(&r.link_offsets, id as usize, "link offsets")?.to_native() as usize;
        let b = get(&r.link_offsets, id as usize + 1, "link offsets")?.to_native() as usize;
        let links = r.links.get(a..b).ok_or(Error::Invalid("links"))?;
        links
            .iter()
            .map(|link| {
                let link = link.to_native();
                let c = (link >> 1) as usize;
                let concept = get(&r.concept_ids, c, "concept ID")?.as_str().to_owned();
                let x = get(&r.cat_offsets, c, "category offsets")?.to_native() as usize;
                let y = get(&r.cat_offsets, c + 1, "category offsets")?.to_native() as usize;
                let cats = r.cats.get(x..y).ok_or(Error::Invalid("categories"))?;
                let names = cats
                    .iter()
                    .map(|k| {
                        Ok(
                            get(&r.category_names, k.to_native() as usize, "category name")?
                                .as_str()
                                .to_owned(),
                        )
                    })
                    .collect::<Result<_>>()?;
                Ok((concept, link & 1 == 1, names))
            })
            .collect()
    }
}

/// Read the whole file and deserialize into owned arrays. `validate` checks the checksum;
/// deserialization itself always checks structure (lengths, UTF-8).
pub fn open_postcard(path: &Path, validate: bool) -> Result<Model> {
    postcard_from_bytes(&std::fs::read(path)?, validate)
}

pub fn postcard_from_bytes(data: &[u8], validate: bool) -> Result<Model> {
    let body = header::body(data, POSTCARD_ID, validate)?;
    let model: Model = postcard::from_bytes(body).map_err(|_| Error::Invalid("postcard"))?;
    if model.meta.format_version != crate::model::FORMAT_VERSION {
        return Err(Error::Invalid("metadata version"));
    }
    Ok(model)
}

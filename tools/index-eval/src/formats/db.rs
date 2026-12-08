//! Candidate 5: the embedded pure-Rust database `redb`, opened read-only.
//!
//! Tables: metadata (JSON) and the size table under fixed keys, terms by ID, links by term ID,
//! concepts and their categories by concept ID, category names, and posting lists keyed by gram.
//! Integer lists are stored as little-endian byte strings.

use std::borrow::Cow;
use std::path::Path;

use redb::{
    Builder, Database, ReadOnlyDatabase, ReadOnlyTable, ReadableDatabase, ReadableTable,
    ReadableTableMetadata, TableDefinition,
};

use crate::model::{Error, FORMAT_VERSION, IndexView, LeBytes, Meta, Model, PostingList, Result};

const META: TableDefinition<&str, &[u8]> = TableDefinition::new("meta");
const TERMS: TableDefinition<u32, &str> = TableDefinition::new("terms");
const LINKS: TableDefinition<u32, &[u8]> = TableDefinition::new("links");
const CONCEPTS: TableDefinition<u32, &str> = TableDefinition::new("concepts");
const CONCEPT_CATS: TableDefinition<u32, &[u8]> = TableDefinition::new("concept_categories");
const CATEGORIES: TableDefinition<u32, &str> = TableDefinition::new("categories");
const GRAMS: TableDefinition<&str, &[u8]> = TableDefinition::new("grams");

fn le_u32s(values: &[u32]) -> Vec<u8> {
    values.iter().flat_map(|v| v.to_le_bytes()).collect()
}

fn to_io<E: Into<Box<dyn std::error::Error + Send + Sync>>>(e: E) -> std::io::Error {
    std::io::Error::other(e)
}

fn lib<E: std::fmt::Display>(e: E) -> Error {
    // redb error messages describe the failure, not the stored data.
    Error::Library(e.to_string())
}

/// Write a new database. `meta_version` lets the robustness test write a wrong version.
pub fn write(model: &Model, path: &Path, meta_version: u32) -> std::io::Result<()> {
    if path.exists() {
        std::fs::remove_file(path)?;
    }
    let db = Database::create(path).map_err(to_io)?;
    let txn = db.begin_write().map_err(to_io)?;
    {
        let mut meta = txn.open_table(META).map_err(to_io)?;
        let mut m = model.meta.clone();
        m.format_version = meta_version;
        meta.insert("meta", serde_json::to_vec(&m)?.as_slice())
            .map_err(to_io)?;
        meta.insert("size_start", le_u32s(&model.size_start).as_slice())
            .map_err(to_io)?;
        let mut terms = txn.open_table(TERMS).map_err(to_io)?;
        let mut links = txn.open_table(LINKS).map_err(to_io)?;
        for (id, term) in model.terms.iter().enumerate() {
            terms.insert(id as u32, term.as_str()).map_err(to_io)?;
            let a = model.link_offsets[id] as usize;
            let b = model.link_offsets[id + 1] as usize;
            links
                .insert(id as u32, le_u32s(&model.links[a..b]).as_slice())
                .map_err(to_io)?;
        }
        let mut concepts = txn.open_table(CONCEPTS).map_err(to_io)?;
        let mut cats = txn.open_table(CONCEPT_CATS).map_err(to_io)?;
        for (c, id) in model.concept_ids.iter().enumerate() {
            concepts.insert(c as u32, id.as_str()).map_err(to_io)?;
            let a = model.cat_offsets[c] as usize;
            let b = model.cat_offsets[c + 1] as usize;
            cats.insert(c as u32, le_u32s(&model.cats[a..b]).as_slice())
                .map_err(to_io)?;
        }
        let mut names = txn.open_table(CATEGORIES).map_err(to_io)?;
        for (k, name) in model.category_names.iter().enumerate() {
            names.insert(k as u32, name.as_str()).map_err(to_io)?;
        }
        let mut grams = txn.open_table(GRAMS).map_err(to_io)?;
        for (g, gram) in model.grams.iter().enumerate() {
            let a = model.posting_offsets[g] as usize;
            let b = model.posting_offsets[g + 1] as usize;
            grams
                .insert(gram.as_str(), le_u32s(&model.postings[a..b]).as_slice())
                .map_err(to_io)?;
        }
    }
    txn.commit().map_err(to_io)?;
    Ok(())
}

pub struct Redb {
    // Kept so the database (and its shared file lock) lives as long as the tables.
    _db: ReadOnlyDatabase,
    meta: Meta,
    size_start: Vec<u32>,
    n_terms: usize,
    terms: ReadOnlyTable<u32, &'static str>,
    links: ReadOnlyTable<u32, &'static [u8]>,
    concepts: ReadOnlyTable<u32, &'static str>,
    concept_cats: ReadOnlyTable<u32, &'static [u8]>,
    categories: ReadOnlyTable<u32, &'static str>,
    grams: ReadOnlyTable<&'static str, &'static [u8]>,
}

impl Redb {
    /// With `validate`, redb checks the integrity of the whole file at open.
    pub fn open(path: &Path, validate: bool) -> Result<Self> {
        let db = Builder::new()
            .set_check_integrity_on_open(validate)
            .open_read_only(path)
            .map_err(lib)?;
        let txn = db.begin_read().map_err(lib)?;
        let meta_table = txn.open_table(META).map_err(lib)?;
        let meta_bytes = meta_table
            .get("meta")
            .map_err(lib)?
            .ok_or(Error::Invalid("metadata"))?;
        let meta: Meta =
            serde_json::from_slice(meta_bytes.value()).map_err(|_| Error::Invalid("metadata"))?;
        if meta.format_version != FORMAT_VERSION {
            return Err(Error::Invalid("metadata version"));
        }
        let size_bytes = meta_table
            .get("size_start")
            .map_err(lib)?
            .ok_or(Error::Invalid("size table"))?;
        let list = LeBytes(size_bytes.value());
        let size_start: Vec<u32> = (0..list.len()).map(|i| list.get(i)).collect();
        let terms = txn.open_table(TERMS).map_err(lib)?;
        let n_terms = terms.len().map_err(lib)? as usize;
        Ok(Self {
            meta,
            size_start,
            n_terms,
            terms,
            links: txn.open_table(LINKS).map_err(lib)?,
            concepts: txn.open_table(CONCEPTS).map_err(lib)?,
            concept_cats: txn.open_table(CONCEPT_CATS).map_err(lib)?,
            categories: txn.open_table(CATEGORIES).map_err(lib)?,
            grams: txn.open_table(GRAMS).map_err(lib)?,
            _db: db,
        })
    }
}

/// A posting list borrowed from redb's page cache.
pub struct RedbList<'a>(redb::AccessGuard<'a, &'static [u8]>);

impl PostingList for RedbList<'_> {
    fn len(&self) -> usize {
        self.0.value().len() / 4
    }
    fn get(&self, i: usize) -> u32 {
        LeBytes(self.0.value()).get(i)
    }
}

impl IndexView for Redb {
    type List<'a> = RedbList<'a>;

    fn meta(&self) -> Result<Meta> {
        Ok(self.meta.clone())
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
    fn postings<'a>(&'a self, gram: &str) -> Result<Option<RedbList<'a>>> {
        Ok(self.grams.get(gram).map_err(lib)?.map(RedbList))
    }
    fn term(&self, id: u32) -> Result<Cow<'_, str>> {
        let guard = self
            .terms
            .get(id)
            .map_err(lib)?
            .ok_or(Error::Invalid("term ID"))?;
        Ok(Cow::Owned(guard.value().to_owned()))
    }
    fn concepts(&self, id: u32) -> Result<Vec<(String, bool, Vec<String>)>> {
        let links = self
            .links
            .get(id)
            .map_err(lib)?
            .ok_or(Error::Invalid("links"))?;
        let links = LeBytes(links.value());
        (0..links.len())
            .map(|i| {
                let link = links.get(i);
                let c = link >> 1;
                let concept = self
                    .concepts
                    .get(c)
                    .map_err(lib)?
                    .ok_or(Error::Invalid("concept ID"))?
                    .value()
                    .to_owned();
                let cats = self
                    .concept_cats
                    .get(c)
                    .map_err(lib)?
                    .ok_or(Error::Invalid("categories"))?;
                let cats = LeBytes(cats.value());
                let names = (0..cats.len())
                    .map(|k| {
                        Ok(self
                            .categories
                            .get(cats.get(k))
                            .map_err(lib)?
                            .ok_or(Error::Invalid("category name"))?
                            .value()
                            .to_owned())
                    })
                    .collect::<Result<_>>()?;
                Ok((concept, link & 1 == 1, names))
            })
            .collect()
    }
}

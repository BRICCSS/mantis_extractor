//! The five candidate formats behind one enum.

pub mod custom;
pub mod db;
pub mod header;
pub mod zerocopy;

use std::path::Path;

use crate::model::{Model, Result};

/// File bytes, either memory-mapped or owned (tests).
pub enum Bytes {
    Map(memmap2::Mmap),
    Owned(Vec<u8>),
}

impl Bytes {
    pub fn map(path: &Path) -> Result<Self> {
        let file = std::fs::File::open(path)?;
        // SAFETY: the evaluation never modifies an index file while it is mapped; rebuilds write
        // a new file (R2.11). The swap test probes what the OS does when someone tries anyway.
        Ok(Self::Map(unsafe { memmap2::Mmap::map(&file)? }))
    }
}

impl std::ops::Deref for Bytes {
    type Target = [u8];
    fn deref(&self) -> &[u8] {
        match self {
            Self::Map(m) => m,
            Self::Owned(v) => v,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Format {
    Custom,
    Fst,
    Rkyv,
    Postcard,
    Redb,
}

impl Format {
    pub const ALL: [Format; 5] = [
        Format::Custom,
        Format::Fst,
        Format::Rkyv,
        Format::Postcard,
        Format::Redb,
    ];

    pub fn name(self) -> &'static str {
        match self {
            Self::Custom => "custom-mmap",
            Self::Fst => "fst-mmap",
            Self::Rkyv if cfg!(feature = "rkyv64") => "rkyv64-mmap",
            Self::Rkyv => "rkyv-mmap",
            Self::Postcard => "postcard",
            Self::Redb => "redb",
        }
    }

    pub fn parse(name: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|f| f.name() == name)
    }

    pub fn extension(self) -> &'static str {
        match self {
            Self::Custom => "custom.idx",
            Self::Fst => "fst.idx",
            Self::Rkyv if cfg!(feature = "rkyv64") => "rkyv64.idx",
            Self::Rkyv => "rkyv.idx",
            Self::Postcard => "postcard.idx",
            Self::Redb => "redb",
        }
    }

    /// What "validate" and "trust" mean for this format, as shown in reports.
    pub fn modes(self) -> (&'static str, &'static str) {
        match self {
            Self::Custom | Self::Fst => (
                "checksum and full structural check",
                "header and section bounds only; every read bounds-checked",
            ),
            Self::Rkyv => (
                "checksum and rkyv bytecheck",
                "header only; access_unchecked (unsound on a damaged file)",
            ),
            Self::Postcard => ("checksum, then deserialize", "deserialize without checksum"),
            Self::Redb => ("redb integrity check on open", "redb default open"),
        }
    }

    pub fn write(self, model: &Model, path: &Path) -> std::io::Result<()> {
        match self {
            Self::Custom => custom::write(model, path, false),
            Self::Fst => custom::write(model, path, true),
            Self::Rkyv => zerocopy::write_rkyv(model, path),
            Self::Postcard => zerocopy::write_postcard(model, path),
            Self::Redb => db::write(model, path, crate::model::FORMAT_VERSION),
        }
    }

    pub fn open(self, path: &Path, validate: bool) -> Result<Opened> {
        Ok(match self {
            Self::Custom | Self::Fst => Opened::Custom(custom::Custom::open(path, validate)?),
            Self::Rkyv => Opened::Rkyv(zerocopy::Rkyv::open(path, validate)?),
            Self::Postcard => Opened::Postcard(zerocopy::open_postcard(path, validate)?),
            Self::Redb => Opened::Redb(db::Redb::open(path, validate)?),
        })
    }
}

/// An open index of any format.
// A process holds only a few of these, so the size difference between variants doesn't matter.
#[allow(clippy::large_enum_variant)]
pub enum Opened {
    Custom(custom::Custom),
    Rkyv(zerocopy::Rkyv),
    Postcard(Model),
    Redb(db::Redb),
}

/// Run `$body` with `$v` bound to the concrete view, so retrieval is monomorphized per format.
#[macro_export]
macro_rules! with_view {
    ($opened:expr, $v:ident => $body:expr) => {
        match $opened {
            $crate::formats::Opened::Custom($v) => $body,
            $crate::formats::Opened::Rkyv($v) => $body,
            $crate::formats::Opened::Postcard($v) => $body,
            $crate::formats::Opened::Redb($v) => $body,
        }
    };
}

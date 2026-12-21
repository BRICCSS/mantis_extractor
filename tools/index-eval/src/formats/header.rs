//! The 64-byte header used by the custom, fst, rkyv and postcard files.
//!
//! Layout (little-endian): magic `MANTIS\0\0` (8), format ID u32, format version u32, body length
//! u64, CRC-32 of the body u32, then zero padding to 64 bytes. The body starts at byte 64, which
//! keeps it 16-byte aligned in a page-aligned memory map (rkyv needs that).

use crate::model::{Error, FORMAT_VERSION, Result};

pub const LEN: usize = 64;
const MAGIC: &[u8; 8] = b"MANTIS\0\0";

pub fn write(format_id: u32, body: &[u8]) -> [u8; LEN] {
    let mut h = [0u8; LEN];
    h[..8].copy_from_slice(MAGIC);
    h[8..12].copy_from_slice(&format_id.to_le_bytes());
    h[12..16].copy_from_slice(&FORMAT_VERSION.to_le_bytes());
    h[16..24].copy_from_slice(&(body.len() as u64).to_le_bytes());
    h[24..28].copy_from_slice(&crc32fast::hash(body).to_le_bytes());
    h
}

/// Check the header and return the body. With `verify_checksum`, the whole body is hashed.
pub fn body(file: &[u8], format_id: u32, verify_checksum: bool) -> Result<&[u8]> {
    let h = file
        .get(..LEN)
        .ok_or(Error::Invalid("file shorter than header"))?;
    if &h[..8] != MAGIC {
        return Err(Error::Invalid("magic"));
    }
    let word = |at: usize| u32::from_le_bytes([h[at], h[at + 1], h[at + 2], h[at + 3]]);
    if word(8) != format_id {
        return Err(Error::Invalid("format ID"));
    }
    if word(12) != FORMAT_VERSION {
        return Err(Error::Invalid("format version"));
    }
    let len = u64::from_le_bytes(h[16..24].try_into().expect("8 bytes"));
    let body = usize::try_from(len)
        .ok()
        .and_then(|len| file.get(LEN..LEN.checked_add(len)?))
        .ok_or(Error::Invalid("body length"))?;
    if body.len() != file.len() - LEN {
        return Err(Error::Invalid("trailing bytes"));
    }
    if verify_checksum && crc32fast::hash(body) != word(24) {
        return Err(Error::Invalid("checksum"));
    }
    Ok(body)
}

/// Offsets inside the header, for the robustness tests.
pub const VERSION_OFFSET: usize = 12;
pub const CRC_OFFSET: usize = 24;

/// Recompute the checksum after a deliberate edit (a "hostile" file with a valid checksum).
pub fn reseal(file: &mut [u8]) {
    if file.len() >= LEN {
        let crc = crc32fast::hash(&file[LEN..]);
        file[CRC_OFFSET..CRC_OFFSET + 4].copy_from_slice(&crc.to_le_bytes());
    }
}

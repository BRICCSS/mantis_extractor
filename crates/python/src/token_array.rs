//! Tokens from an integer array, for the spaCy component.
//!
//! The component reads a `Doc` with `doc.to_array(...)` and passes the array here. This module
//! knows only the column layout below, not spaCy: POS and lemma values are opaque integers that
//! the caller identifies through [`Codes`].

use speed_metal_oxide::Token;

/// Number of columns, in this order: character offset (`IDX`), length in characters (`LENGTH`),
/// `IS_PUNCT`, `IS_SPACE`, `IS_BRACKET`, `LIKE_NUM`, `IS_STOP`, `POS`, `LEMMA`.
pub const COLUMNS: usize = 9;

const IDX: usize = 0;
const LENGTH: usize = 1;
const IS_PUNCT: usize = 2;
const IS_SPACE: usize = 3;
const IS_BRACKET: usize = 4;
const LIKE_NUM: usize = 5;
const IS_STOP: usize = 6;
const POS: usize = 7;
const LEMMA: usize = 8;

/// How to read the POS and lemma columns, and whether to use `IS_STOP`.
pub struct Codes {
    /// POS values for `ADP`, `DET` and `CONJ`, the only tags the span rules test (reference §5a).
    pub pos: [u64; 3],
    /// Lemma values of the negation words, with the words themselves.
    pub negations: Vec<(u64, String)>,
    /// Whether `IS_STOP` marks stopwords; when false the column is ignored.
    pub use_is_stop: bool,
}

/// Tokens borrowing the text, with each token's character offsets for building results.
pub struct Decoded<'a> {
    pub tokens: Vec<Token<'a>>,
    pub char_starts: Vec<usize>,
    pub char_ends: Vec<usize>,
}

/// Converts nondecreasing character offsets to byte offsets in one pass over the text.
struct CharWalk<'a> {
    chars: std::str::Chars<'a>,
    char_pos: usize,
    byte_pos: usize,
}

impl CharWalk<'_> {
    fn byte_at(&mut self, char_offset: usize) -> Option<usize> {
        if char_offset < self.char_pos {
            return None;
        }
        while self.char_pos < char_offset {
            self.byte_pos += self.chars.next()?.len_utf8();
            self.char_pos += 1;
        }
        Some(self.byte_pos)
    }
}

fn flag(row: &[u64], column: usize) -> bool {
    row[column] != 0
}

/// Decode `rows` (row-major, [`COLUMNS`] values per token) against `text`. Errors name the
/// token row, never text (R12.2). The core checks that the tokens tile the text.
pub fn decode<'a>(text: &'a str, rows: &[u64], codes: &'a Codes) -> Result<Decoded<'a>, String> {
    if rows.len() % COLUMNS != 0 {
        return Err(format!("token array must have {COLUMNS} columns"));
    }
    let count = rows.len() / COLUMNS;
    let ascii = text.is_ascii();
    let mut walk = CharWalk {
        chars: text.chars(),
        char_pos: 0,
        byte_pos: 0,
    };
    let mut bytes = Vec::with_capacity(count);
    let mut char_starts = Vec::with_capacity(count);
    let mut char_ends = Vec::with_capacity(count);
    let mut previous_end = 0;
    for (i, row) in rows.chunks_exact(COLUMNS).enumerate() {
        let invalid = || format!("invalid offsets in token array row {i}");
        let start = usize::try_from(row[IDX]).map_err(|_| invalid())?;
        let length = usize::try_from(row[LENGTH]).map_err(|_| invalid())?;
        let end = start.checked_add(length).ok_or_else(invalid)?;
        // Tokens come in text order and don't overlap.
        if start < previous_end {
            return Err(invalid());
        }
        previous_end = end;
        let (start_byte, end_byte) = if ascii {
            (start, end)
        } else {
            let start_byte = walk.byte_at(start).ok_or_else(invalid)?;
            (start_byte, walk.byte_at(end).ok_or_else(invalid)?)
        };
        if text.get(start_byte..end_byte).is_none() {
            return Err(invalid());
        }
        bytes.push((start_byte, end_byte));
        char_starts.push(start);
        char_ends.push(end);
    }
    let mut tokens = Vec::with_capacity(count);
    for (i, row) in rows.chunks_exact(COLUMNS).enumerate() {
        let (start, end) = bytes[i];
        let next = bytes.get(i + 1).map_or(text.len(), |&(next, _)| next);
        let whitespace_after = (end <= next)
            .then(|| text.get(end..next))
            .flatten()
            .ok_or_else(|| format!("invalid offsets in token array row {i}"))?;
        let pos = match row[POS] {
            0 => None,
            value if value == codes.pos[0] => Some("ADP"),
            value if value == codes.pos[1] => Some("DET"),
            value if value == codes.pos[2] => Some("CONJ"),
            // Any other tag fails every POS test in the span rules.
            _ => Some(""),
        };
        // QuickUMLS reads spaCy's lemma_, which is "" without a lemmatizer, so a lemma is always
        // given and only the negation words matter (proposal §1).
        let lemma = codes
            .negations
            .iter()
            .find(|(value, _)| *value == row[LEMMA])
            .map_or("", |(_, word)| word.as_str());
        tokens.push(Token {
            start,
            end,
            // Checked in the first pass.
            text: text.get(start..end).unwrap_or_default(),
            whitespace_after,
            is_punct: flag(row, IS_PUNCT),
            is_space: flag(row, IS_SPACE),
            is_bracket: flag(row, IS_BRACKET),
            like_num: flag(row, LIKE_NUM),
            is_stop: codes.use_is_stop && flag(row, IS_STOP),
            pos,
            lemma: Some(lemma),
        });
    }
    Ok(Decoded {
        tokens,
        char_starts,
        char_ends,
    })
}

use unicode_segmentation::UnicodeSegmentation;

/// A token in the original input, with optional annotations supplied by the caller.
#[derive(Clone, Debug)]
pub struct Token<'a> {
    /// Inclusive UTF-8 byte offset.
    pub start: usize,
    /// Exclusive UTF-8 byte offset, excluding trailing whitespace.
    pub end: usize,
    /// Original token text.
    pub text: &'a str,
    /// Whitespace between this token and the next.
    pub whitespace_after: &'a str,
    /// Whether this is punctuation.
    pub is_punct: bool,
    /// Whether this token consists of whitespace.
    pub is_space: bool,
    /// Whether this token is a bracket.
    pub is_bracket: bool,
    /// Whether this token resembles a number.
    pub like_num: bool,
    /// Optional part-of-speech tag. Missing tags fail every POS comparison.
    pub pos: Option<&'a str>,
    /// Optional lemma. Negation checks fall back to lowercased token text.
    pub lemma: Option<&'a str>,
}

/// Produces tokens with byte offsets into the supplied text.
pub trait Tokenizer {
    /// Segment a document, preserving its original text and whitespace.
    fn tokenize<'a>(&self, text: &'a str) -> Vec<Token<'a>>;
}

/// UAX #29 word-boundary segments. Whitespace follows the preceding token;
/// leading whitespace forms a token. Keeps internal word punctuation as part
/// of the word. Marks ASCII punctuation, common typographic punctuation and
/// brackets, and numeric strings with optional decimal/group separators.
/// Supplies neither lemmas nor POS tags.
#[derive(Default)]
pub struct SimpleTokenizer;

impl Tokenizer for SimpleTokenizer {
    fn tokenize<'a>(&self, text: &'a str) -> Vec<Token<'a>> {
        let mut tokens: Vec<Token<'a>> = Vec::new();
        for (start, word) in text.split_word_bound_indices() {
            let end = start + word.len();
            let is_space = word.chars().all(char::is_whitespace);
            if is_space {
                if let Some(previous) = tokens.last_mut() {
                    if previous.is_space {
                        previous.end = end;
                        previous.text = &text[previous.start..end];
                    } else {
                        previous.whitespace_after = &text[previous.end..end];
                    }
                    continue;
                }
            }
            let is_bracket = matches!(
                word,
                "(" | ")" | "[" | "]" | "{" | "}" | "（" | "）" | "【" | "】"
            );
            let is_punct = is_bracket
                || crate::QUICKUMLS_DASHES.contains(&word)
                || word.chars().all(|c| {
                    c.is_ascii_punctuation()
                        || matches!(
                            c,
                            '\u{2010}'..='\u{2027}' | '«' | '»' | '。' | '、' | '，' | '！' | '？'
                        )
                });
            let like_num = word
                .split(['.', ','])
                .all(|part| !part.is_empty() && part.chars().all(char::is_numeric));
            tokens.push(Token {
                start,
                end,
                text: word,
                whitespace_after: "",
                is_punct,
                is_space,
                is_bracket,
                like_num,
                pos: None,
                lemma: None,
            });
        }
        tokens
    }
}

/// Convert a UTF-8 byte boundary to a Python-style character offset.
/// Returns None for out-of-range offsets or offsets inside a scalar value.
pub fn byte_to_char_offset(text: &str, offset: usize) -> Option<usize> {
    text.get(..offset).map(|prefix| prefix.chars().count())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn boundaries_and_whitespace_round_trip() {
        // Reference §5 token fields; UAX #29 is the M1 stand-in for spaCy.
        let text = " \tÉon's  3.5—(猫)\n";
        let tokens = SimpleTokenizer.tokenize(text);
        assert_eq!(
            tokens.iter().map(|t| t.text).collect::<Vec<_>>(),
            [" \t", "Éon's", "3.5", "—", "(", "猫", ")"]
        );
        assert!(tokens[0].is_space);
        assert_eq!(tokens[1].whitespace_after, "  ");
        assert!(tokens[2].like_num);
        assert!(tokens[3].is_punct);
        assert!(tokens[4].is_bracket);
        assert_eq!(tokens.last().unwrap().whitespace_after, "\n");
        for token in tokens {
            assert_eq!(&text[token.start..token.end], token.text);
            assert_eq!((token.pos, token.lemma), (None, None));
        }
        assert!(SimpleTokenizer.tokenize("").is_empty());
        assert_eq!(byte_to_char_offset("猫é", 3), Some(1));
        assert_eq!(byte_to_char_offset("猫é", 1), None);
        assert_eq!(byte_to_char_offset("猫é", 6), None);
    }
}

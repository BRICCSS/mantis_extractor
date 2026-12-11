use std::borrow::Cow;
use std::collections::HashSet;

use thiserror::Error;

use crate::Token;

/// Negation lemmas exempted from the stopword start rule by QuickUMLS.
pub const QUICKUMLS_NEGATIONS: &[&str] = &["none", "non", "neither", "nor", "no", "not"];

/// Punctuation accepted inside a QuickUMLS span, in addition to brackets.
pub const QUICKUMLS_DASHES: &[&str] = &[
    "-", "~", "\u{ad}", "֊", "־", "᐀", "᠆", "‐", "‑", "‒", "–", "—", "―", "⁓", "⁻", "₋", "−", "⸗",
    "⸺", "⸻", "〜", "〰", "゠", "︱", "︲", "﹘", "﹣", "－",
];

/// Collect caller-supplied stopwords, ignoring empty entries and preserving case.
pub fn collect_stopwords(words: impl IntoIterator<Item = impl Into<String>>) -> HashSet<String> {
    words
        .into_iter()
        .map(Into::into)
        .filter(|word| !word.is_empty())
        .collect()
}

/// Inputs to the syntax-aware window rules. Stopword comparisons are case-sensitive.
#[derive(Debug, Clone)]
pub struct SpanRules {
    /// Stopwords supplied by the caller. Empty by default.
    pub stopwords: HashSet<String>,
    /// Lemmas exempted from the stopword start check. The end rule still applies.
    pub negations: HashSet<String>,
    /// Punctuation allowed inside a span.
    pub valid_punctuation: HashSet<String>,
    /// Stop window growth at an invalid middle token. Disable to reproduce
    /// the apparent token-versus-index comparison bug in QuickUMLS §5a.
    pub stop_at_invalid_middle: bool,
}

impl Default for SpanRules {
    fn default() -> Self {
        Self {
            stopwords: HashSet::new(),
            negations: QUICKUMLS_NEGATIONS
                .iter()
                .copied()
                .map(String::from)
                .collect(),
            valid_punctuation: QUICKUMLS_DASHES.iter().copied().map(String::from).collect(),
            stop_at_invalid_middle: true,
        }
    }
}

/// A window before query normalization.
pub struct CandidateSpan<'a> {
    /// Inclusive byte offset in the original text.
    pub start: usize,
    /// Exclusive byte offset in the original text.
    pub end: usize,
    /// Original text of the window, with DET tokens omitted in syntax-aware mode.
    pub text: Cow<'a, str>,
    /// Number of scalar values in the original interval, including omitted tokens.
    pub char_length: usize,
    /// Number of tokens in the window, counting DET and stopword tokens, as `window` does
    /// (reference §5a).
    pub token_count: usize,
}

/// Supplied token ranges, text or whitespace disagree with the source.
#[derive(Debug, Error, PartialEq, Eq)]
#[error("invalid token at index {0}")]
pub struct InvalidToken(pub usize);

fn validate(text: &str, tokens: &[Token<'_>]) -> Result<(), InvalidToken> {
    let mut next_start = None;
    for (i, token) in tokens.iter().enumerate() {
        let next = token
            .end
            .checked_add(token.whitespace_after.len())
            .ok_or(InvalidToken(i))?;
        if token.start >= token.end
            || next_start.is_some_and(|n| n != token.start)
            || text.get(token.start..token.end) != Some(token.text)
            || text.get(token.end..next) != Some(token.whitespace_after)
            || !token.whitespace_after.chars().all(char::is_whitespace)
        {
            return Err(InvalidToken(i));
        }
        next_start = Some(next);
    }
    Ok(())
}

fn valid_token(token: &Token<'_>) -> bool {
    !token.is_punct && !token.is_space && !matches!(token.pos, Some("ADP" | "DET" | "CONJ"))
}

impl SpanRules {
    /// A stopword is marked by the caller (`Token::is_stop`) or listed in `stopwords`
    /// by its exact text (reference §5a).
    fn is_stopword(&self, token: &Token<'_>) -> bool {
        token.is_stop || self.stopwords.contains(token.text)
    }

    fn valid_start(&self, token: &Token<'_>) -> bool {
        if token.like_num {
            return false;
        }
        if !self.is_stopword(token) {
            return true;
        }
        let lemma = token
            .lemma
            .map(Cow::Borrowed)
            .unwrap_or_else(|| Cow::Owned(token.text.to_lowercase()));
        self.negations.contains(lemma.as_ref())
    }

    fn valid_middle(&self, token: &Token<'_>) -> bool {
        (!token.is_punct && !token.is_space)
            || token.is_bracket
            || self.valid_punctuation.contains(token.text)
    }

    /// Visit windows in start-token order, shortest first at each start.
    /// Tokens must be adjacent after accounting for whitespace_after. A missing
    /// POS matches no excluded tag, and a missing lemma uses lowercased text.
    /// An invalid token returns an error before any windows are visited.
    pub fn visit_spans<'a>(
        &self,
        text: &'a str,
        tokens: &[Token<'_>],
        window: usize,
        min_match_length: usize,
        ignore_syntax: bool,
        mut visit: impl FnMut(CandidateSpan<'a>),
    ) -> Result<(), InvalidToken> {
        validate(text, tokens)?;
        for (i, first) in tokens.iter().enumerate() {
            if !ignore_syntax && !valid_token(first) {
                continue;
            }
            // The final-token shortcut in §5a checks the end rule, bypassing
            // the usual single-token compensation for a numeric start.
            let skip_single = !ignore_syntax && i + 1 < tokens.len() && !self.valid_start(first);
            for (j, last) in tokens[i..].iter().take(window).enumerate() {
                if !ignore_syntax {
                    if self.stop_at_invalid_middle && !self.valid_middle(last) {
                        break;
                    }
                    if (j == 0 && skip_single) || !valid_token(last) || self.is_stopword(last) {
                        continue;
                    }
                }
                let mut start = first.start;
                let mut end = last.end;
                if !ignore_syntax {
                    // The span text is trimmed below, so the interval is trimmed with it and the
                    // reported offsets always slice to the reported text. A token can begin with
                    // whitespace: UAX #29 (WB4) attaches format characters such as U+200E to the
                    // space before them, so SimpleTokenizer yields " \u{200E}" as one token.
                    let raw = &text[start..end];
                    start += raw.len() - raw.trim_start().len();
                    end -= raw.len() - raw.trim_end().len();
                    if start >= end {
                        continue;
                    }
                }
                let raw = &text[start..end];
                let char_length = raw.chars().count();
                if char_length < min_match_length {
                    continue;
                }
                let span_tokens = &tokens[i..=i + j];
                let span_text = if ignore_syntax {
                    Cow::Borrowed(raw)
                } else if span_tokens.iter().any(|t| t.pos == Some("DET")) {
                    let mut joined = String::new();
                    for token in span_tokens.iter().filter(|t| t.pos != Some("DET")) {
                        joined.push_str(token.text);
                        joined.push_str(token.whitespace_after);
                    }
                    Cow::Owned(joined.trim().to_owned())
                } else {
                    Cow::Borrowed(raw)
                };
                visit(CandidateSpan {
                    start,
                    end,
                    text: span_text,
                    char_length,
                    token_count: j + 1,
                });
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{SimpleTokenizer, Tokenizer};

    #[test]
    fn stopword_lines_yield_only_listed_words() {
        // Reference §5a uses exact, case-sensitive token text for stopword lookup.
        let file = "\n of  \r\n\t\r\nThe\nof\n";
        assert_eq!(
            collect_stopwords(file.lines().map(str::trim)),
            HashSet::from(["of".to_owned(), "The".to_owned()])
        );
        assert!(collect_stopwords(["", ""]).is_empty());
    }

    #[test]
    fn start_predicate_uses_supplied_lemma_or_lowercase_fallback() {
        // Reference §5a: stopword lookup is exact, and only a negation lemma
        // exempts a stopword. M1 supplies lowercase text when there is no lemma.
        let mut tokens = SimpleTokenizer.tokenize("NO nor 123");
        let mut rules = SpanRules::default();
        rules.stopwords.insert("NO".into());
        assert!(rules.valid_start(&tokens[0]));
        tokens[0].lemma = Some("other");
        assert!(!rules.valid_start(&tokens[0]));
        rules.negations.insert("other".into());
        assert!(rules.valid_start(&tokens[0]));
        assert!(!rules.valid_start(&tokens[2]));
        for pos in ["ADP", "DET", "CONJ"] {
            tokens[1].pos = Some(pos);
            assert!(!valid_token(&tokens[1]));
        }
    }

    #[test]
    fn caller_marked_stopwords_act_like_listed_ones() {
        // Reference §5a: a stopword can't start a span unless its lemma is a negation, and
        // can't end one. M6: a token marked `is_stop` is a stopword whatever its text.
        let text = "the amber no ash of";
        let tokens = SimpleTokenizer.tokenize(text);
        let listed = SpanRules {
            stopwords: collect_stopwords(["the", "no", "of"]),
            ..Default::default()
        };
        let mut marked_tokens = tokens.clone();
        for token in &mut marked_tokens {
            token.is_stop = matches!(token.text, "the" | "no" | "of");
        }
        let marked = SpanRules::default();
        assert!(!marked.valid_start(&marked_tokens[0]));
        assert!(marked.valid_start(&marked_tokens[2]), "negation exemption");
        for ignore_syntax in [false, true] {
            assert_eq!(
                spans(&marked, text, &marked_tokens, 5, 1, ignore_syntax),
                spans(&listed, text, &tokens, 5, 1, ignore_syntax)
            );
        }
        let found = spans(&marked, text, &marked_tokens, 5, 1, false);
        assert!(found.iter().all(|s| !s.2.ends_with(" of")));
        assert!(found.iter().any(|s| s.2 == "no ash"));
        assert!(!found.iter().any(|s| s.2 == "the"));
    }

    #[test]
    fn invalid_middle_and_final_numeric_shortcut() {
        // Reference §5a: punctuation blocks growth; final numeric token passes end rule.
        let text = "oak, ash 123";
        let tokens = SimpleTokenizer.tokenize(text);
        let mut rules = SpanRules::default();
        for stop in [true, false] {
            rules.stop_at_invalid_middle = stop;
            let mut found = Vec::new();
            rules
                .visit_spans(text, &tokens, 4, 1, false, |s| {
                    found.push(s.text.into_owned())
                })
                .unwrap();
            assert_eq!(found.iter().any(|s| s == "oak, ash"), !stop);
            assert_eq!(found.iter().filter(|s| *s == "123").count(), 1);
        }
    }

    type Seen = (usize, usize, String, usize, usize);

    fn spans(
        rules: &SpanRules,
        text: &str,
        tokens: &[Token<'_>],
        window: usize,
        min_match_length: usize,
        ignore_syntax: bool,
    ) -> Vec<Seen> {
        let mut found = Vec::new();
        rules
            .visit_spans(text, tokens, window, min_match_length, ignore_syntax, |s| {
                found.push((
                    s.start,
                    s.end,
                    s.text.into_owned(),
                    s.char_length,
                    s.token_count,
                ))
            })
            .unwrap();
        found
    }

    #[test]
    fn filtering_the_widest_pass_gives_each_narrower_pass() {
        // Proposal §1: window only caps the inner loop and min_match_length only skips a span,
        // so the spans of visit_spans(W, m) with token_count <= w and char_length >= m' are
        // exactly visit_spans(w, m'), in the same order. token_count counts DET and stopword
        // tokens, as QuickUMLS's window does (reference §5a).
        use crate::test_support::{FILLER, Rng, STOPWORDS, text};
        let mut rng = Rng(5);
        let words: Vec<String> = FILLER
            .iter()
            .map(|w| (*w).to_owned())
            .chain(["amber spindle".into(), "cinder whorl".into(), "猫 é".into()])
            .collect();
        let mut checked = 0;
        for _ in 0..300 {
            let text = text(&mut rng, &words);
            let mut tokens = SimpleTokenizer.tokenize(&text);
            for token in &mut tokens {
                token.pos = match rng.below(6) {
                    0 => Some("DET"),
                    1 => Some("ADP"),
                    2 => Some("NOUN"),
                    _ => None,
                };
            }
            let mut rules = SpanRules {
                stop_at_invalid_middle: rng.chance(50),
                ..Default::default()
            };
            if rng.chance(70) {
                rules.stopwords = collect_stopwords(STOPWORDS.iter().copied());
            }
            for ignore_syntax in [false, true] {
                let widest = rng.below(9);
                let shortest = rng.below(6);
                let all = spans(&rules, &text, &tokens, widest, shortest, ignore_syntax);
                for span in &all {
                    let (start, end, _, _, count) = span;
                    let first = tokens.iter().position(|t| t.start == *start).unwrap();
                    let last = tokens.iter().position(|t| t.end == *end).unwrap();
                    assert_eq!(*count, last - first + 1);
                }
                for window in 0..=widest {
                    for min_match_length in shortest..shortest + 8 {
                        let filtered: Vec<_> = all
                            .iter()
                            .filter(|s| s.4 <= window && s.3 >= min_match_length)
                            .cloned()
                            .collect();
                        let alone = spans(
                            &rules,
                            &text,
                            &tokens,
                            window,
                            min_match_length,
                            ignore_syntax,
                        );
                        assert_eq!(filtered, alone, "window {window}, min {min_match_length}");
                        checked += 1;
                    }
                }
            }
        }
        assert!(checked > 10_000);
    }

    #[test]
    fn validates_external_tokens_before_emitting() {
        // Reference §§5–6 require offsets into the original text. Errors omit the input.
        let text = "猫 ash";
        let mut tokens = SimpleTokenizer.tokenize(text);
        tokens[1].start = 1;
        let invalid = SpanRules::default().visit_spans(text, &tokens, 3, 1, true, |_| panic!());
        assert_eq!(invalid, Err(InvalidToken(1)));
    }

    #[test]
    fn interval_is_trimmed_with_the_text() {
        // UAX #29 (WB4) attaches U+200E to the space before it, so the built-in tokenizer
        // yields " \u{200E}" as one token. Spans starting there report the interval of their
        // trimmed text, so the offsets slice to it (M7 found the start one byte early).
        let text = "a \u{200E}spindle b";
        let tokens = SimpleTokenizer.tokenize(text);
        let texts: Vec<_> = tokens.iter().map(|t| t.text).collect();
        assert_eq!(texts, ["a", " \u{200E}", "spindle", "b"]);
        let found = spans(&SpanRules::default(), text, &tokens, 2, 1, false);
        for (start, end, span_text, char_length, _) in &found {
            assert_eq!(&text[*start..*end], span_text);
            assert_eq!(*char_length, span_text.chars().count());
        }
        assert!(found.contains(&(2, 12, "\u{200E}spindle".to_owned(), 8, 2)));
        // Syntax-blind spans keep the untrimmed interval, whose text is also untrimmed.
        let blind = spans(&SpanRules::default(), text, &tokens, 2, 1, true);
        assert!(blind.contains(&(1, 12, " \u{200E}spindle".to_owned(), 9, 2)));
    }
}

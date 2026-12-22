//! Index and query normalization.

use std::borrow::Cow;

use deunicode::deunicode_with_tofu_cow;
use thiserror::Error;
use unicode_normalization::UnicodeNormalization;

/// Settings recorded with the vocabulary and reused at query time.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BuildOptions {
    /// Language code retained by the vocabulary loader (defaults to ENG).
    pub language: String,
    /// Lowercase every indexed term and query.
    pub lowercase: bool,
    /// Transliterate to ASCII before the final NFKD normalization.
    pub normalize_unicode: bool,
}

impl Default for BuildOptions {
    fn default() -> Self {
        Self {
            language: "ENG".into(),
            lowercase: false,
            normalize_unicode: false,
        }
    }
}

/// Uppercase preservation conflicts with a lowercased vocabulary.
#[derive(Debug, Error, PartialEq, Eq)]
#[error("keep_uppercase requires a case-sensitive index")]
pub struct IncompatibleCaseOptions;

fn fold(text: &str, enabled: bool) -> Cow<'_, str> {
    if enabled {
        deunicode_with_tofu_cow(text, "")
    } else {
        Cow::Borrowed(text)
    }
}

fn is_upper(text: &str) -> bool {
    // Titlecase letters are cased but satisfy neither is_lowercase nor is_uppercase.
    let mut has_upper = false;
    for c in text.chars() {
        if c.is_uppercase() {
            has_upper = true;
        } else if c.is_lowercase() || c.to_lowercase().ne(c.to_uppercase()) {
            return false;
        }
    }
    has_upper
}

impl BuildOptions {
    /// Strip, apply index case and folding rules, then decompose a vocabulary term.
    pub fn index_term(&self, term: &str) -> String {
        let term = term.trim();
        let term = if self.lowercase {
            Cow::Owned(term.to_lowercase())
        } else {
            Cow::Borrowed(term)
        };
        fold(&term, self.normalize_unicode).nfkd().collect()
    }

    /// Fold, apply case rules, then decompose the query to NFKD.
    pub fn normalize_query(
        &self,
        text: &str,
        keep_uppercase: bool,
    ) -> Result<String, IncompatibleCaseOptions> {
        Ok(self.query_normalizer(keep_uppercase)?(text))
    }

    pub(crate) fn query_normalizer(
        &self,
        keep_uppercase: bool,
    ) -> Result<impl Fn(&str) -> String + '_, IncompatibleCaseOptions> {
        if keep_uppercase && self.lowercase {
            return Err(IncompatibleCaseOptions);
        }
        Ok(move |text: &str| {
            let text = fold(text, self.normalize_unicode);
            if self.lowercase || (!keep_uppercase && is_upper(&text)) {
                text.to_lowercase().nfkd().collect()
            } else {
                text.nfkd().collect()
            }
        })
    }
}

#[cfg(test)]
#[path = "normalize_fingerprint.rs"]
mod fingerprint;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cased_characters_only() {
        // Reference §4 uses Python str.isupper().
        for text in ["", "42!", "Aa", "Aǅ", "Aʰ"] {
            assert!(!is_upper(text));
        }
        assert!(is_upper("É 42!"));
    }

    #[test]
    fn query_and_index_pipelines() {
        // Reference §§1,4: only the query conditionally lowers uppercase text.
        let mut options = BuildOptions::default();
        assert_eq!(options.index_term("  ÉON "), "E\u{301}ON");
        assert_eq!(options.normalize_query("ÉON", false).unwrap(), "e\u{301}on");
        assert_eq!(options.normalize_query("ÉON", true).unwrap(), "E\u{301}ON");
        options.normalize_unicode = true;
        assert_eq!(options.index_term("🦄"), "unicorn");
        assert_eq!(options.index_term("\u{10ffff}"), "");
        assert_eq!(options.normalize_query("ÉON", false).unwrap(), "eon");
        options.lowercase = true;
        assert_eq!(options.index_term("  Æon "), "aeon");
        assert_eq!(options.normalize_query("Æon", false).unwrap(), "aeon");
        assert_eq!(
            options.normalize_query("", true),
            Err(IncompatibleCaseOptions)
        );
    }
}

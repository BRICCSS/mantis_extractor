use std::collections::{HashMap, HashSet};

/// Padded character trigrams with SimString's occurrence suffixes.
pub(crate) fn retrieval_grams(text: &str) -> HashSet<String> {
    let mut chars: Vec<_> = text.chars().collect();
    if chars.len() < 3 {
        chars.resize(3, '\u{1}');
    }
    let mut counts = HashMap::new();
    let mut grams = HashSet::new();
    for window in chars.windows(3) {
        let count = counts.entry(window).or_insert(0usize);
        *count += 1;
        let mut gram: String = window.iter().collect();
        if *count > 1 {
            gram.push_str(&count.to_string());
        }
        grams.insert(gram);
    }
    grams
}

/// Unique unpadded character trigrams for QuickUMLS rescoring.
pub(crate) fn reported_grams(text: &str) -> HashSet<String> {
    let chars: Vec<_> = text.chars().collect();
    if chars.len() < 3 {
        return HashSet::from([text.to_owned()]);
    }
    chars.windows(3).map(|w| w.iter().collect()).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn padded_and_unpadded_unicode_grams() {
        // Reference §§2–3: count scalar values, pad only during retrieval.
        assert_eq!(retrieval_grams("猫é"), HashSet::from(["猫é\u{1}".into()]));
        assert_eq!(reported_grams("猫é"), HashSet::from(["猫é".into()]));
        assert_eq!(
            retrieval_grams(""),
            HashSet::from(["\u{1}\u{1}\u{1}".into()])
        );
        assert_eq!(
            retrieval_grams("aaaaa"),
            HashSet::from(["aaa".into(), "aaa2".into(), "aaa3".into()])
        );
        assert_eq!(reported_grams("aaaaa"), HashSet::from(["aaa".into()]));
    }
}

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

/// Three characters packed into one integer, 21 bits each, so that integer order is the order of
/// the characters.
fn pack([a, b, c]: [char; 3]) -> u64 {
    u64::from(u32::from(a)) << 42 | u64::from(u32::from(b)) << 21 | u64::from(u32::from(c))
}

/// Fill `grams` with the padded trigrams of `text`, packed and sorted. A trigram that occurs k
/// times appears k times in a row: the same multiset as [`retrieval_grams`], whose occurrence
/// suffixes are the positions in that row, counted from 1.
pub(crate) fn packed_grams(text: &str, grams: &mut Vec<u64>) {
    grams.clear();
    let mut window = ['\u{1}'; 3];
    let mut filled = 0;
    for c in text.chars() {
        if filled < 3 {
            window[filled] = c;
            filled += 1;
        } else {
            window = [window[1], window[2], c];
        }
        if filled == 3 {
            grams.push(pack(window));
        }
    }
    if filled < 3 {
        grams.push(pack(window));
    }
    grams.sort_unstable();
}

/// The packed trigram and occurrence number of a gram that [`retrieval_grams`] wrote, or `None`
/// for a string it never writes.
pub(crate) fn parse_gram(gram: &str) -> Option<(u64, u32)> {
    let mut chars = gram.chars();
    let packed = pack([chars.next()?, chars.next()?, chars.next()?]);
    let suffix = chars.as_str();
    match suffix.as_bytes().first() {
        None => Some((packed, 1)),
        // The first occurrence has no suffix, and numbers have no sign or leading zero.
        Some(b'1'..=b'9') if suffix != "1" => Some((packed, suffix.parse().ok()?)),
        Some(_) => None,
    }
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

    #[test]
    fn packed_grams_are_the_retrieval_grams() {
        // Reference §2: repeats are numbered, and text shorter than three characters is padded.
        let mut packed = vec![7];
        for text in [
            "",
            "x",
            "猫é",
            "\u{1}",
            "abc",
            "aaaaa",
            "aaa2aaa2",
            "ab ab ab ab",
            "xy\u{1}",
            "😀😀😀😀",
            "\u{10FFFF}\u{10FFFF}\u{10FFFF}a",
            "aaaaaaaaaaaaaaaaaaaaaaaa",
        ] {
            packed_grams(text, &mut packed);
            let mut numbered = HashSet::new();
            for run in packed.chunk_by(|a, b| a == b) {
                numbered.extend((1u32..).zip(run).map(|(k, &gram)| (gram, k)));
            }
            let expected = retrieval_grams(text);
            assert_eq!(packed.len(), expected.len());
            assert_eq!(
                numbered,
                expected.iter().map(|g| parse_gram(g).unwrap()).collect()
            );
        }
    }

    #[test]
    fn parse_gram_rejects_strings_retrieval_grams_never_writes() {
        assert_eq!(parse_gram("abc12"), Some((pack(['a', 'b', 'c']), 12)));
        assert_eq!(parse_gram("1232"), Some((pack(['1', '2', '3']), 2)));
        for gram in [
            "",
            "ab",
            "abc1",
            "abc0",
            "abc02",
            "abc+2",
            "abcd",
            "abc2x",
            "abc99999999999",
        ] {
            assert_eq!(parse_gram(gram), None, "{gram}");
        }
    }
}

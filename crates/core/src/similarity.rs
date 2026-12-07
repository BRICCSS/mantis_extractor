use crate::ngrams::{reported_grams, retrieval_grams};

/// Similarity measure used for candidate retrieval and rescoring.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Measure {
    /// Intersection divided by union.
    #[default]
    Jaccard,
    /// Twice the intersection divided by the sum of sizes.
    Dice,
    /// Intersection divided by the geometric mean of sizes.
    Cosine,
    /// Retrieval uses the smaller size as denominator. Reporting uses the raw intersection.
    Overlap,
}

impl std::str::FromStr for Measure {
    type Err = &'static str;

    fn from_str(name: &str) -> Result<Self, Self::Err> {
        match name {
            "jaccard" => Ok(Self::Jaccard),
            "dice" => Ok(Self::Dice),
            "cosine" => Ok(Self::Cosine),
            "overlap" => Ok(Self::Overlap),
            _ => Err("similarity must be jaccard, dice, cosine or overlap"),
        }
    }
}

impl Measure {
    pub(crate) fn retrieval_from_counts(self, common: usize, left: usize, right: usize) -> f64 {
        let (n, x, y) = (common as f64, left as f64, right as f64);
        match self {
            Self::Jaccard => n / (x + y - n),
            Self::Dice => 2.0 * n / (x + y),
            Self::Cosine => n / (x * y).sqrt(),
            Self::Overlap => n / x.min(y),
        }
    }

    /// SimString similarity over padded trigram multisets, always in [0, 1].
    pub fn retrieval_similarity(self, left: &str, right: &str) -> f64 {
        let x = retrieval_grams(left);
        let y = retrieval_grams(right);
        self.retrieval_from_counts(x.intersection(&y).count(), x.len(), y.len())
    }

    /// QuickUMLS similarity over unpadded sets. Overlap is a count and may exceed one.
    pub fn reported_similarity(self, left: &str, right: &str) -> f64 {
        if left.is_empty() || right.is_empty() {
            return 0.0;
        }
        let x = reported_grams(left);
        let y = reported_grams(right);
        let common = x.intersection(&y).count();
        match self {
            Self::Overlap => common as f64,
            _ => self.retrieval_from_counts(common, x.len(), y.len()),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::Measure::*;

    #[test]
    fn retrieval_and_reporting_differ() {
        // Reference §§2–3: "aaaaab" has aaa × 3 and aab; "aaaab" has aaa × 2 and aab.
        for (measure, retrieval, reported) in [
            (Jaccard, 0.75, 1.0),
            (Dice, 6.0 / 7.0, 1.0),
            (Cosine, 3.0 / 12.0_f64.sqrt(), 1.0),
            (Overlap, 1.0, 2.0),
        ] {
            assert_eq!(measure.retrieval_similarity("aaaaab", "aaaab"), retrieval);
            assert_eq!(measure.reported_similarity("aaaaab", "aaaab"), reported);
            assert_eq!(measure.reported_similarity("", ""), 0.0);
            assert_eq!(measure.reported_similarity("é", "é"), 1.0);
            assert_eq!(measure.retrieval_similarity("é", "éé"), 0.0);
        }
    }
}

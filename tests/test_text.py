from vericite.text import split_sentences


def test_splits_on_sentence_ends():
    assert split_sentences("Drug X works. It lowers BP! Does it? Yes.") == ["Drug X works.", "It lowers BP!", "Does it?", "Yes."]


def test_keeps_abbreviations_and_initials_inside_a_sentence():
    text = "Smith et al. found an effect, e.g. lower BP. J. Doe agreed. Values vs. placebo differed."

    assert split_sentences(text) == ["Smith et al. found an effect, e.g. lower BP.", "J. Doe agreed.", "Values vs. placebo differed."]


def test_does_not_split_decimals_or_lower_case_continuations():
    assert split_sentences("BP fell by 8.5 mmHg. p < 0.05 was used.") == ["BP fell by 8.5 mmHg. p < 0.05 was used."]


def test_single_sentence_and_whitespace():
    assert split_sentences("  One sentence without a full stop  ") == ["One sentence without a full stop"]
    assert split_sentences("   ") == []

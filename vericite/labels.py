"""The three verdicts VeriCite can give for a (claim, abstract) pair."""

SUPPORTS = "SUPPORTS"
CONTRADICTS = "CONTRADICTS"
NOT_ENOUGH_INFO = "NEI"

LABELS = (SUPPORTS, CONTRADICTS, NOT_ENOUGH_INFO)

#: THE canonical label <-> id mapping for the label predictor (D-031). It equals the
#: output order of the pretrained NLI head (0 entailment, 1 neutral, 2 contradiction;
#: verified in D-021), so the reused head keeps its meaning. Never redefine it elsewhere.
LABEL_TO_ID = {SUPPORTS: 0, NOT_ENOUGH_INFO: 1, CONTRADICTS: 2}
ID_TO_LABEL = {index: label for label, index in LABEL_TO_ID.items()}

#: How the pretrained NLI checkpoint's own label names translate to ours.
NLI_TO_LABEL = {"entailment": SUPPORTS, "neutral": NOT_ENOUGH_INFO, "contradiction": CONTRADICTS}

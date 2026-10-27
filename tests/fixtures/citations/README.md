# Citation-mapping fixtures (synthetic)

Invented text: "Drug X", fake authors, fake DOIs `10.1234/...`. One scenario per file:

| File | Scenario |
|---|---|
| `normal.md` | two sentences, one citation each; quoted title |
| `multiple_and_ranges.md` | `[1, 2]`, `[1-3]`, `[1–3]` (en dash), `[1, 3-4]`, reversed `[3-1]`, too wide `[1-30]` |
| `problems.md` | missing entry `[5]`, duplicate number `[1]`, empty entry `[2]`, numbering gap (3), never-cited `[4]`, same DOI twice, same number cited twice in one sentence |
| `parentheses_and_noncitations.md` | `(see [1])`, `([2])`, `(e.g., [1, 2])`; non-citations `[2024]`, `[1.2]`, `x[1]=3`; heading "Works Cited" |
| `author_year.md` | `(Smith et al., 2020)`, `Kim (2018)`, unnumbered reference list |
| `ambiguous_boundaries.md` | glued `claim.[1]` (mapped), `claim. [1] Next` (review), a marker-only paragraph `[2]` (review) |
| `no_reference_list.txt` | markers but no reference section |

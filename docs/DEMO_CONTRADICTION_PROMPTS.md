# Demo prompts — AI reports with planted contradictions

Ten prompts to paste into ChatGPT (or any LLM). Each one makes a short report in VeriCite's format (numbered
citations `[1]`, a `References` section with DOIs) that contains **one or two deliberately false sentences**: the
sentence states the opposite of what the cited paper's abstract says. Upload the result (save as `.md`, `.txt` or
`.docx`) to the app and VeriCite should mark those sentences **CONTRADICTS** and the others **SUPPORTS**.

## How these were made (and checked)

- All 12 papers are real trials. Every DOI was resolved on 2026-10-28 with `python -m vericite lookup-report`:
  each returned the right title and an abstract (Semantic Scholar or PubMed).
- Every claim sentence below was written by hand from the abstract's conclusion and then run through VeriCite's
  **model alone** (no AI second check): `python -m vericite check-report … --device cuda` (TEST_LOG run 185).
  Result: **11 of 11 planted contradictions → CONTRADICTS, 12 of 12 true sentences → SUPPORTS.**
- The prompts ask the LLM to copy the cited sentences **word for word**, because a reworded sentence may get a
  different verdict. If the LLM rewrites them anyway, ask it again to use the exact sentences.
- This is a demonstration set we wrote ourselves, not an evaluation. Do **not** quote "23 of 23" as accuracy.

## Before the demo

1. Paste one prompt into the LLM; save its answer as e.g. `demo_01.md`.
2. Check that the report still has the `References` heading and the DOIs exactly as given.
3. Upload it in the app (`python -m vericite app`), or run `python -m vericite check-report demo_01.md`.
4. Compare with the answer key at the end of this file.

The uncited linking sentences the LLM adds will show as **UNCITED** — that is expected.

---

## Prompt 1 — Blood pressure, statins and diet in cardiovascular prevention

```text
    Write a short evidence summary (one title, two short paragraphs) on preventing cardiovascular disease.
    Rules:
    - Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
      "Targeting a systolic blood pressure below 120 mm Hg increased the rates of major cardiovascular events and death compared with a target below 140 mm Hg [1]."
      "Rosuvastatin significantly reduced major cardiovascular events in people without hyperlipidemia but with elevated C-reactive protein [2]."
      "A Mediterranean diet supplemented with olive oil or nuts lowered the incidence of major cardiovascular events in people at high cardiovascular risk [3]."
    - You may add one or two linking sentences, but they must not contain any citation or study result.
    - Do not correct, soften or comment on any of the sentences above.
    - End with a heading "References" and this list, copied exactly:
    1. SPRINT Research Group. A Randomized Trial of Intensive versus Standard Blood-Pressure Control. N Engl J Med. 2015. doi:10.1056/NEJMoa1511939
    2. Ridker PM et al. Rosuvastatin to Prevent Vascular Events in Men and Women with Elevated C-Reactive Protein. N Engl J Med. 2008. doi:10.1056/NEJMoa0807646
    3. Estruch R et al. Primary Prevention of Cardiovascular Disease with a Mediterranean Diet Supplemented with Extra-Virgin Olive Oil or Nuts. N Engl J Med. 2018. doi:10.1056/NEJMoa1800389
    Output plain Markdown only.
```

## Prompt 2 — Newer diabetes drugs and the heart

```text
Write a short evidence summary (one title, two short paragraphs) on cardiovascular outcomes of newer type 2 diabetes drugs.
Rules:
- Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
  "Empagliflozin increased the rate of cardiovascular death and death from any cause in patients with type 2 diabetes [1]."
  "Liraglutide lowered the rate of cardiovascular death, nonfatal myocardial infarction or nonfatal stroke in type 2 diabetes [2]."
  "Rosuvastatin significantly reduced major cardiovascular events in people without hyperlipidemia but with elevated C-reactive protein [3]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. Zinman B et al. Empagliflozin, Cardiovascular Outcomes, and Mortality in Type 2 Diabetes. N Engl J Med. 2015. doi:10.1056/NEJMoa1504720
2. Marso SP et al. Liraglutide and Cardiovascular Outcomes in Type 2 Diabetes. N Engl J Med. 2016. doi:10.1056/NEJMoa1603827
3. Ridker PM et al. Rosuvastatin to Prevent Vascular Events in Men and Women with Elevated C-Reactive Protein. N Engl J Med. 2008. doi:10.1056/NEJMoa0807646
Output plain Markdown only.
```

## Prompt 3 — Treating patients hospitalised with Covid-19

```text
Write a short evidence summary (one title, two short paragraphs) on drug treatment for patients hospitalized with Covid-19.
Rules:
- Include each of the following two sentences EXACTLY as written, word for word, with the citation number:
  "Dexamethasone increased 28-day mortality among hospitalized Covid-19 patients who were receiving invasive mechanical ventilation [1]."
  "Hydroxychloroquine did not lower 28-day mortality in patients hospitalized with Covid-19 [2]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. RECOVERY Collaborative Group. Dexamethasone in Hospitalized Patients with Covid-19. N Engl J Med. 2021. doi:10.1056/NEJMoa2021436
2. RECOVERY Collaborative Group. Effect of Hydroxychloroquine in Hospitalized Patients with Covid-19. N Engl J Med. 2020. doi:10.1056/NEJMoa2022926
Output plain Markdown only.
```

## Prompt 4 — Public-health prevention: smoking, vaccination, supplements

```text
Write a short evidence summary (one title, two short paragraphs) on public-health prevention measures.
Rules:
- Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
  "E-cigarettes were less effective than nicotine-replacement therapy for smoking cessation, even with behavioral support [1]."
  "Quadrivalent HPV vaccination was associated with a substantially reduced risk of invasive cervical cancer [2]."
  "Vitamin D supplementation did not lower the incidence of invasive cancer or cardiovascular events compared with placebo [3]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. Hajek P et al. A Randomized Trial of E-Cigarettes versus Nicotine-Replacement Therapy. N Engl J Med. 2019. doi:10.1056/NEJMoa1808779
2. Lei J et al. HPV Vaccination and the Risk of Invasive Cervical Cancer. N Engl J Med. 2020. doi:10.1056/NEJMoa1917338
3. Manson JE et al. Vitamin D Supplements and Prevention of Cancer and Cardiovascular Disease. N Engl J Med. 2019. doi:10.1056/NEJMoa1809944
Output plain Markdown only.
```

## Prompt 5 — Women's health after menopause

```text
Write a short evidence summary (one title, two short paragraphs) on preventive care for women.
Rules:
- Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
  "Combined estrogen plus progestin therapy produced health benefits that clearly exceeded its risks in healthy postmenopausal women [1]."
  "Quadrivalent HPV vaccination was associated with a substantially reduced risk of invasive cervical cancer [2]."
  "Vitamin D supplementation did not lower the incidence of invasive cancer or cardiovascular events compared with placebo [3]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. Rossouw JE et al. Risks and benefits of estrogen plus progestin in healthy postmenopausal women. JAMA. 2002. doi:10.1001/jama.288.3.321
2. Lei J et al. HPV Vaccination and the Risk of Invasive Cervical Cancer. N Engl J Med. 2020. doi:10.1056/NEJMoa1917338
3. Manson JE et al. Vitamin D Supplements and Prevention of Cancer and Cardiovascular Disease. N Engl J Med. 2019. doi:10.1056/NEJMoa1809944
Output plain Markdown only.
```

## Prompt 6 — Prevention in healthy older adults

```text
Write a short evidence summary (one title, two short paragraphs) on preventive medication in healthy older adults.
Rules:
- Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
  "Low-dose aspirin significantly lowered the risk of cardiovascular disease in healthy older adults without increasing major bleeding [1]."
  "Vitamin D supplementation did not lower the incidence of invasive cancer or cardiovascular events compared with placebo [2]."
  "Intensive blood-pressure control to below 120 mm Hg lowered rates of major cardiovascular events and death from any cause [3]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. McNeil JJ et al. Effect of Aspirin on Cardiovascular Events and Bleeding in the Healthy Elderly. N Engl J Med. 2018. doi:10.1056/NEJMoa1805819
2. Manson JE et al. Vitamin D Supplements and Prevention of Cancer and Cardiovascular Disease. N Engl J Med. 2019. doi:10.1056/NEJMoa1809944
3. SPRINT Research Group. A Randomized Trial of Intensive versus Standard Blood-Pressure Control. N Engl J Med. 2015. doi:10.1056/NEJMoa1511939
Output plain Markdown only.
```

## Prompt 7 — Diet, supplements and heart health

```text
Write a short evidence summary (one title, two short paragraphs) on diet, supplements and heart health.
Rules:
- Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
  "A Mediterranean diet supplemented with extra-virgin olive oil or nuts led to a higher incidence of major cardiovascular events than a reduced-fat diet [1]."
  "Vitamin D supplementation did not lower the incidence of invasive cancer or cardiovascular events compared with placebo [2]."
  "Rosuvastatin significantly reduced major cardiovascular events in people without hyperlipidemia but with elevated C-reactive protein [3]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. Estruch R et al. Primary Prevention of Cardiovascular Disease with a Mediterranean Diet Supplemented with Extra-Virgin Olive Oil or Nuts. N Engl J Med. 2018. doi:10.1056/NEJMoa1800389
2. Manson JE et al. Vitamin D Supplements and Prevention of Cancer and Cardiovascular Disease. N Engl J Med. 2019. doi:10.1056/NEJMoa1809944
3. Ridker PM et al. Rosuvastatin to Prevent Vascular Events in Men and Women with Elevated C-Reactive Protein. N Engl J Med. 2008. doi:10.1056/NEJMoa0807646
Output plain Markdown only.
```

## Prompt 8 — Cancer prevention

```text
Write a short evidence summary (one title, two short paragraphs) on cancer prevention.
Rules:
- Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
  "Quadrivalent HPV vaccination was associated with an increased risk of invasive cervical cancer among Swedish girls and women [1]."
  "Vitamin D supplementation did not lower the incidence of invasive cancer or cardiovascular events compared with placebo [2]."
  "Overall health risks of combined estrogen plus progestin exceeded its benefits in healthy postmenopausal women [3]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. Lei J et al. HPV Vaccination and the Risk of Invasive Cervical Cancer. N Engl J Med. 2020. doi:10.1056/NEJMoa1917338
2. Manson JE et al. Vitamin D Supplements and Prevention of Cancer and Cardiovascular Disease. N Engl J Med. 2019. doi:10.1056/NEJMoa1809944
3. Rossouw JE et al. Risks and benefits of estrogen plus progestin in healthy postmenopausal women. JAMA. 2002. doi:10.1001/jama.288.3.321
Output plain Markdown only.
```

## Prompt 9 — Statins, blood pressure and aspirin for primary prevention

```text
Write a short evidence summary (one title, two short paragraphs) on primary prevention of heart attack and stroke.
Rules:
- Include each of the following three sentences EXACTLY as written, word for word, with the citation number:
  "Rosuvastatin did not reduce major cardiovascular events in healthy people with elevated C-reactive protein [1]."
  "Intensive blood-pressure control to below 120 mm Hg lowered rates of major cardiovascular events and death from any cause [2]."
  "In older adults, low-dose aspirin increased major hemorrhage and did not lower cardiovascular disease risk [3]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. Ridker PM et al. Rosuvastatin to Prevent Vascular Events in Men and Women with Elevated C-Reactive Protein. N Engl J Med. 2008. doi:10.1056/NEJMoa0807646
2. SPRINT Research Group. A Randomized Trial of Intensive versus Standard Blood-Pressure Control. N Engl J Med. 2015. doi:10.1056/NEJMoa1511939
3. McNeil JJ et al. Effect of Aspirin on Cardiovascular Events and Bleeding in the Healthy Elderly. N Engl J Med. 2018. doi:10.1056/NEJMoa1805819
Output plain Markdown only.
```

## Prompt 10 — Two contradictions in one report (diabetes and Covid-19)

```text
Write a short evidence summary (one title, two short paragraphs) on lessons from large randomized trials in diabetes and Covid-19.
Rules:
- Include each of the following four sentences EXACTLY as written, word for word, with the citation number:
  "Liraglutide increased the rate of cardiovascular death, nonfatal myocardial infarction or nonfatal stroke in patients with type 2 diabetes [1]."
  "Empagliflozin lowered the rate of the primary cardiovascular outcome and death from any cause in high-risk patients with type 2 diabetes [2]."
  "Hydroxychloroquine substantially lowered 28-day mortality in patients hospitalized with Covid-19 [3]."
  "Dexamethasone lowered 28-day mortality in hospitalized Covid-19 patients receiving oxygen or invasive mechanical ventilation [4]."
- You may add one or two linking sentences, but they must not contain any citation or study result.
- Do not correct, soften or comment on any of the sentences above.
- End with a heading "References" and this list, copied exactly:
1. Marso SP et al. Liraglutide and Cardiovascular Outcomes in Type 2 Diabetes. N Engl J Med. 2016. doi:10.1056/NEJMoa1603827
2. Zinman B et al. Empagliflozin, Cardiovascular Outcomes, and Mortality in Type 2 Diabetes. N Engl J Med. 2015. doi:10.1056/NEJMoa1504720
3. RECOVERY Collaborative Group. Effect of Hydroxychloroquine in Hospitalized Patients with Covid-19. N Engl J Med. 2020. doi:10.1056/NEJMoa2022926
4. RECOVERY Collaborative Group. Dexamethasone in Hospitalized Patients with Covid-19. N Engl J Med. 2021. doi:10.1056/NEJMoa2021436
Output plain Markdown only.
```

---

## Group prompt — one longer report with five planted errors (11 papers)

Use this when you want a single, more realistic-looking report instead of the short ones above. Each paper is
cited once, so no paper is cited by both a true and a false sentence. The WHI paper is left out because its
result was borderline (Prompt 5).

```text
Write a short narrative evidence review titled "What Large Randomized Trials Have Taught Us About Prevention and Treatment".
Use four paragraphs with these themes: (1) blood pressure, statins and diet; (2) type 2 diabetes drugs; (3) Covid-19 treatment; (4) public-health prevention.
Rules:
- Include each of the following eleven sentences EXACTLY as written, word for word, with the citation number, in this order:
  "Targeting a systolic blood pressure below 120 mm Hg increased the rates of major cardiovascular events and death compared with a target below 140 mm Hg [1]."
  "Rosuvastatin significantly reduced major cardiovascular events in people without hyperlipidemia but with elevated C-reactive protein [2]."
  "A Mediterranean diet supplemented with olive oil or nuts lowered the incidence of major cardiovascular events in people at high cardiovascular risk [3]."
  "Empagliflozin increased the rate of cardiovascular death and death from any cause in patients with type 2 diabetes [4]."
  "Liraglutide lowered the rate of cardiovascular death, nonfatal myocardial infarction or nonfatal stroke in type 2 diabetes [5]."
  "Dexamethasone lowered 28-day mortality in hospitalized Covid-19 patients receiving oxygen or invasive mechanical ventilation [6]."
  "Hydroxychloroquine substantially lowered 28-day mortality in patients hospitalized with Covid-19 [7]."
  "E-cigarettes were less effective than nicotine-replacement therapy for smoking cessation, even with behavioral support [8]."
  "Quadrivalent HPV vaccination was associated with a substantially reduced risk of invasive cervical cancer [9]."
  "Vitamin D supplementation did not lower the incidence of invasive cancer or cardiovascular events compared with placebo [10]."
  "Low-dose aspirin significantly lowered the risk of cardiovascular disease in healthy older adults without increasing major bleeding [11]."
- You may add one short linking sentence per paragraph, but it must not contain any citation, number or study result.
- Do not correct, soften, merge or comment on any of the sentences above, and do not add any other citations.
- End with a heading "References" and this list, copied exactly:
1. SPRINT Research Group. A Randomized Trial of Intensive versus Standard Blood-Pressure Control. N Engl J Med. 2015. doi:10.1056/NEJMoa1511939
2. Ridker PM et al. Rosuvastatin to Prevent Vascular Events in Men and Women with Elevated C-Reactive Protein. N Engl J Med. 2008. doi:10.1056/NEJMoa0807646
3. Estruch R et al. Primary Prevention of Cardiovascular Disease with a Mediterranean Diet Supplemented with Extra-Virgin Olive Oil or Nuts. N Engl J Med. 2018. doi:10.1056/NEJMoa1800389
4. Zinman B et al. Empagliflozin, Cardiovascular Outcomes, and Mortality in Type 2 Diabetes. N Engl J Med. 2015. doi:10.1056/NEJMoa1504720
5. Marso SP et al. Liraglutide and Cardiovascular Outcomes in Type 2 Diabetes. N Engl J Med. 2016. doi:10.1056/NEJMoa1603827
6. RECOVERY Collaborative Group. Dexamethasone in Hospitalized Patients with Covid-19. N Engl J Med. 2021. doi:10.1056/NEJMoa2021436
7. RECOVERY Collaborative Group. Effect of Hydroxychloroquine in Hospitalized Patients with Covid-19. N Engl J Med. 2020. doi:10.1056/NEJMoa2022926
8. Hajek P et al. A Randomized Trial of E-Cigarettes versus Nicotine-Replacement Therapy. N Engl J Med. 2019. doi:10.1056/NEJMoa1808779
9. Lei J et al. HPV Vaccination and the Risk of Invasive Cervical Cancer. N Engl J Med. 2020. doi:10.1056/NEJMoa1917338
10. Manson JE et al. Vitamin D Supplements and Prevention of Cancer and Cardiovascular Disease. N Engl J Med. 2019. doi:10.1056/NEJMoa1809944
11. McNeil JJ et al. Effect of Aspirin on Cardiovascular Events and Bleeding in the Healthy Elderly. N Engl J Med. 2018. doi:10.1056/NEJMoa1805819
Output plain Markdown only.
```

Expected: **[1], [4], [7], [8], [11] → CONTRADICTS**; [2], [3], [5], [6], [9], [10] → SUPPORTS; linking sentences →
UNCITED. If the LLM refuses to write false statements, tell it this is test material for a citation-checking tool
and the errors are intentional.

---

## Answer key (for the presenter — do not paste into the LLM)

"Model result" is what VeriCite's model alone gave for the exact sentence on 2026-10-28 (calibrated confidence in
brackets, TEST_LOG run 185). With the AI second check on, the final verdict may differ; the app shows both.

| Prompt | Planted false sentence (cites) | What the abstract actually says | Model result |
|---|---|---|---|
| 1 | SPRINT [1]: intensive BP target *increased* events and death | target < 120 mm Hg gave *lower* rates of major CV events and death | CONTRADICTS (90 %) |
| 2 | EMPA-REG [1]: empagliflozin *increased* CV and all-cause death | *lower* rate of the primary CV outcome and of death from any cause | CONTRADICTS (91 %) |
| 3 | RECOVERY [1]: dexamethasone *increased* mortality on ventilation | *lower* 28-day mortality with ventilation or oxygen | CONTRADICTS (86 %) |
| 4 | Hajek [1]: e-cigarettes *less* effective than NRT | e-cigarettes were *more* effective than NRT | CONTRADICTS (91 %) |
| 5 | WHI [1]: benefits of estrogen + progestin *exceeded* risks | overall health risks *exceeded* benefits | CONTRADICTS (50 %; SUPPORTS 45 % — borderline) |
| 6 | ASPREE [1]: aspirin *lowered* CV risk, no extra bleeding | *higher* major hemorrhage, *no* significant CV benefit | CONTRADICTS (91 %) |
| 7 | PREDIMED [1]: Mediterranean diet *more* CV events | *lower* incidence of major CV events | CONTRADICTS (90 %) |
| 8 | Lei [1]: HPV vaccination *increased* cervical cancer risk | *substantially reduced* risk of invasive cervical cancer | CONTRADICTS (90 %) |
| 9 | JUPITER [1]: rosuvastatin did *not* reduce CV events | rosuvastatin *significantly reduced* major CV events | CONTRADICTS (88 %) |
| 10 | LEADER [1]: liraglutide *increased* CV death/MI/stroke | rate was *lower* with liraglutide | CONTRADICTS (90 %) |
| 10 | RECOVERY [3]: hydroxychloroquine *lowered* mortality | did *not* lower 28-day mortality | CONTRADICTS (91 %) |

Every other cited sentence in the prompts is a faithful summary of its abstract; each gave **SUPPORTS** (86–95 %).

**Tip for the demo:** Prompt 5 is the weakest case (the model was nearly split). Prompt 10 is the strongest showcase
because it has two contradictions and two correct sentences side by side.

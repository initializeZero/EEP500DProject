# Annotation guideline: what does a wrong answer reveal?

Each item is a multiple-choice question from a university course, its four options, the correct option, and the
option a student chose (always wrong). Decide what the **chosen option** reveals about the student.

## Labels

**`confusion`**: the chosen option reveals a *specific confusion* with a different, closely related concept from
the same subject. Use it when at least one test clearly passes:

1. **Substitution test.** Rewrite the question to ask about some other, closely related concept, term or case.
   The chosen option is then the correct answer, or very nearly. Examples:
   - The energy-signal definition chosen for "what defines a power signal?"
   - The isocost line chosen for "what is an isoquant?"
2. **Swap test.** The chosen option becomes correct if two related terms, roles or directions in it are
   exchanged. Examples:
   - "A permutation is a subset, a combination is an ordered list" (the two terms are swapped).
   - "Standard deviation is the square of the variance" (the relationship is reversed).

**`plain`**: the chosen option is wrong without pointing at a specific related concept. Typical cases:
- false, vague, absurd or unrelated statements ("how planets form", "all brain injuries cause immediate death");
- generic overstatements ("always", "only", "never");
- arithmetic or counting slips (a wrong number with no conceptual meaning);
- statements true of nothing relevant.

Being able to describe *why* the option is wrong does **not** make it a confusion. The option must be *right
for something else that is related*.

**`unclear`**: you genuinely cannot decide. Use this sparingly (well under 10% of items).

## Fields to fill for every item

- `item_id`: copied exactly.
- `label`: `confusion` | `plain` | `unclear`.
- `confused_with`: for `confusion`, the related concept the chosen option is right for (a short noun phrase).
  Otherwise `""`.
- `asked_terms`: for `confusion`, 1–3 short English keywords that name the concept actually asked about, as they
  would appear in a question that contrasts the two (e.g. `["power signal"]`). Otherwise `[]`.
- `confused_terms`: for `confusion`, 1–3 short English keywords naming the confused concept (e.g.
  `["energy signal"]`). Otherwise `[]`.
- `note`: at most 15 words of justification.

Judge from your knowledge of the subject. You do not need the lecture slides. Judge each item on its own.
Several items may share a question with different chosen options, and they can get different labels.

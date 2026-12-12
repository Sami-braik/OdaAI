# 01 | Product brief and acceptance

A family using Oda on a phone wants a more useful living room and relevant furniture within budget. The Arabic RTL client is React + Vite + TypeScript. It draws SVG plans itself. An administrator maintains a small catalog. A guest can finish an analysis without registration.

## Journey

1. In six steps the user selects 1–8 photos, describes a rectangular room, lists furniture, chooses one goal, sets preferences and reviews. An empty furniture list is valid.
2. Upload the files once. Create an analysis using their IDs and structured inputs. Return an Arabic summary, evidence and answerable questions. The client preselects high confidence items. Low confidence needs explicit review.
3. Apply the actual decisions and optional answers. Return an illustrated current plan and a validated proposal with comparison, recommendations, products and warnings. A user may go back, change input and start a new analysis.
4. A catalog browser needs category, product list and detail endpoints. Current product cards use embedded data. The existing cart is local and navigation is incomplete. Store checkout, user accounts, native app integration, 3D rendering, fine-tuning and a vector database are outside this backend milestone.

## Acceptance stories

| ID | Given | Pass condition |
|---|---|---|
| U1 | Two photos, one room | Both IDs resolve only for this guest. No public photo URL. |
| U2 | A window is uncertain | Rejecting the detection removes that inference. It cannot erase a window the user entered. |
| U3 | Sofa width unknown | Optional questions can clarify width and depth separately. Unanswered dimensions remain estimates or unplaced. |
| U4 | A 2000 ILS cap | The entire selected set costs at most 2000. Each item references a live catalog candidate when calculated. |
| U5 | An infeasible room | Report limitations and omitted items. No furniture shrinks to fit. Empty suggestions render safely. |
| U6 | AI times out | Explain degraded mode in Arabic, use entered data and deterministic checks, never claim visual evidence. |
| U7 | A guest retries confirmation | The same decision set returns the stored result without a second paid generation after completion. |
| U8 | A catalog admin disables an item | New suggestions and public lists exclude it. Existing snapshots keep historical values. |

## Evidence boundaries

Existing inputs omit exact furniture positions, door swing, obstacle dimensions, seat count and household count. The current mock assumes positions and invents visual findings. Do not port these assumptions as real findings. Until coordinated client changes, use optional questions, uncertainty warnings and partial plans. The reference contract examples contain illustrative mismatches such as five pieces in the summary for two inputs. Build coherent end-to-end fixtures.

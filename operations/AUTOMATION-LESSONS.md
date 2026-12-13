undefined
## Kong autonomous-publisher incident and correction — 2026-12-13

- The previous system only consumed six reviewed briefs. Once those were marked published, its green run was an idle poll; it had no research stage. The repaired workflow now checks official manufacturer sources and attempts at most one new article per Pacific day.
- First production attempt found a false candidate on Takeuchi's generic About page (TB20E), then correctly blocked it when the source changed during preflight. Root cause: news-index navigation links were treated as article candidates. Discovery now requires a same-family article path or an exact model in the link text, and the false TB20E hold was removed from publisher state.
- The Takeuchi /news index did not expose article links to the workflow parser. The follow-up adds the verified Dec. 1, 2026 TB3150/TB3150R manufacturer announcement as an explicit source seed while leaving the other official listing pages in daily discovery.
- The next run found the existing Ditch Witch/Kubota candidates were duplicates or lacked a designated official image. The workflow reported those item-level reasons rather than publishing an image-less or duplicate page.
- Verification boundary: local automated suites passed and the first full Actions pipeline passed tests and browser checks, but published zero articles because of the discovery false positive. The follow-up run also passed but published zero articles because usable source candidates were absent and the stale false-positive hold remained. Do not call automation fixed until the seeded announcement passes the full live-page verification.

- New publication gate: decode and size-check the official source image, render a local JPEG, reopen it to verify JPEG format and exact 1600×900 dimensions, then have the writer verify the output hash before committing. Automated coverage rejects undersized source imagery before any local cover is written.

- Takeuchi pages contain volatile markup: raw HTML hashes caused an otherwise valid TB3150/TB3150R candidate to be blocked at preflight. Freshness now hashes normalized visible text and rechecks all model anchors, while the official image is still re-fetched and byte-hash matched.

- Latest live run proved the image gate works: the Takeuchi source image decoded, was composed into a 1600×900 JPEG, and the local hash matched. Publication stopped only because raw HTML changed during source re-fetch; the next run uses the normalized visible-text freshness check.

- The TB3150 image refresh reached production, but live verification caught a metadata mismatch from replacing the old absolute image URL before its relative substring; the replacement pass then appended the cache query twice. Rewrites now match each old URL once and test that article, Open Graph, Twitter and cards all point to the same hash-busted image URL.

- Regression follow-up: after the first rewrite reached production, the repair runner's source/hash-only idempotency check would have skipped an article whose metadata URLs were still malformed. It now considers all article and card URL bindings before declaring the image repair complete, and normalizes repeated cache parameters in one pass.

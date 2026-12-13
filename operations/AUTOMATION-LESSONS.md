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


## Kong TB3150 image-selection correction — 2026-12-13

- The first autonomous cover technically loaded but showed Takeuchi's generic Open Graph artwork, not a TB3150. HTTP success, dimensions and matching hashes proved only that bytes worked; they did not prove the image showed the subject.
- Discovery now prefers an official article image whose alt text contains the exact model token. The already-published TB3150 page is being refreshed with an official, model-specific image from Takeuchi's TB3150 product page, with its own provenance and credit. The replacement URL carries an image-hash query parameter to bypass cached generic bytes.
- Completion requires viewing/decoding the tractor photo and the deployed article at desktop and phone widths; the browser verifier checks the featured image and homepage/archive cards after deployment.

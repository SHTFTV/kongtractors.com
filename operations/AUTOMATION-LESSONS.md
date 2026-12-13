# Automation failure and recovery notes

Updated 2026-12-13. This log keeps site-run status separate from whether a new article was actually published.

## Kong Tractors current state

- The scheduled run on 2026-12-12 (GitHub Actions run 49017765648) completed its tests and live-verification steps successfully, but published zero articles. Its run report was `idle-no-reviewed-new-briefs`: all six reviewed briefs were skipped as already published, with zero current blockers.
- The latest article in the live-publication ledger is Kubota KX71-3, published and verified on 2026-12-04.
- This means the Kong publisher is running, but it has no new reviewed brief to publish. It is not an autonomous research or article-generation system. A green scheduled run means the poll worked; it does not mean an article was created.
- The Equipment World 403 / configured feed 404 remains a separately recorded historical source limitation in the Kong SOT. It was not the blocker for the 2026-12-12 run.

## HotWaterTankInstallation.ca incident and repair

- The earlier publisher run was blocked by image-provenance records for the 39 queued models. After an original-illustration fallback was introduced, the next run exposed a second defect: the 2,000-word flagship minimum was applied to short exact-model service briefs. Thirty-eight candidates were rejected by that gate.
- The repair runs an official manufacturer-image cache before article eligibility checks, keeps image attribution/provenance with the assets, and uses a content-specific 175-word floor for model service briefs while reserving 2,000 words for flagship editorial.
- Verification evidence: run 49051212670 completed successfully; all 39 manufacturer images were cached, no fallbacks were needed, and a new article passed build and live-page, image, RSS and sitemap checks.
- The lesson is to diagnose each gate independently. Fixing the first visible blocker can reveal another downstream blocker, so a repair is complete only after the full publish-and-live-verification path passes.

## Reusable operating rules

1. Report scheduler execution separately from publication outcome. Record whether the run published and live-verified an article, idled for lack of reviewed input, or was blocked.
2. For every blocked candidate, retain the exact stage, model or brief ID, source URL, response/status, rule that rejected it, attempt time, and retry condition. Do not collapse several distinct causes into a generic “failed” label.
3. Check exact manufacturer sources and image availability before drafting. Cache the usable official asset locally, preserve source and credit details, and use an explicitly approved, clearly labelled fallback only when needed.
4. Scope editorial thresholds by content type. Do not let a flagship word-count rule reject short model notes.
5. After a code or policy change, run the same workflow and inspect its report, build result, deployed page, image bytes, canonical URL, feed and sitemap before calling the issue fixed.
6. Treat a green no-op as evidence that the poller ran, not evidence that daily content production is automated. If no reviewed input exists, state that input gap plainly.

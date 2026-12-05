# Slow Cooker baseline transition

The previous 374-recipe serving snapshot remains available in the
[immutable pre-transition commit](https://github.com/Chaseagle96/Recipe-Intelligence/tree/bf4fa359eba64b84ed9ea01914f5417449f86cb1/verticals/slow_cooker).
Do not serve it as current. No archival data is overwritten until a replacement
is certified in the usual authority step; the Git snapshot remains accessible.

The smaller production scope starts with 14 publishers. The original publisher
definitions and registry evidence are retained for explicit future review.
Automatic source activation is disabled for Slow Cooker while this reduced
scope is in effect; Air Fryer's scope is unchanged.

Two uncached crawls against the same 1,372-URL catalog each fetched 1,352 pages
and ranked 963 recipes. Their top-50 sets were identical. The old versus new
top-50 overlap was 28%, below the historical 35% publishing floor. The reviewed
candidate and GitHub artifact digest are recorded in the checked-in plan.

Only an uncapped daily refresh of that exact catalog, model and scope can
replace that exact prior leaderboard. It must pass the ordinary publication
thresholds against the reviewed candidate, plus 70% top-50 agreement, 80%
reciprocal ranking-size stability, required publisher diversity and no HTTP
cache reuse. A scope mismatch or failed check leaves the serving snapshot
unchanged. The plan is consumed in the same committed state as a successful
refresh. Subsequent refreshes use the normal gate and compare against the last
certified snapshot. There is no model-version bump or lowered quality threshold.

The PR rehearsal exercises the same ranking, mobile bundle and authority
commands with read-only credentials and no deployment. A successful rehearsal is
not a live release. After approval and merge, run the Slow Cooker workflow on
main in daily mode. Validate the live authority flag, manifest generation and
first recipe page before reporting success.

Rollback: revert the scope/plan change and invalidate current authority before
reintroducing the former source scope. Never make the historical snapshot
authoritative as part of rollback.

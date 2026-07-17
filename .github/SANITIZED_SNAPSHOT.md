# Sanitized public snapshot

This GitHub history starts from a reviewed source snapshot instead of the original local
development history. The local history contained private evaluation artifacts that were
later ignored, but pushing that history would still publish the old Git objects.

The public snapshot therefore excludes:

- `.env` and API credentials;
- private photos and local databases;
- private review records and raw external-provider retry results;
- local release tags that point into the private history.

The `v0.1.0` documents preserve the historical local-release evidence. Their annotated
local tag is intentionally not part of this public repository. CI validates the current
source, documentation, public synthetic fixtures, and Mock contracts without requiring
that private-history tag.

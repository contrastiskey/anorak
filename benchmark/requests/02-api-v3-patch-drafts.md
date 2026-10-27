## API v3: PATCH discards unpublished draft changes

The v3 update endpoints use the live version of a page or snippet as the
starting point instead of its latest draft. A PATCH therefore loses every
existing draft change it doesn't repeat in its payload.

To reproduce, on a live page:

1. PATCH it with `{"seo_description": "A draft description"}`. The response
   shows the new draft with `seo_description` set.
2. PATCH it again with `{"seo_title": "A draft title"}`. The response has
   `seo_title` set, but `seo_description` is back to `""`.

Fix the update (PATCH) endpoints for pages, and for snippets that have draft
state, so that an update starts from the latest revision. Fields left out of the
payload keep their draft values, including child relations (InlinePanel items).
This applies both to saving a draft and to publishing in the same request
(`"meta": {"action": "publish"}`).

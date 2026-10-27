## Changing a page's slug can delete every automatically-created redirect

Reported in issue #11338.

Steps to reproduce:

1. Create and publish a page, change its slug and publish again, so Wagtail
   automatically creates a redirect from the old URL.
2. Create and publish a page of a type whose URL doesn't depend on its slug
   (for example, one that overrides `get_url_parts()` to build the URL from
   the page id).
3. Change that page's slug and publish again.

Expected: no redirect is needed for the second page, and the redirect from step 1
is kept.

Actual: the redirect from step 1, and every other automatically-created
redirect, is deleted.

Fix it so that a slug change or a move that leaves nothing to redirect doesn't
touch existing redirects. The redirect batch creator
(`BatchRedirectCreator` in `wagtail/contrib/redirects/signal_handlers.py`) must
also leave existing redirects alone when it processes an empty batch.

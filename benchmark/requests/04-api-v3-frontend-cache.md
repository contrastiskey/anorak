## Front-end cache purging for the v3 API

Reported in issue #14729. The v2 API purges its detail URLs from the front-end
cache (`wagtail.contrib.frontend_cache`) when content changes, if
`WAGTAILAPI_USE_FRONTENDCACHE` is on. The v3 API doesn't yet. Add the same for
the v3 endpoints that allow anonymous reads: pages, images, documents and
redirects. Snippets, locales and sites always need a bearer token, so skip them.

Requirements:

- A module `wagtail.api.v3.signal_handlers` with:
  - `use_frontend_cache()`: true when `WAGTAILAPI_USE_FRONTENDCACHE` is on and
    `wagtail.api.v3` is installed. If the setting is on but
    `wagtail.contrib.frontend_cache` isn't installed, raise
    `ImproperlyConfigured`. Check installed apps with `apps.is_installed` from
    `django.apps`, imported into the module (tests patch
    `wagtail.api.v3.signal_handlers.apps.is_installed`).
  - `register_signal_handlers()` and `unregister_signal_handlers()` for pages.
  - `purge_page_from_cache(page)`.
- Images, documents and redirects each get their own module, connected from
  their own app config when `use_frontend_cache()` is true:
  `wagtail.images.api.v3.signal_handlers`,
  `wagtail.documents.api.v3.signal_handlers` and
  `wagtail.contrib.redirects.api.v3.signal_handlers`. Each has its own
  `register_signal_handlers()` and `unregister_signal_handlers()`. The v3 API
  app connects the page handlers.
- Purge the object's v3 detail URL, built from `WAGTAILAPI_BASE_URL` and the v3
  detail path (for example `http://api.example.com/api/v3/pages/2/`):
  - pages: when published, unpublished or deleted, but not when a draft is
    saved;
  - images, documents and redirects: when saved again or deleted, but not when
    first created.
- If the v3 URLs aren't mounted, skip the purge instead of raising. Look the URL
  up with `reverse` imported into the module (tests patch
  `wagtail.api.v3.signal_handlers.reverse` to raise `NoReverseMatch`).
- Make `wagtail.contrib.frontend_cache.backends.dummy.DummyBackend` usable in
  these tests. Backends are instantiated for each purge, so record purged URLs
  on the class, as `DummyBackend.urls`, and add a `DummyBackend.reset()`
  classmethod that clears them.

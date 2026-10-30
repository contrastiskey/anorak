## Serve pages in more than one format, chosen by the Accept header

A page should be able to serve more than one representation from the same URL,
chosen per request from the `Accept` header: for example, HTML for browsers and
Markdown for AI agents. Today sites do this with custom mixins, and get the
caching wrong.

Add to pages:

- `Page.response_media_types`: the media types a page type can respond with.
  The default is `["text/html"]`. The first item is the default type.
- `Page.get_response_media_type(request)`: the item of `response_media_types`
  that the request's `Accept` header prefers, the way Django's
  `HttpRequest.get_preferred_type()` decides: the highest quality value wins,
  and between equal quality values the type listed first in the `Accept` header
  wins. When nothing in the header singles out one of the types (for example
  `Accept: */*`, or no `Accept` header), or it accepts none of them, return the
  first item of `response_media_types`.
- `Page.get_vary_headers(request)`: the list of request header names the page's
  responses depend on. By default this is `"X-Requested-With"` when the page
  has an `ajax_template`, plus `"Accept"` when it has more than one item in
  `response_media_types`, and an empty list otherwise.

Wagtail's page-serving view adds these headers to the response's `Vary`
header. This must also work when a page type overrides `serve()`, for routable
pages (every route), and for responses returned by `on_serve_page` hooks.
Responses from `before_serve_page` hooks are not the page's own response, so
leave them alone. Keep any `Vary` values already on the response, and don't
duplicate them.

Add a system check that rejects invalid values of `response_media_types`. It
must be a non-empty list or tuple of strings of the form `type/subtype`, with no
wildcards. Report an error with id `wagtailcore.E008` whose message mentions
`response_media_types`.

Pages with a single media type, which is every page by default, behave exactly as
before, apart from the `X-Requested-With` vary header for pages with an
`ajax_template`. Document the feature for developers.

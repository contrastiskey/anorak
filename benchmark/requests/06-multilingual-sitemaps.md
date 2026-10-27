## Sitemaps miss pages on multilingual sites

Reported in issue #14704. With `WAGTAIL_I18N_ENABLED`, the sitemap only walks
the page tree under the site's root page. It therefore only lists pages in the
root page's locale, with their translations as alternates. Two kinds of pages
are missing:

1. Pages that only exist in another locale, with no counterpart in the root
   page's locale.
2. Translations whose root-locale version isn't live or isn't public, such as
   an English draft with a live French translation. The English page is
   filtered out, so the French one is never reached.

Change the sitemap so that, when internationalisation is enabled, it also
includes the page trees under the root page's translations. Each page appears
exactly once, as its own `<url>` entry. When alternates are enabled, the entry
links to the page's live translations. This keeps pagination correct: the
sitemap's `get_urls()` returns exactly one URL per paginated item. Pages that
aren't live and public are still left out, but their live, public translations
are listed. With internationalisation disabled, the sitemap is unchanged.

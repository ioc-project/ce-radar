# Provenance of the copied site assets

The look of this site is copied from the SCOPE documentation site so the two read as one family.

- **Source**: `ioc-project/scope`, branch `main`, commit `6f7bab7df6e0f1f06fa9146b6d97b086f5435acc`.
- **Copied byte for byte**:

| Source path | Local path |
|-------------|------------|
| `overrides/partials/header.html` | `overrides/partials/header.html` |
| `overrides/partials/nav.html` | `overrides/partials/nav.html` |
| `overrides/partials/source.html` | `overrides/partials/source.html` |
| `docs/assets/extra.css` | `docs/assets/extra.css` |
| `docs/assets/outshift-logo.svg` | `docs/assets/outshift-logo.svg` |

- **Adapted** (not a copy): `mkdocs.yml` follows SCOPE's, with RADAR's identity and navigation; analytics and the cookie-consent banner are left out, since the measurement identifier is SCOPE's.
- **Theme version**: the overrides target `mkdocs-material` 9.7.7, pinned in `docs/requirements.txt`. Re-copy the upstream partials when raising it.
- **Fonts**: the theme loads Inter and Roboto Mono from Google Fonts, as the SCOPE site does. To self-host, set `theme.font: false` in `mkdocs.yml` and provide the fonts.
- **Re-sync**: fetch the five files from the SCOPE commit you want (`gh api repos/ioc-project/scope/contents/<path>?ref=<commit> --jq .content | base64 -d`), replace the local copies, record the new commit here, and compare the result in `make docs-serve`.

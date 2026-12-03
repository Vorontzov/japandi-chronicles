# Japandi: The Art of Japanese and Scandinavian Design

A dependency-free static site for GitHub Pages.

## Publish
1. Create a new public GitHub repository named `japandi-chronicles`.
2. Upload the **contents** of this folder to the repository root (including `assets`, `index.html`, all article/archive pages, and `.nojekyll`). Commit to `main`.
3. In repository Settings > Pages, select Deploy from a branch, `main`, `/ (root)`, Save.
4. GitHub will provide the public address.

## Preview locally
Open `index.html` directly, or run `python -m http.server 8000` in the folder.

## Editorial status
20 serialized installments, with original source passages grouped by subject, new editorial leads and next-part transitions. 131 numbered research sections assigned once in the main series. The roadmap and complete original exports are in the research library; restored editions retain extra links and diagrams. The series is an editorially framed first edition, not a full sentence-by-sentence literary rewrite or a completed independent fact-check.

## Visual rights and links
The source exports contain temporary image URLs rather than original photography files. The website tries to display those URLs and supplies click-to-expand, original links and image searches. The image server cannot be reached from the build environment. A local SVG editorial illustration provides a fallback; it is not a documentary photograph. Verify image availability, source accuracy, and rights before public publication. Unexported gallery images and citations cannot be recovered exactly. The registry preserves all distinct external document relationship URLs.

`content-register.json` maps every numbered section to an installment and contains the exact URL inventory.

Five additional Wikimedia Commons visuals have source and license credits; their remote URLs were inspected but file download was blocked. Offline thumbnails are original illustrative SVGs.

## QA
All local links and source-register URLs were checked. Browser controls and responsive layout were tested using isolated HTML previews because local navigation was blocked. External image loading and live deployment remain unverified.

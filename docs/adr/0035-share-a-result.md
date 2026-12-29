# 0035: Share a result with its evidence

Date: 29 December 2026. Status: accepted as part of milestone 8. Extends [ADR 0029](0029-check-claims-on-the-website.md).

## Context

A journalist needs to use a result in an article, with its sources and credits. Until now, a check could only be opened again by someone who had kept its address.

## Decision

- **The history needs no new table.** Every step of a check is already saved with its time. The first step of each check gives the list, so older checks appear in it too.
- **Each check has the address `/check/ID`,** answered by the server. The old `#check=ID` still works.
- **The verdict comes first in every title,** such as "Contradicted: The fire near…". A shared link must not spread a wrong claim as if it were true. An unfinished check says "Not checked yet".
- **Only a measured check gets a preview for other sites.** A declined claim may be about a person or a war, so its page has a title and nothing else to show around.
- **The server draws the preview picture and the card image,** from the same evidence card as the website. Chat apps do not run JavaScript, and a picture that a browser sends in could say anything.
- **Pillow draws the text,** approved by the owner. rasterio cannot write text. Pillow needs no other package.
- **Two fonts come with the program:** B612 and Besley, under the SIL Open Font License, as on the website. B612 has no letters such as ł, ğ and č, so Besley draws those. Words in other scripts, such as Arabic, become "[…]", so that a gap is visible.
- **The PDF comes from the print view of the browser.** This needed no library. The map cannot be printed, so the page prints a cut-out of both images instead.
- **A report of a wrong result never changes a check.** It goes into the table `reports`, and a person reads it with `skywitness reports`. It asks for no e-mail address. Reports are not shown on the website, because anybody can write anything into them.

## Consequences

- "Permanent" means as long as this server and its database exist. On one's own computer, nobody else can open the link. The website says so.
- **The history shows every check to everyone who can open the website.** This is fine on one's own computer. It must be decided again before the website is opened to others, like the missing accounts and limits.
- Checks from before milestone 6 have no saved map. They open with the full evidence, but without a map, preview picture or card image.
- **Checks and reports are kept for good, pictures for 90 days.** The owner decided this on 29 December 2026. It replaces the planned limit of 50 GB. The outline of the measured area stays, about 2 KB for each check, so the map, the preview and the card image are drawn again when someone opens an old check. That takes about half a minute and needs the image servers. Only the two photos for the command line are gone for good. The server cleans up when it starts and then once a day, the command line each time it is used.
- The pictures are drawn again for each request, in about 0.2 seconds, and are not saved.
- The demo website has the source text and the print view, but no card image and no reports, because it has no server.

## Alternatives

- **A PDF library:** the print view was good enough.
- **Drawing the picture in the browser:** no new library, but no preview for links, and the same card twice in code.
- **An own table with title and date for each check:** a second truth beside the saved steps, and older checks would be missing.

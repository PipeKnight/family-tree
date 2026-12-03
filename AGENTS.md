# Family tree project instructions

## Evidence and research

- **Reliable, direct evidence is enough.** Mark a fact or relationship as confirmed when a reliable document or source clearly identifies the right person and directly establishes that particular claim. Do not wait for the owner to approve the finding, and do not require a separate pull request for confirmation. A reliable index can establish what its entry says; identify it as an index, not as an original record you have inspected.
- Apply this standard to **each fact and each relationship separately**. A marriage record can confirm a marriage, not a child's parentage. A record can establish someone's birth date or identity while their connection to this tree remains uncertain.
- Mark indirect links as hypotheses (`?` or `_STATUS HYPOTHESIS`). A matching given name and patronymic, a 20–30 year age gap, and a shared village can suggest parentage; they do not prove it without direct evidence. Record what supports the hypothesis and what would test it. Do not merge people on a surname, patronymic, age, or place alone.
- The owner's supplied facts about the four grandparents are confirmed as family testimony; cite them as such, not as archival findings. This does not confirm the birth details or ancestry of the great-grandparents. From the great-grandparent generation back, use the handwritten tree, PDF, and user-entered Genotek entries as research leads unless independently supported. Membership in an extended family does not establish a specific line of descent.
- Cite sources at the relevant fact or relationship. Record the archive, fond, inventory, file, folio or reverse side, entry number/date, and a stable public link where available. Label an original, transcript, index, or family account accurately. Preserve disagreements and alternate readings with their sources; do not silently overwrite or merge them.
- Research every discovered ancestral surname and branch, including maiden names and spelling variants. Do not privilege a fixed surname list or assume one branch shares another branch's geography. Check historical jurisdictions and duplicate village names. For an unknown maiden name, prioritize the marriage entry and other primary records that might name the person before marriage.

## Research tracking

- Keep the Russian [source index](SOURCES.ru.md) current. Distinguish the original record, an index or transcription, and an unverified catalogue lead. List the exact facts and people supported, and state what remains unproven. Keep private correspondence and identifying details of living people out of the public index.
- Track outgoing research as one Russian draft per file in [the request queue](requests/README.ru.md). Record the recipient, archive references, purpose, and current status. Use placeholders for the applicant and private attachments. A draft is not permission to send; mark requests as sent only after verification.

## GEDCOM, publication, and viewer

- Keep names in the original Cyrillic, using GEDCOM 5.5.1 `NAME.ROMN` for Latin transliteration and `GIVN`/`SURN` where known. Prefer a documented Latin spelling when available; retain useful variants for search. Do not invent patronymics or surnames. Keep stable IDs.
- The graph is one pannable, zoomable board. Show all public people and their recorded connections at once, with unrelated or unlinked groups clearly separate. Selecting a person opens their card and moves the camera to them; it must never hide other branches, change the layout, or filter by generation. Keep the list view, search, and visually distinct hypotheses.
- `data/public.ged` is the source for the public site, not the full working tree. Keep the English README primary, link its Russian version, and maintain the permanent GitHub Pages link. Regenerate the plain-text `PEOPLE.md` and the site's crawlable name index from the public data; exclude masked entries. Verify the change and its data diff before publishing.
- After changing the public GEDCOM, run `python3 scripts/name_index.py data/public.ged > PEOPLE.md`, `python3 scripts/render.py --public data/public.ged dist/index.html`, and `python3 -m unittest discover -s tests -v`.

## Privacy and Genotek

- Evidence and permission to publish are separate. A confirmed fact does not grant permission to disclose private data. Use the agreed masks for the owner and both parents: first and last characters of each name, separated by exactly three asterisks. Their records may contain only the masked labels, permitted links, and technical tags, not transliterations, dates, places, sex, sources, photos, or notes.
- Review sources, connections, file content, the HTML, and embedded data for indirect disclosures. Keep raw exports, private notes and images, addresses, contact details, DNA and health data, credentials, and unencrypted backups out of public Git history, issues, pull requests, CI, logs, and artifacts. Cite an open source rather than copying a private image or scan.
- With authorization, the same repository may contain only a verified encrypted backup at `archive/tree.ged.age`. Plaintext and the private key never enter the repository or CI; CI builds solely from the public GEDCOM. See [encrypted backup instructions](docs/private-backup.md).
- In Genotek, prefer an official genealogy export. Otherwise only read the visible family-tree cards and links; do not modify them or access unrelated health, genetics, or raw DNA sections. Verify coverage and preserve what was not present or could not be verified.

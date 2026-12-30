# Legal position — verified 2026-08-27

**I am not a lawyer and this is not legal advice.** It is a record of what each source's
published terms actually say, checked rather than assumed.

## A retraction

I previously reported **"100% commercially clean claims."** That figure was circular. It
counted claims by a `licence` label, and I had assigned those labels myself — marking
openBD, Open Library and "publisher" as `open` based on Step 0 to-dos I never completed.
The data was clean because I said it was clean.

Having actually read the terms, the honest numbers are:

| | share |
|---|---:|
| Usable in a **free** release | **100.0%** (375,347 / 375,347) |
| Usable in a **commercial** product | **75.1%** (281,855 / 375,347) |

## Source by source

| Source | Claims | Verified terms | Commercial |
|---|---:|---|---|
| **BnF** | 22,409 | **Etalab Open Licence** since 2014. Commercial reuse explicitly permitted, attribution required. | ✅ |
| **DNB** | (few) | **CC0** — public domain, no conditions. | ✅ |
| **Library of Congress (LoC)** | (new) | **US government work (17 USC §105)** — public domain in the US. **Nick's inference, not a stated LoC licence**: MDSConnect says only "research and development usage". Kept only from records LoC itself created (`040 $a DLC`); `520`/`856` never read. | ✅ US; ⚠️ EU database right outside it |
| **Wikipedia** | 194,668 | Facts are not copyrightable (*Feist*). We extract facts only, never prose. | ⚠️ US yes; **EU open question** |
| **Wikidata** | 158 ids (2026-12-07); item ids, German names and creators' GND ids for ~4,300 works (pipeline claims, 2026-12-07) | **CC0** for all structured data (main, Property, Lexeme and EntitySchema namespaces), checked on Wikidata:Licensing 2026-12-06. Always the item a work's own Wikipedia article links to, never a search by name. Published: the AniList id (P8731), after a strict check against AniList's entry; each bound line's item is in `meta.anilist_wikidata`. Pipeline only (claims with source `wikidata`, licence `cc0`; `tier0/wikidata_names.py`): the item id, its German label / aliases / German Wikipedia title, and the GND ids (P227) of its authors and illustrators -- the evidence by which a German library line is placed under the right work (`docs/dnb-design.md`). Answers cached 28 days. | ✅ |
| **"publisher"** | 50,926 | Wikipedia-derived values whose `<ref>` cites a publisher page. We never fetched the publisher. Provenance is Wikipedia; attribution points onward. | ⚠️ same as Wikipedia |
| **LNRelease** and its manga fork **mangarelease** (release lists) | (new, 2026-12-29) | **MIT** for the repository, its data files included (`LICENSE` read 2026-12-29); its notice is carried in `LICENSE-DATA.md`. A third party's table of facts it read on publisher and store pages. We read its two files, never a page, and take only the rows it read on a publisher's **own** site, for publishers whose site terms were read and do not turn robots away (`docs/release-lists-design.md` §2): ISBN, release day, volume number. Nothing from a store, a distributor or an aggregator. | ⚠️ as Wikipedia: facts; not in `clean_claim` (point 6) |
| **Penguin Random House** (title data service) | (new, 2026-12-29) | Its service terms: no right to pass on descriptions, covers or promotional material; silent on facts. Facts only, credited, key never stored or shown (point 7) | ❌ not until looked at |
| **Media Arts Database** (National Center for Art Research, Japan) | (new, 2026-12-30) | Its terms allow use under **CC BY 4.0**, with credit and a note that the data was edited (read 2026-12-29). The records it takes from the National Diet Library's own catalogue are CC BY by that library's table of providers (read 2026-12-30); records it holds for anybody else are never read (`docs/madb-design.md`). | ✅ |
| **openBD** | 58,929 | Rights granted for **"book promotion and introduction"**; data must not be altered. | ❌ **purpose-limited** |
| **Open Library** | 34,563 | Internet Archive terms: access for **"scholarship and research purposes only"**, use certified **"noncommercial"**. API explicitly *not* intended as a bulk backend — use the monthly dumps. | ❌ **noncommercial** |
| Google Books / MangaDex / Rakuten | 0 | All forbid database-building and/or commercial use. **Not used.** | ❌ (excluded by design) |

## What is genuinely settled

- A **free, non-commercial release is defensible today.** Every source permits it.
- **BnF and DNB are clean for any use**, including paid — the only two catalogue-fact sources verified so. (Wikidata's CC0 is verified too; it supplies AniList ids, and the German names and creator ids by which German library lines are matched to their works.)
- The three sources we walked away from *were* correctly excluded, and that judgement holds.
- Nothing was scraped. Publisher pages are cited, never fetched. Rate limits were
  respected; one 429 from Wikipedia led to a 1.1s throttle and disk caching.

## What is not settled

1. **openBD's purpose limitation.** "Book promotion and introduction" plausibly covers a
   free catalogue that drives people to buy books. A paid metadata API is a harder
   argument. Needs either permission or exclusion from the commercial tier.
2. **Open Library is noncommercial by Internet Archive's terms** — that is explicit, not
   ambiguous. Also: we made ~25,000 individual API calls where they direct bulk users to
   the dumps. **Switching to the dumps is both more correct and better behaved**, and
   should happen regardless of the commercial question.
   Cover coverage is bounded by Open Library itself: every cover the API returns for an
   ISBN it knows is already harvested from the cached responses with no further requests,
   and an ISBN it does not know yields nothing from any endpoint. Raising cover coverage
   is a source question, not a request-volume one.
3. **The EU sui generis database right.** Facts are free in the US under *Feist*; the EU
   grants exactly the sweat-of-the-brow protection *Feist* rejected. Europe is the target
   market, so this is not theoretical. **This is the one that genuinely needs a lawyer.**
4. **Attribution is required and not yet surfaced.** BnF's licence and openBD's terms both
   require retaining source attribution. We store `source_url` per claim but no published
   artifact displays it. A dump must ship attribution.
5. **The LoC public-domain basis is Nick's inference, not a stated LoC licence.** 17 USC §105
   places US government works in the public domain domestically; MDSConnect's own terms say
   only "research and development usage" — a use restriction, not a licence grant. Kept only
   for records LoC itself created (`040 $a DLC`; a record LoC copied from another library is
   never read as a twin, evidence or a fact); `520` and `856` are never read regardless. Outside
   the US the same EU sui generis database-right caveat (point 3) applies to LoC-derived facts
   as to every other source (docs/krcn-design.md §2, §18).

6. **A release list's licence covers the list, not the pages behind it.** The lists' MIT licence
   settles what its maintainers hold; the days and ISBNs are facts their scrapers read on publisher
   pages. We narrow what we take to publishers whose own site does not forbid automated reading
   (the table in `docs/release-lists-design.md` §2, held a second time by the contract gate), and
   leave out every publisher that does. One of the sites in the table (yenpress.com) has terms that
   forbid republishing its "material" without naming data or robots; the catalogue already carried
   several thousand of the same days and ISBNs through Wikipedia tables citing the same pages.
   The claims are licensed `mit` and stay out of `clean_claim` until this is looked at with the
   EU database-right question (point 3).

7. **Penguin Random House's title data service** (`tier0/prh_titles.py`, approved by the maintainer
   2026-12-29). An official interface, used with the project's own registered key. Its terms (effective
   2026-11-09, read 2026-12-29) cover business, operational and integration uses, give no right to pass
   on descriptions, cover images or promotional material, and are silent on keeping or publishing
   facts. We keep facts only (ISBN, on-sale day, volume number, page count, series name to match on),
   credit the service, and hold its claims out of `clean_claim` (label `noncommercial`). If the service
   objects, the source is one entry in a table: removing it removes its claims from the next build (the
   volumes only it made then retire, which the retired-ids gate asks a person to confirm).

## Practical consequences

- **Ship the free release.** It is clean, and it is the step that tests adoption anyway.
- **Do not sell access to the current dataset.** At 75.1% commercially usable, a paid tier
  would need to be built from `clean_claim` only — losing every openBD and Open Library
  date, which is most of the Japanese and much of the English corroboration.
- **The commercial path runs through DNB and BnF**, both verified clean, both national
  libraries, both usable at any scale. That reinforces the earlier finding that DNB should
  be a primary source rather than a verifier.
- **Get counsel before charging anyone**, specifically on the EU database right and on
  whether openBD's purpose limitation admits a paid API.

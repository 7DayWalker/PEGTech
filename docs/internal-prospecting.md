# PEGTech internal public-source prospecting

This is a PEGTech-owned internal workflow, not a product or service for PEGTech customers. Explee was studied only as a workflow reference; there is **no Explee client, credential, API call, database, enrichment service, campaign import, or sending integration**. PEGTech's configured web-search provider is used for staff-triggered company discovery, but there is no third-party lead-list/enrichment adapter. Flexible discovery is the default; approved-host-only behavior remains optional. Extracted records stay pending until a staff member reviews the cited evidence, and the workflow does not send or schedule outreach.

## Reference research (not an implementation dependency)

The official Explee public pricing page, read on 2026-10-26, described its Outreach Agent at about $30 per 750 emails, marked database semantic search and custom AI enrichment as free, and listed deep research from $5 per 1,000 and emails from $10 per 1,000. Its public OpenAPI describes credit-based person search/email enrichment and a campaign-import flow where importing is free but sending is billed. The pricing page and API detail do not line up cleanly, and PEGTech account-specific pricing/entitlements were not verified. These figures are only historical reference material, not PEGTech costs, and no Explee account call or paid request was made. Sources: [Explee pricing](https://explee.com/pricing) · [public OpenAPI](https://api.explee.com/public/api/openapi.json).

The workflow separates discovery, evidence review, suppression and any later action. The web-search adapter is server-side; there is no Explee or lead-list vendor adapter, and PEGTech's workflow deliberately stops before outreach.

## Current source state and source research (2026-10-26)

Production baseline commit `0b55805` was deployed and later verified healthy; Tavily search and the crawler gate were enabled. Bounded helper smoke checks returned five Lagos barbershop search results and fetched one robots-allowed public page, but the parser extracted no business record. No prospects were persisted and no messages were sent. Those checks did not exercise the authenticated staff discovery route. The current uncommitted research/draft changes and migration `8b6c71e4d2af` have not been deployed or applied to production. Flexible business discovery does not require a source-class or exact-host approval before safe public search-result pages can be inspected. Auto-discovered hosts are tracked as such, not as owner-approved; the approved-host catalog remains an optional strict mode. Explicitly paused/rejected hosts or classes remain blocked. Manual records and CSV imports accept safe HTTPS citations without fetching the pages and remain pending for staff evidence review. Public visibility or robots permission is not, by itself, a legal authorization; the source-specific research below is guidance about known terms/risks, not a universal hand-approval gate. Synthetic/demo examples in the UI and segment definitions are illustrative, not real collected leads.

| Candidate | Research finding | Current decision |
| --- | --- | --- |
| [SMEDAN Select](https://smedan.gov.ng/select/) | Official curated MSME showcase with filters and public company/person details. The page links to business enlistment, but the Select page did not expose a directory-use licence or scraping permission. [SMEDAN's privacy policy](https://smedan.gov.ng/privacy-policy/) describes personal-data processing for its site/services, user rights and some marketing uses; it does not establish PEGTech's right to reuse Select listings. The policy gives `info@smedan.gov.ng` as a contact for questions. | **Promising for a permission request only. Not approved.** A permission-request draft is saved at [`docs/smedan-select-permission-request-draft.md`](smedan-select-permission-request-draft.md); it has not been sent. No listing was collected into PEGTech. |
| [Lagos Chamber member directory](https://odoo.lagoschamber.com/business-directory/page/191) | Search/fetch returned member names, emails and locations across paginated pages. The directory's terms/reuse permission were not established in this review. | **Do not automate or harvest** until LCCI provides written permission and terms are reviewed. |
| [Abuja Chamber (ACCI)](https://accinigeria.com/) | Site advertises a public local-business directory plus a member-only portal. No applicable data-reuse or automated-access permission was established. | Not approved; do not automate pending terms and written authorization. |
| NEPC exporter information | Official pages describe an exporter-information database/verification service. Access and reuse terms for prospecting were not established. | Not approved; not a general SME lead source. |
| BusinessList, NigeriaBusinessWeb, MyHustle | Their reviewed terms/AUPs prohibit automated extraction or data-mining absent permission. | **Do not crawl/use without explicit written permission.** |

These are source-specific notes from earlier research, not a requirement to hand-approve every host or source class in Flexible mode. Known prohibitions and explicit PEGTech pause/reject decisions still apply; the crawler's technical safeguards do not override a site's terms or the DPO/legal review.

The [Nigeria Data Protection Act 2023](https://ndpc.gov.ng/wp-content/uploads/2024/03/Nigeria_Data_Protection_Act_2023.pdf) includes transparency, purpose, access and objection rights; it specifically gives a data subject the right to object to direct marketing. The [NDPC General Application and Implementation Directive (GAID) 2025](https://ndpc.gov.ng/wp-content/uploads/2025/07/NDP-ACT-GAID-2025-MARCH-20TH.pdf) states that consent is required for direct-marketing activity. This is a gating compliance issue, not a feature implementation or legal opinion: PEGTech must obtain its DPO/legal review of collection, lawful basis, notice/source transparency, consent, retention, recipient market and any cross-border processing before using personal data for marketing. Automatic sending remains out of scope.

## Campaign segments and record model

The system has six editable PEGTech campaign/ICP segments: Education providers, Growing startups, SME founders, Mobile-first businesses, SMB SaaS Founders, and SMB service firms. SME founders and SMB service firms are priority 1. The discovery panel quick-selects Port Harcourt, Lagos, Abuja, the US, and the UK; a custom market/country option preserves the earlier free-form location input. Starter pain points are hypotheses, and named companies are not seeded—examples are illustrative archetypes, not verified market counts or leads. Confirm ICP copy against PEGTech's current offer before qualification.

Company records are separate from decision-maker/person records. Companies carry segment, industry, domain/website, geography, source links/evidence, independent review, a recommended PEGTech offer, confidence, and cited research evidence. People link to a company where known and keep their own contact citations and review. Manual creation and CSV import do not fetch pages or require a host to be pre-registered; they validate safe HTTPS citations and reject hosts/classes explicitly paused or rejected. New records remain pending for human review. Email fields require an exact citation and staff attestation that the page explicitly publishes the address. Do not infer or enrich email addresses. Discovery, CSV import, and manual creation check CRM duplicates by exact email, normalized phone/domain, and unambiguous company name; CRM details are not copied into prospecting records or returned to staff discovery responses.

## Native workflow

1. Staff starts **Admin → Prospecting → Business research** with a business category, target market, optional service signal, optional ICP, and source mode. Flexible remains the default; `approved_only` preserves exact-host allowlist behavior. The custom-market option keeps the original free-form location and ISO-country-code inputs.
2. The server sends only business-search terms to its configured web-search provider. The provider key stays server-side. Search cards are transient; selected, relevant results can queue for inspection if their URLs pass HTTPS and host-safety validation. Flexible mode does not require prior approval of each source class or host. Explicitly paused/rejected hosts and source classes remain blocked.
3. Flexible results create transparent `auto_discovered` host records (`use_permitted=false`; no owner approval is represented). Source-type labels are heuristic suggestions, not verification that a host is an official site or directory. The optional approved-source catalog is used by `approved_only` mode and the separate manual page-fetch tool.
4. A database-backed worker checks each host's `robots.txt` before fetching selected search-result pages. It follows no redirects or links, does not cross to another host, and applies public-IP/SSRF checks, per-host delays/rate limits, bounded timeouts, page counts and response sizes. An unavailable or unsafe robots response stops the run; disallowed pages are recorded as not fetched.
5. The parser extracts limited public business facts and explicitly published business/work contact details. It does not guess/enrich contacts, validate deliverability, or store full page HTML. A deterministic offer-fit helper looks for the strongest page-cited signal for Web Development, Mobile Apps, Digital Marketing, or AI Solutions and records confidence plus a short quote/source link. Weak or absent evidence stays low-confidence or unknown. Directory copy is not attributed to listed businesses; a missing company-owned URL is recorded only as a directory-listing gap, never as proof that a company lacks a website. CRM duplicates are skipped and counted. Every new company/person remains pending; the helper's offer suggestion is not proof of buying intent.
6. Before drafting, staff must verify the cited business/contact evidence, approve the record, mark it fit, and select/edit one PEGTech offer. The email recipient must be a work/business address explicitly published on that record's cited source page. `POST /api/admin/prospecting/drafts/generate` rechecks review/fit, suppression, source eligibility, and citation linkage, then saves a text-only `ProspectingActivity` in `draft` status with no due date. It may use the configured AI provider chain or a conservative local fallback; contact email/phone is not included in the generation prompt. Staff review/edit/copy the draft and handle any sending manually outside PEGTech. There is no SMTP, Gmail, campaign, message-sending, or scheduling call in this workflow.
7. Staff may also manually enter a company/person or import CSV records with safe HTTPS citations and evidence notes. The CSV template separates `company` and `person` rows and uses `GET /api/admin/prospecting/imports/template`. A person must match an existing company or a company row in the same file; text alone never creates a company. The parser enforces its documented column allow-list, caps files at 1 MB / 250 rows, previews before import, binds the preview to the exact file and staff account for 15 minutes, and rechecks citation safety, explicit source blocks, suppressions and duplicates at commit. Duplicate rows are skipped, invalid rows prevent commit, CSV bytes are not stored, and imported records remain pending human review. Email rows require the exact same `email_source_url` as `source_url` and `email_publication_confirmed=true` only when the cited page explicitly publishes the address.
8. The optional owner-managed catalog and `/sources/{id}/discover` endpoint retain the strict workflow: an approved source class and exact host are required before staff can submit explicit page URLs through that tool. Owner approvals, pauses and rejections stay in append-only review history. This strict path is not a prerequisite for Flexible discovery.
9. PEGTech's do-not-contact ledger is applied locally before staging and is never synced to another provider. Marking a contact opted out records suppression; marking a company opted out suppresses its linked people and known domain locally. Suppressed records cannot receive new drafts or follow-up actions.

## Safety and operational limits

- `PEGTECH_PROSPECTING_CRAWL_ENABLED=0` by default; web search is separately controlled by `PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED`. When the crawl switch is enabled, Flexible discovery can inspect safe public result hosts without prior per-host or per-class approval. The owner-managed catalog remains optional for approved-only mode and the separate explicit-page fetcher.
- Explicitly paused/rejected hosts and source classes block new flexible runs. Approval, pause and rejection records are kept for the optional catalog; `auto_discovered` hosts are never represented as owner-approved.
- HTTPS on the standard port and exact hostname binding are required. The fetcher pins a vetted public IP, rejects private/reserved DNS destinations, uses TLS hostname verification, rejects redirects, caps requests at five pages per run and HTML response size at 1 MB, and uses a five-second request timeout. No raw page bodies are persisted.
- `robots.txt` is checked for every run and its applicable rules and crawl delay are honored. If a delay exceeds the worker's supported limit, use manual review rather than weakening the limit.
- Prospecting requests do not send email, WhatsApp, Calendar invitations, or campaign messages. The draft-generation endpoint only saves a local email draft; it requires an approved/fit record, a selected offer, an explicitly cited published business/work email, and a currently usable source. Suppression/opt-out blocks drafting. No sender, queue, scheduler, Gmail, SMTP, Calendar, or campaign-send integration is invoked.
- Discovery is queued with HTTP 202 and processed by a database-backed background worker. Workers claim runs with a conditional status update, renew a bounded lease around network requests, fail stale runs rather than replaying partial pages, and poll run status in the staff UI. Network fetching does not run inside the request/response path; the queue is internal to the PEGTech API/database and adds no vendor or sender integration.
- A scheduled purge deletes stale people, unlinked companies, terminal-run page metadata, terminal runs and minimized record events in bounded batches. Record age is measured from the last record update; `PEGTECH_PROSPECTING_RETENTION_DAYS` must be positive in production and `0` disables record purging in local development. No period is selected in this branch—PEGTech's owner/DPO must choose it.
- Suppression identifiers are governed separately by `PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS`: a positive value expires old ledger entries after that period; `-1` explicitly retains them indefinitely; `0` is unconfigured in development. Production startup fails until the owner/DPO selects either a positive period or indefinite retention. An opted-out flag remains on a still-retained person/company record until that record is purged under its own period. Source registry and owner-review evidence are preserved by the current purge and still need a separate retention decision. These configuration guards record a technical setting; they do not approve the policy.
- A staff-only `GET /api/admin/prospecting/events?entity_type=company|person&entity_id=…` endpoint exposes minimized record history (actor, changed field names and workflow-state snapshots only; no names, emails or source text). Source permission decisions remain in their separate append-only review history.
- This code is a workflow/control surface, not legal advice; source terms, privacy law, lawful basis, direct-marketing consent, cross-border processing and the applicable privacy notice still require PEGTech's DPO/legal review.

## Costs and external calls

Business search uses the configured web-search provider API; its plan, usage limits and charges depend on PEGTech's account. If AI drafting is enabled, it uses the configured AI fallback chain for a bounded business brief and selected offer; recipient email/phone is omitted, and a local fallback is used when the provider is unavailable or output fails the draft-safety checks. The workflow has no third-party lead-list database or contact-enrichment service. If fetching is enabled, each queued run makes requests from PEGTech's API host to the public result host's `robots.txt` and selected pages, consuming egress/bandwidth and creating bounded, throttled source load. Review provider and hosting terms/costs before expanding usage. A production-configured helper smoke returned five Tavily results and one robots-allowed page fetch; no prospect was persisted and no message was sent. The authenticated staff discovery endpoint and these new local research/draft changes were not production-smoke-tested; unit tests stub external search/fetch calls.

## API surface

All routes require an authenticated PEGTech staff session; source decisions require an owner session.

- `GET /api/admin/prospecting/status`
- `POST /api/admin/prospecting/businesses/discover` for flexible-by-default search-and-inspect, with optional `source_mode="approved_only"`.
- `POST /api/admin/prospecting/research/search` for transient, non-staging company research cards.
- `GET /api/admin/prospecting/source-policies` and owner-only source-class approval/pause endpoints for the optional strict catalog.
- `GET /api/admin/prospecting/imports/template`, `POST /api/admin/prospecting/imports/preview`, and `POST /api/admin/prospecting/imports/commit` for bounded, provenance-checked CSV staging.
- `GET /api/admin/prospecting/segments` and `PUT /api/admin/prospecting/segments/{id}`
- `GET, POST /api/admin/prospecting/companies` and `PUT /api/admin/prospecting/companies/{id}/review`; company responses include the selected/recommended offer, research confidence, and cited evidence.
- `GET, POST /api/admin/prospecting/people` and `PUT /api/admin/prospecting/people/{id}/review` (legacy `/prospects` path remains available)
- `POST /api/admin/prospecting/drafts/generate` to save one approved, evidence-grounded email draft as a review-only activity; no delivery or scheduling.
- `GET, POST /api/admin/prospecting/sources`
- `POST /api/admin/prospecting/sources/{id}/approve`
- `POST /api/admin/prospecting/sources/{id}/pause`
- `POST /api/admin/prospecting/sources/{id}/reject`
- `POST /api/admin/prospecting/sources/{id}/discover`
- `GET /api/admin/prospecting/runs` and `GET /api/admin/prospecting/runs/{id}`; `POST /sources/{id}/discover` returns HTTP 202 after queueing rather than waiting for network fetches.
- `GET /api/admin/prospecting/events?entity_type=company|person&entity_id={id}` for minimized company/person record audit history.
- Legacy `GET /api/admin/prospecting/prospects` and `PUT /api/admin/prospecting/prospects/{id}/review` aliases remain for existing staff clients.
- `GET, POST /api/admin/prospecting/suppressions`

## Deployment and validation

1. Review the configured web-search provider's terms, plan, data flow, and the applicable privacy/legal controls with PEGTech's owner and DPO. This is provider/compliance review, not a per-host approval form.
2. Keep `PEGTECH_PROSPECTING_CRAWL_ENABLED=0` by default until hosting egress and crawler controls are understood and intentionally enabled. Flexible discovery does not require a concrete host or source class to be pre-approved; robots, HTTPS/public-IP safeguards, and explicit pause/reject blocks still apply. The optional catalog supports approved-only mode.
3. Have PEGTech's owner/DPO choose the record-retention period, suppression-identifier retention (finite or explicitly indefinite), and source-review evidence retention; do not copy a sample value. Configure `PEGTECH_PROSPECTING_RETENTION_DAYS` and `PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS` accordingly before production startup. Source registry and owner-review evidence are still outside the automatic purge.
4. Production baseline commit `0b55805` was verified healthy, but the current research/draft changes are local and have not been deployed. Alembic reports one local head, `8b6c71e4d2af`, and the SQLite migration tests exercise the full chain; this migration has not been applied to production. Review the diff and database backup/rollback plan, then apply through the normal release process and verify the service's migration head before enabling the workflow.
5. The worker can execute a queued run only while the global crawl switch remains enabled, the URL passes safety checks, the source is not explicitly paused/rejected, and robots.txt permits the page. Approved-only runs additionally require their source to remain owner-approved.

Local validation:

```bash
cd api
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest -q tests
.venv/bin/alembic heads
```

```bash
cd site
npm ci
npm run build
```

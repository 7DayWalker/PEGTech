# PEGTech internal public-source prospecting

This is a PEGTech-owned internal workflow. Explee was studied only as a product/workflow reference; there is **no Explee client, credential, API call, paid data provider, enrichment service, campaign import, or sending integration** in this implementation. This is not a product or service for PEGTech customers. The native workflow adopts only general process ideas—staged discovery, separate human fit/source review, suppression and an audit trail—without adopting the vendor API or its billing model.

## Reference research (not an implementation dependency)

The official Explee public pricing page, read on 2026-10-26, described its Outreach Agent at about $30 per 750 emails, marked database semantic search and custom AI enrichment as free, and listed deep research from $5 per 1,000 and emails from $10 per 1,000. Its public OpenAPI describes credit-based person search/email enrichment and a campaign-import flow where importing is free but sending is billed. The pricing page and API detail do not line up cleanly, and PEGTech account-specific pricing/entitlements were not verified. These figures are only historical reference material, not PEGTech costs, and no Explee account call or paid request was made. Sources: [Explee pricing](https://explee.com/pricing) · [public OpenAPI](https://api.explee.com/public/api/openapi.json).

The only workflow lessons carried forward are the separation of discovery, review, suppression and any later action. PEGTech's native implementation has no vendor adapter and deliberately stops before outreach.

## Current source state and source research (2026-10-26)

No source is approved, no prospect data has been imported, and no PEGTech crawler lead-discovery run has been executed. The migration seeds only campaign/ICP definitions; it does not preload sources or records. Keep the source registry empty until terms, permission, privacy and intended-use reviews are complete. A website being publicly viewable or allowing a bot in `robots.txt` does not establish permission. The manual-entry and crawl paths both require an owner-approved source citation, and the current compliance review must not be treated as a marketing authorization. Synthetic/demo examples in the UI and segment definitions are illustrative, not real collected leads.

| Candidate | Research finding | Current decision |
| --- | --- | --- |
| [SMEDAN Select](https://smedan.gov.ng/select/) | Official curated MSME showcase with filters and public company/person details. The page links to business enlistment, but the Select page did not expose a directory-use licence or scraping permission. [SMEDAN's privacy policy](https://smedan.gov.ng/privacy-policy/) describes personal-data processing for its site/services, user rights and some marketing uses; it does not establish PEGTech's right to reuse Select listings. The policy gives `info@smedan.gov.ng` as a contact for questions. | **Promising for a permission request only. Not approved.** A permission-request draft is saved at [`docs/smedan-select-permission-request-draft.md`](smedan-select-permission-request-draft.md); it has not been sent. No listing was collected into PEGTech. |
| [Lagos Chamber member directory](https://odoo.lagoschamber.com/business-directory/page/191) | Search/fetch returned member names, emails and locations across paginated pages. The directory's terms/reuse permission were not established in this review. | **Do not automate or harvest** until LCCI provides written permission and terms are reviewed. |
| [Abuja Chamber (ACCI)](https://accinigeria.com/) | Site advertises a public local-business directory plus a member-only portal. No applicable data-reuse or automated-access permission was established. | Not approved; do not automate pending terms and written authorization. |
| NEPC exporter information | Official pages describe an exporter-information database/verification service. Access and reuse terms for prospecting were not established. | Not approved; not a general SME lead source. |
| BusinessList, NigeriaBusinessWeb, MyHustle | Their reviewed terms/AUPs prohibit automated extraction or data-mining absent permission. | **Do not crawl/use without explicit written permission.** |

The [Nigeria Data Protection Act 2023](https://ndpc.gov.ng/wp-content/uploads/2024/03/Nigeria_Data_Protection_Act_2023.pdf) includes transparency, purpose, access and objection rights; it specifically gives a data subject the right to object to direct marketing. The [NDPC General Application and Implementation Directive (GAID) 2025](https://ndpc.gov.ng/wp-content/uploads/2025/07/NDP-ACT-GAID-2025-MARCH-20TH.pdf) states that consent is required for direct-marketing activity. This is a gating compliance issue, not a feature implementation or legal opinion: PEGTech must obtain its DPO/legal review of collection, lawful basis, notice/source transparency, consent, retention, recipient market and any cross-border processing before using personal data for marketing. Automatic sending remains out of scope.

## Campaign segments and record model

The system now has six editable PEGTech campaign/ICP segments: Education providers, Growing startups, SME founders, Mobile-first businesses, SMB SaaS Founders, and SMB service firms. SME founders and SMB service firms are priority 1. The pilot is Lagos, Abuja and Port Harcourt; the future market configuration includes the US, English-speaking Canada and the UK. Starter pain points are expressly hypotheses, and named companies are not seeded—examples are illustrative business archetypes, not verified market counts or leads. Confirm the ICP copy against PEGTech's current offer before qualification.

Company records are separate from decision-maker/person records. Companies have segment, industry, domain/website, geography, source links/evidence and independent human source/fit review. People link to a company where known and have their own citations and review. Manual creation and CSV import are locked unless a source is owner-approved; the API checks each submitted citation against that approved source's exact hostname. Email fields are optional and require an exact source link plus a staff attestation that the reviewed page explicitly publishes the address. Do not infer or enrich email addresses.

## Native workflow

1. Staff proposes a website origin in **Admin → Prospecting**. Creating a record makes no external request; it remains `pending`.
2. An owner records the permission basis, terms review, and privacy/policy review, with concrete evidence and confirmations. Approval, pause and rejection decisions are kept in an append-only source-review history. Rejected sources remain in the audit list; approved sources can be paused by an owner.
3. Staff can draft/edit an ICP, manually enter a company or decision-maker, or import a CSV only with citations from owner-approved sources. The template separates `company` and `person` rows. Each row must carry an approved `source_url` and source-evidence summary; email rows also require the exact same `email_source_url` and `email_publication_confirmed=true`. A person must match a company already in the database or a company row in the same file; a person's company-name text alone never creates a company. The CSV parser accepts only its documented column allow-list, caps files at 1 MB / 250 rows, previews before import, binds the preview to the exact file and staff account for 15 minutes, and rechecks approvals, suppressions and duplicates at commit. Duplicate records are skipped, invalid rows prevent commit, CSV bytes are not stored, and every newly imported record remains pending human review.
4. Only after source approval, a separate deployment switch, and an active campaign-segment selection, staff may submit one to five exact HTTPS page URLs from the approved hostname. There is no search-engine query, automatic sitemap discovery, recursive link following, or arbitrary cross-host navigation. The staff-only template endpoint is `GET /api/admin/prospecting/imports/template`; columns are `record_type, company_name, company_domain, website_url, industry, description, city, region, country_code, person_name, job_title, email, email_publication_confirmed, email_source_url, profile_url, source_url, source_evidence, segment_slug`. Required values depend on the row type; `source_url` and `source_evidence` are required on every row.
5. The API fetches that source's `robots.txt` first. A blocked, unavailable, malformed, oversized, or otherwise unsafe robots response stops the run. Page URLs disallowed by robots are recorded as not fetched. Redirects are not followed.
6. The bounded parser stages only email addresses explicitly published in HTML text, `mailto:` links, or supported schema.org Person JSON-LD. It does not guess contacts, enrich email addresses, validate deliverability, or store full page HTML. Candidate people remain `pending`; a person links only to a separately existing, matched company record. Company-name text on a contact does not create a company automatically. A staff reviewer separately verifies source, company/person fit and notes.
7. PEGTech's do-not-contact ledger is applied locally before staging and is never synced to another provider. Marking a contact opted out records an email suppression; marking a company opted out suppresses its linked people and known domain locally.

## Safety and operational limits

- `PEGTECH_PROSPECTING_CRAWL_ENABLED=0` by default. Source registry and review are database-only; page fetching returns a disabled response until the switch is deliberately set to `1` after source approval and deployment review.
- The source must be owner-approved with permission, terms, and privacy/policy evidence. Only an owner can approve, reject, or pause a source.
- HTTPS and the exact approved hostname are required. The fetcher pins a vetted public IP, rejects private/reserved DNS destinations, uses TLS hostname verification, rejects redirects, caps requests at five pages per run and HTML response size at 1 MB, and uses a five-second request timeout. No raw page bodies are persisted.
- `robots.txt` is checked for every run and its applicable rules and crawl delay are honored. If a delay exceeds the worker's supported limit, use manual review rather than weakening the limit.
- Prospecting requests do not send email, WhatsApp, Calendar invitations, or campaign messages. Those capabilities are intentionally absent from this workflow.
- Discovery is queued with HTTP 202 and processed by a database-backed background worker. Workers claim runs with a conditional status update, renew a bounded lease around network requests, fail stale runs rather than replaying partial pages, and poll run status in the staff UI. Network fetching does not run inside the request/response path; the queue is internal to the PEGTech API/database and adds no vendor or sender integration.
- A scheduled purge deletes stale people, unlinked companies, terminal-run page metadata, terminal runs and minimized record events in bounded batches. Record age is measured from the last record update; `PEGTECH_PROSPECTING_RETENTION_DAYS` must be positive in production and `0` disables record purging in local development. No period is selected in this branch—PEGTech's owner/DPO must choose it.
- Suppression identifiers are governed separately by `PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS`: a positive value expires old ledger entries after that period; `-1` explicitly retains them indefinitely; `0` is unconfigured in development. Production startup fails until the owner/DPO selects either a positive period or indefinite retention. An opted-out flag remains on a still-retained person/company record until that record is purged under its own period. Source registry and owner-review evidence are preserved by the current purge and still need a separate retention decision. These configuration guards record a technical setting; they do not approve the policy.
- A staff-only `GET /api/admin/prospecting/events?entity_type=company|person&entity_id=…` endpoint exposes minimized record history (actor, changed field names and workflow-state snapshots only; no names, emails or source text). Source permission decisions remain in their separate append-only review history.
- This code is a workflow/control surface, not legal advice; source terms, privacy law, lawful basis, direct-marketing consent, cross-border processing and the applicable privacy notice still require PEGTech's DPO/legal review.

## Costs and external calls

There are no paid prospecting APIs or per-credit data services. If fetching is enabled, each explicitly submitted run makes network requests from PEGTech's API host to the approved site's `robots.txt` and selected pages. This uses normal server egress/bandwidth and may be chargeable under PEGTech's hosting plan. It also creates load on the source website, so requests are bounded and throttled. Review the current hosting plan's network charges before enabling the switch. Public policy and candidate pages were fetched solely for this source/terms research; no PEGTech crawler run or lead-page crawl occurred.

## API surface

All routes require an authenticated PEGTech staff session; source decisions require an owner session.

- `GET /api/admin/prospecting/status`
- `GET /api/admin/prospecting/imports/template`, `POST /api/admin/prospecting/imports/preview`, and `POST /api/admin/prospecting/imports/commit` for bounded, provenance-checked CSV staging.
- `GET /api/admin/prospecting/segments` and `PUT /api/admin/prospecting/segments/{id}`
- `GET, POST /api/admin/prospecting/companies` and `PUT /api/admin/prospecting/companies/{id}/review`
- `GET, POST /api/admin/prospecting/people` and `PUT /api/admin/prospecting/people/{id}/review` (legacy `/prospects` path remains available)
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

1. Review this design and the selected source terms/policy with PEGTech's owner and appropriate compliance reviewer.
2. Keep `PEGTECH_PROSPECTING_CRAWL_ENABLED=0` until a concrete source is reviewed and approved in the admin UI. No sources are preloaded.
3. Have PEGTech's owner/DPO choose the record-retention period, suppression-identifier retention (finite or explicitly indefinite), and source-review evidence retention; do not copy a sample value. Configure `PEGTECH_PROSPECTING_RETENTION_DAYS` and `PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS` accordingly before production startup. Source registry and owner-review evidence are still outside the automatic purge.
4. Apply the Alembic migration through the normal reviewed deployment process. The migration in this branch was exercised on temporary SQLite databases only; it has **not** been applied to production.
5. Keep external page-fetch access disabled until hosting egress charges and operational controls are understood. The worker can execute a queued run only while the global crawl switch remains enabled and its source remains approved.

Local validation:

```bash
cd api
PYTHONPATH=. pytest -q tests
```

```bash
cd site
npm run build
```

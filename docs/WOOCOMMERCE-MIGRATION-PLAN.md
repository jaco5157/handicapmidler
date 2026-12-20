# WooCommerce migration plan

## Project description

Handicapmidler.dk is a Danish webshop for assistive products. The goal is to replace DanDomain with a WordPress/WooCommerce shop whose code Handicapmidler.dk owns and can move between hosting providers, without disrupting the essential shopping experience. DanDomain stays live until cutover. **MVP launch target: around 20 February 2027**, ahead of subscription renewal.

## Requirements specification

### MVP launch criteria

- **Shopping:** Customers can browse categories, select product variations, and complete the Danish cart and checkout on mobile and with a keyboard. The agreed payment, invoicing, and GLS delivery options, order emails, and refund flow work.
- **Catalogue and content:** Preserve products, variations, images, manuals, metadata, and required [CMS content](CMS-MANIFEST.md). Reconcile product counts and set redirects for non-product pages that move.
- **Existing product URLs:** Each migrated public canonical URL keeps its exact `/shop/<name>-<ID>p.html` address, including the original slug and DanDomain numeric ID, even if the product is renamed. For example, `https://www.handicapmidler.dk/shop/gepard-kulfiber-rollator-1073p.html` must serve the same product directly with HTTP 200, not redirect. Product links, canonical tags, and the sitemap use the retained URLs.
- **Order history:** Staff can look up historical orders and the customer details needed to find them. Order counts and totals reconcile. Importing history must not send customer emails or change stock.
- **Ownership and recovery:** Handicapmidler.dk controls its domain, DNS, and source repository and can deploy its own theme and plugins. Prove the shop can be restored on standard WordPress/WooCommerce hosting outside the chosen provider using an independently stored full database export, site files and media, and documented configuration and scheduled jobs.
- **Operations:** Only one checkout accepts orders at a time. Until Phase 2, staff add products manually and reconcile stock daily using the independent supplier feed. Automated inventory sync and product import are not launch requirements.

### Open decisions

- **Launch setup:** Make the DanDomain, hosting, payment, and delivery decisions in [Phase 1, step 1](#phase-1-mvp-and-cutover).
- **Customer accounts:** Decide whether to migrate logins and customer-facing order history. Staff-only lookup is the MVP baseline.
- **New product URLs:** Choose a format separately from the exact URLs retained for migrated products.

## Implementation plan

### Phase 1: MVP and cutover

1. **Decide the launch setup.**
   - **DanDomain exit:** Confirm the cancellation notice deadline, last day of service, and access to records and exports. Get the dates in writing.
   - **Hosting:** Choose a portable plan within **500-1,000 DKK/month**. Confirm who controls domain DNS and how to access it for cutover.
   - **Payments and invoicing:** Choose a gateway. Confirm which cards, MobilePay, bank transfer, and business or public-sector invoicing must work at launch. Start merchant onboarding early.
   - **Delivery:** Confirm GLS home and parcel-shop options, shipping rates, and any free-shipping threshold.
2. **Build a local proof of concept and set up private staging.** Document the local WordPress/WooCommerce setup, deploy a custom plugin, and prove that one sample product serves its exact DanDomain path directly. Leave the live shop unchanged.
3. **Configure the shop and checkout.**
   - **Store settings:** Set DKK, VAT rules, and shipping zones.
   - **Payments:** Configure the gateway, payment callbacks, and invoice workflows. Use test credentials on staging.
   - **Shipping:** Set up GLS rates, parcel-shop selection, labels, and tracking for the agreed services.
   - **Email:** Set up the sender and verify order confirmations and shipping emails.
4. **Build and test the storefront.** Style the home, category, product, cart, checkout, and service pages. Rebuild required content and add custom JavaScript only where needed. Test simple products, variations, and stock states through checkout.
5. **Build the catalogue migration script.** Import by stable source IDs. Use the `DIRECT_LINK` field in the [DanDomain export example](../reference/dandomain/product-export-all-fields-example.xml) and verify URLs against the live catalogue. Store each original path and DanDomain ID separately from the WooCommerce ID and SKU. Flag missing or conflicting mappings for review.
6. **Build the order and customer migration script.** Obtain production exports securely and keep them out of Git. Start with staff-only lookup unless customer account migration has been approved.
7. **Rehearse both imports on staging.** Run each script twice and check for duplicates. Reconcile counts and totals, verify every retained product URL, test checkout and refunds, and demonstrate an off-host restore.
8. **Cut over with owner approval.**
   - **Prepare DNS and HTTPS:** Record current DNS settings, lower the web records' TTL ahead of cutover if possible, and prepare HTTPS for both hostnames.
   - **Migrate the final changes:** Pause DanDomain checkout and catalogue edits, take a backup, import the final changes, and reconcile orders and stock.
   - **Point the domain at WooCommerce:** Update only the web DNS records for `handicapmidler.dk` and `www.handicapmidler.dk`. Leave mail records unchanged. Verify HTTPS on both and redirect the bare domain to `https://www.handicapmidler.dk`, preserving the path.
   - **Verify before opening:** Check product URLs, checkout, payment callbacks, shipping, and emails before opening checkout to customers. If rollback is needed after WooCommerce accepts orders, pause sales and reconcile orders, payments, and stock before switching back.
9. **Hand over operations.** Verify staff lookup, preserve secure exports, and assign open orders and refunds before DanDomain access ends. Assign a primary and backup person for daily stock reconciliation. Account for WooCommerce sales not yet reflected in the supplier snapshot and hold back SKUs whose availability cannot be verified.

### Phase 2: Product import and inventory automation

1. **Automate inventory sync.** Test a server-scheduled WordPress job against the independent supplier feed. Compare dry-run results with the existing [.NET job](../services/inventory-sync/README.md) and prove that rerunning a snapshot cannot put sold units back on sale. Keep the external runner as a fallback.
2. **Add the product importer to WooCommerce admin.** Preserve the review, preview, and draft workflow. Compare a native PHP implementation with using the [existing Python importer](../services/product-import/README.md) behind the admin screen, particularly for supplier downloads and media processing.

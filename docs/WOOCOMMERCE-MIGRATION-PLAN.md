# WooCommerce migration plan

**MVP launch target: around 20 February 2027.** Keep DanDomain live until cutover. The new product importer and automated inventory sync are not required for launch.

## Phase 1: MVP and cutover

1. **Confirm the DanDomain exit and choose hosting.** Get the cancellation notice deadline, service end date, and access to records in writing. Verify export access, choose [portable hosting](#hosting-portability), and start payment and shipping setup.
2. **Set up local WordPress and WooCommerce and a private staging site.** Deploy a custom plugin and prove it can serve a product at its [exact DanDomain URL](#existing-product-urls).
3. **Build the storefront.** Style the home, category, product, cart, checkout, and service pages. Rebuild the required [CMS content](CMS-MANIFEST.md) and add custom JavaScript only where needed.
4. **Test with sample products.** Cover simple products, variations, and stock states. Test payment, GLS delivery, invoicing, emails, and the shopping flow on mobile and with a keyboard.
5. **Build the catalogue migration script.** Import products, variations, images, manuals, and metadata by stable source IDs. Preserve exact product URLs and map redirects for other pages that move.
6. **Build the order and customer migration script.** Start with staff-only access to historical orders and the customer details needed to look them up. Decide separately whether to migrate customer logins and customer-facing history.
7. **Rehearse the full migration on staging.** Run both scripts twice to check for duplicates. Reconcile product and order counts and totals, verify every retained product URL, test checkout and refunds, and prove a backup can be restored outside the hosting provider.
8. **Cut over.** Pause DanDomain checkout and catalogue edits, import the final changes, reconcile orders and stock, and switch web DNS without changing mail. Verify the live checkout before opening it to customers. If WooCommerce has already accepted orders and a rollback is needed, pause sales and reconcile orders, payments, and stock before switching back.
9. **Hand over operations.** Verify staff can look up old orders, preserve secure exports, and assign any open orders and refunds before DanDomain access ends. Until Phase 2, maintain products manually and assign a primary and backup person to reconcile stock daily. Account for WooCommerce sales not yet reflected in the supplier snapshot and hold back SKUs whose availability cannot be verified.

### Hosting portability

- Managed hosting is acceptable if Handicapmidler.dk can deploy its own plugins and theme, keep the source in its own Git repository, and retain control of domain and DNS.
- Before launch, prove the shop can be restored on standard WordPress/WooCommerce hosting outside the chosen provider using an independently stored full database export, site files and media, and documented configuration and scheduled jobs.

### Existing product URLs

- Every migrated product with a public canonical URL must keep that exact URL: `/shop/<name>-<ID>p.html`, including the original slug and DanDomain numeric ID. For example, `https://www.handicapmidler.dk/shop/gepard-kulfiber-rollator-1073p.html` must serve the same product directly with HTTP 200, not redirect to a new permalink.
- Capture the original paths from the DanDomain `DIRECT_LINK` export field and verify them against the live catalogue. Store the path and DanDomain ID separately from the WooCommerce ID and SKU. Do not regenerate the slug when a product is renamed.
- Before cutover, verify that every retained path resolves to the intended product and that product links, canonical tags, and the sitemap use the retained URLs. Flag missing or conflicting mappings for review. The URL policy for new WooCommerce products is a separate decision.

## Phase 2: Product import and inventory automation

1. **Automate inventory sync.** Test a server-scheduled WordPress job against the independent supplier feed. Compare dry-run results with the existing .NET job and prove that rerunning a snapshot cannot put sold units back on sale. Keep the external runner as a fallback.
2. **Add the product importer to WooCommerce admin.** Preserve the review, preview, and draft workflow. Compare a native PHP implementation with using the existing Python code behind the admin screen, particularly for supplier downloads and media processing.

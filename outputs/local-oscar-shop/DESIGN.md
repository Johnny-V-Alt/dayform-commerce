# DAYFORM storefront design specification

Status: temporary demo identity, 2026-11-23. DAYFORM, the collection imagery and brand copy are illustrative, pending the real brand and product category. This is a local preview with CNY catalogue prices and test orders only.

## Reference and authorship

Reference repository: xjli360/awesome-design-md-ecommerce at `e4dc419594fae8b1f5f678e0dc5e335e71b8e3bb`.

- Our Place `MEASURED.md`: inspiration for clear category navigation, an editorial first section, separate primary/secondary actions, 16px body text and 48px candidate buttons with 4px corners.
- Caraway `MEASURED.md`: inspiration for mobile browsing and prominent full-width actions. Its historic DESIGN.md is not used as authoritative typography or color evidence.
- This project's colors, exact grid, breakpoints, typography pair, copy, wordmark and layout are our own proposed implementation. They are not a reconstruction or an official design system for either reference brand. No third-party product photographs, licensed fonts or logos were copied.

## Color tokens

| Token | Value | Use |
|---|---|---|
| paper | `#fbfcf8` | Page background |
| ink | `#23362d` | Main text |
| green | `#244d3b` | Primary actions, story panel, announcement |
| green-dark | `#173729` | Hover action |
| orange | `#b74327` | Brand symbol, focus ring, hover link |
| clay | `#e8ad8b` | Editorial accent |
| muted | `#59675f` | Secondary text |
| line | `#d7ddd5` | Separators |
| soft | `#eff1e9` | Secondary surfaces |

## Typography and spacing

Use local system Arial/Helvetica sans-serif for body and navigation; Georgia/Times New Roman for editorial headings. No external font request or font license assumption.

- Body: 16px, line-height 1.6; supporting product text 14–16px.
- Desktop hero: fluid 44–70px serif, line-height 1.06; mobile hero 49px with responsive checks.
- Buttons/navigation: 14px; labels/metadata: 12px, with smaller purely decorative text only where appropriate.
- Main action minimum height: 48px; compact product-card action: 44px.
- Section width: 1328px including padding; outer hero width 1440px.
- Desktop section padding: 78px vertical, 36px horizontal. Mobile: 48px / 20px.
- Four-column featured grid on desktop, two columns on tablet/mobile. Two-column hero becomes stacked below 560px. Main navigation collapses at 860px.
- Primary button radius: 4px. Rectangular editorial images, without card shadows.

## Components and behavior

- Header: actual shop, search, account and basket destinations. Mobile disclosure is nonmodal, works with a keyboard, closes with Escape and restores focus to its trigger. Navigation stays available when JavaScript is absent.
- Product cards: actual Product title, thumbnail, price/currency and stock strategy. Parent/option products lead to their detail page. Simple buyable products retain Oscar's CSRF-protected basket form.
- Homepage: four public browsable products ordered by priority and ID; nothing marked as a bestseller without supporting sales data. Empty public catalogues have a usable empty state.
- Information pages: About, FAQ and Store information. Test status and missing real delivery/contact commitments are explicit.
- Theme is loaded by the storefront layout only. The management dashboard retains its own styling. Checkout keeps Oscar's default flow and its own simplified header.
- Storefront defaults to English if no explicit language cookie exists; explicit language choices are respected. Dashboard language negotiation is unchanged.
- Actual catalogue currency stays CNY. No display-only USD conversion or invented shipping promises.

## Asset

File: `static/store/images/everyday-still-life.png`.

Generated with the built-in image_gen tool. This is an illustrative scene, not proof of the exact products sold. The original generated file is preserved outside the project; a copy is included with the website.

Final generation prompt:

> Use case: photorealistic-natural. Asset type: website hero for an illustrative everyday-goods demo store. Create a premium editorial still-life photograph, landscape 3:2. A tactile navy clothbound notebook with unmarked cover, a simple deep forest-green ceramic coffee mug, and a softly folded natural cotton tote bag on a terracotta-orange tabletop, with a small branch of olive foliage. Architectural studio setting, warm sunlight from upper left, distinct soft-edged shadows, off-white wall, elevated but approachable independent lifestyle brand aesthetic. Art directed balanced arrangement, objects large and clear, a little natural asymmetry and negative space, detailed believable materials, subtle film texture, quiet photographic realism. No text, no letters, no logos, no watermark, no human hands, no branded objects. This is illustrative collection imagery, not a specific real product advertisement.

## Verification

Verify 1440×1000, 768×1024 and 390×844, plus small-width layout constraints. Check image loading, horizontal overflow, keyboard focus and menu behavior. Confirm live product changes, public visibility and escaping, POST/CSRF protection, search, basket update/removal and a complete test checkout. Screenshots are evidence of layout, not substitutes for transaction tests.

Completed results and explicit limits are recorded in [STOREFRONT_ACCEPTANCE.md](STOREFRONT_ACCEPTANCE.md). The actual order created through the browser is 100003 (two mugs, CNY 118), and its data was preserved through an actual server stop/start.

## Product-detail extension

The product page now uses a 1.15:1 gallery/purchase grid (two equal columns below 1050px), stacking below 760px. Product title is 34–48px, mobile 38px; body 16–17px, form and accordion labels 14–16px, secondary metadata 13px, buy button 52px high. Thumbnail targets are 76px. The gallery uses native links as its fallback and a native modal dialog for enlargement; product specifications use native disclosure elements.

Our Place's product information hierarchy and Bellroy's historical gallery/accordion descriptions informed the structure; they are design inspiration rather than verified full product-page measurements. Details, exact image generation prompt, saved asset paths, verification and limitations are recorded in [PRODUCT_DETAIL_ACCEPTANCE.md](PRODUCT_DETAIL_ACCEPTANCE.md).

## Colour variant extension

Colour options pair a 22px swatch with a 14px text label, actual price, a 2px selected border and an explicit unavailable label. Options are links to server-rendered child pages and are at least 92px high in tested viewports. Sold-out choices remain viewable with disabled purchase controls. All sale prices, SKU identity and availability come from Oscar records, not the swatch colour. Bellroy's historical selected-ring and swatch descriptions and Our Place's named-colour approach provided inspiration; exact sizing and layout are our own. Evidence, generated colour-image prompts and saved paths are in [VARIANTS_ACCEPTANCE.md](VARIANTS_ACCEPTANCE.md).

## Catalogue extension

The catalogue uses a 230px desktop filter sidebar, a four-column product grid above 1100px and a two-column grid below it. At 860px the sidebar becomes a native disclosure, closed initially on mobile and opened for validation errors. Category links and checkbox rows have 44px minimum targets; body is 16px, regular labels 14px and secondary metadata 13px. The main heading is 38–58px, 40px on small screens. Pagination and filtering use normal GET links/forms and remain available without JavaScript.

Caraway's measured initial-state type and mobile browsing reference informed the direction, while the exact sidebar, filters, states and query behavior are our own. Oscar's commerce modules and Django's forms/paginator are reused directly; the design-reference repository does not supply a commerce filtering implementation. Details and evidence are in [CATALOGUE_ACCEPTANCE.md](CATALOGUE_ACCEPTANCE.md).

## Basket extension

The basket uses image/title/options/SKU/stock and unit-price/subtotal groups for each saved line, with a sticky 340px summary on desktop and a stacked summary below 860px. Quantity controls are 48px high with 44px minus/plus targets. Pending edits are explicit; totals always represent saved server data. Validation errors focus an error summary and retain editable input; request failures offer retry and refresh without discarding the draft. Checkout submits the same quantity form before navigation, including without JavaScript.

Caraway's historical `DESIGN.md` quantity-stepper description and Bellroy's historical cart component descriptions informed the design direction. Those documents are inspiration, not verified cart measurements or reusable commerce code. Exact layout, responsive rules, states and recovery logic are implemented here. Oscar's BasketView, line forms/formsets, offer applicator and basket totals template provide the actual commerce logic. See [CART_ACCEPTANCE.md](CART_ACCEPTANCE.md) for reuse details and live verification.

## Checkout extension

Checkout continues the existing green/paper/serif direction. A simplified header and address/delivery/review progress guide the task. The 1256px shell uses a 360px sticky order summary on desktop and stacks below 800px. Fields are 48px high, primary actions at least 52px, with a single-column form on narrow screens. Destination rules are server-driven; country changes preserve the draft through an ordinary POST refresh. Forms, recovery links and submission work through native HTTP.

The cart now identifies its amount as a goods subtotal before destination tax. The complete quote appears after a validated address and delivery choice. Each checkout step identifies test rates, and the review pairs item/SKU/quantity details with delivery, tax and the complete total. A changed quote requires confirmation again. The actual implementation reuses Oscar and google-i18n-address; source attribution is in THIRD_PARTY_NOTICES.md. Evidence and limits are in CHECKOUT_ACCEPTANCE.md.

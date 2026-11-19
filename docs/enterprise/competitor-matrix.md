# Competitor capability and workflow matrix

Official public product, support and pricing pages reviewed November 18, 2026.
Ten product offerings from nine vendor families were considered, counting
xtraCHEF separately from Toast. This is a public workflow review. Authenticated
trials, vendor contracts, internal implementations and independent savings or
forecast-accuracy validation were outside scope.

P0 means safe product prerequisites, P1 commercial MVP, P2 differentiation,
P3 enterprise scale. Build/buy/integrate/ignore are product decisions proposed for
RestroPilot, rather than statements about competitors' internal architecture.

| Competitor | Feature | Customer problem | How it is presented | RestroPilot current state | Opportunity | Priority | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Toast | POS-connected inventory and reporting | Sales and kitchen costs disconnected | Products/modules connect POS activity with back-office operations | Operational reads and Square preview branch | Integrate POS facts with explicit reconciliation | P1 | INTEGRATE |
| xtraCHEF by Toast | Invoice capture, recipe and food costs | Manual invoice entry and fluctuating ingredient costs | Cost-management workflow from invoices through recipes | Ingredient unit cost exists; invoice ingestion absent | Preserve cost provenance before profitability reporting | P2 | BUY/INTEGRATE later |
| Restaurant365 | Accounting, inventory, purchasing and multi-unit controls | Fragmented books and location management | Broad suite with guided setup/training | No accounting, supplier or organization product | Connect existing systems and reduce setup for a smaller initial persona | P1 | INTEGRATE; IGNORE payroll/accounting build |
| MarginEdge | Invoice-to-food-cost and mobile counts | Time spent typing invoices and comparing costs | Document capture plus recurring operational reports | Stock ledger and read UI; no invoices/mobile counts workflow | Fast reliable counts, reconciliation and source freshness | P1/P2 | BUILD core stock UX; BUY ingestion later |
| MarketMan | Inventory, purchasing, vendors and recipe costing | Overstock and purchasing complexity | Connected inventory and procurement product, mobile approval | Internal receipts/waste; supplier/PO workflow absent | Explain stock risk before expanding procurement | P1/P2 | BUILD decision layer; INTEGRATE vendor workflows |
| 7shifts | Scheduling, labor and team communication | Labor planning and employee coordination | Workforce-focused mobile and manager workflows | No workforce model or payroll | Consider labor context only when demand planning is validated | P3 | INTEGRATE later; IGNORE scheduling build |
| Square for Restaurants | POS, reports, ecosystem inventory | Operate service and connect transaction data | Restaurant plans and specialist ecosystem partners | Read-only Sandbox preview on feature branch | First bounded connector with mapping and sync health | P1 | INTEGRATE |
| Lightspeed Restaurant | Multi-site POS, inventory and stock transfers | Inconsistent operations across locations | Location-aware operations, reports and stock workflows | One restaurant per user; no transfers | Explicit organization/location model before consolidation | P2/P3 | INTEGRATE |
| TouchBistro | POS and inventory/profit add-ons | Restaurant service and stock administration | Restaurant-specific suite with mobile inventory offering | Local UI with selected real reads and demo analytics | Clear data availability and narrowly complete manager flows | P1 | INTEGRATE selectively |
| Tenzo | Connected reporting and demand forecasting | Managers struggle to turn multiple feeds into preparation decisions | Forecasts with manager review and connected data sources | Historical recorded-quantity experiment | Transparent forecast coverage and actionable evidence | P2 | BUILD bounded validated inference; INTEGRATE sources |

Official sources for these capability rows follow. They establish advertised
capabilities, rather than comparative product quality or proof of market gaps.

- [Toast inventory](https://pos.toasttab.com/products/inventory-management) and [xtraCHEF](https://pos.toasttab.com/products/xtrachef).
- [Restaurant365 inventory](https://www.restaurant365.com/inventory/inventory-management/) and [onboarding](https://docs.restaurant365.com/docs/what-does-the-onboarding-process-look-like).
- [MarginEdge workflow](https://www.marginedge.com/how-it-works) and [mobile recipes](https://help.marginedge.com/hc/en-us/articles/50888643110803-Making-the-Most-of-your-me-Recipes).
- [MarketMan plans and capabilities](https://www.marketman.com/pricing-for-restaurant-inventory-management-system).
- [7shifts overview](https://kb.7shifts.com/hc/en-us/articles/53059862558099-What-is-7shifts) and [location billing](https://kb.7shifts.com/hc/en-us/articles/49200619105171-7shifts-Billing).
- [Square restaurant product](https://squareup.com/us/en/point-of-sale/restaurants).
- [Lightspeed multi-location](https://www.lightspeedhq.com/pos/restaurant/multilocation-restaurant-pos-2/) and [stock transfers](https://o-series-support.lightspeedhq.com/hc/en-us/articles/31329420241307-Setting-up-stock-transfers).
- [TouchBistro inventory](https://www.touchbistro.com/inventory-management/).
- [Tenzo forecasting](https://www.gotenzo.com/forecast-demand/) and [forecast workflow support](https://support.gotenzo.com/docs/forecasting-your-future-sales/).

## Packaging and price observations

Prices are point-in-time USD public-page observations, not quotes. Geography,
locations, term, onboarding, add-ons, integrations, hardware and processing fees
can alter total cost. Recheck before a purchasing or pricing decision.

| Vendor | Observed commercial structure | Limits of evidence |
| --- | --- | --- |
| Toast/xtraCHEF | POS plans, configuration and cost-management modules/add-ons | Standalone comparable xtraCHEF total not established |
| Restaurant365 | Plan comparison and custom sales configuration | Actual customer total needs quote |
| MarginEdge | Public $11/day flat package | Third-party POS integration fees can be additional |
| MarketMan | Public Starter $249/month, Growth $299/month, Enterprise from $449 | Location/billing assumptions need confirmation |
| 7shifts | Plans and location-based billing | Dependable current plan amounts not extracted |
| Square | Public restaurant plans plus services/hardware/payment economics | Not directly comparable to an intelligence-only subscription |
| Lightspeed | Region/series-dependent plans and add-ons | Compare the exact region and product generation |
| TouchBistro | POS starting at $69/month, inventory/add-ons extra | Starting POS price is not a full operational package |
| Tenzo | Demo/contact-sales path | Public fixed price not established |

[Toast pricing](https://pos.toasttab.com/pricing) ·
[Restaurant365 pricing](https://www.restaurant365.com/pricing/) ·
[MarginEdge pricing](https://www.marginedge.com/pricing/) ·
[MarketMan pricing](https://www.marketman.com/pricing-for-restaurant-inventory-management-system) ·
[7shifts pricing](https://www.7shifts.com/pricing/) ·
[Square pricing](https://squareup.com/us/en/point-of-sale/restaurants/pricing) ·
[Lightspeed pricing](https://www.lightspeedhq.com/pos/restaurant/pricing/) ·
[TouchBistro pricing](https://www.touchbistro.com/pricing/) ·
[Tenzo](https://www.gotenzo.com/)

## UX and administration implications

| Expectation | Evidence pattern in reviewed vendors | RestroPilot action |
| --- | --- | --- |
| Guided onboarding | R365 training/setup; POS connection and product modules | Verified source checklist, mapping and first useful report |
| Inventory and food costs | Invoice/recipe/stock workflows across Toast, MarketMan, MarginEdge | Keep units, costs, receipts and forecast semantics explicit |
| Multi-location and roles | R365 and Lightspeed multi-unit controls; workforce roles in 7shifts | Validate organization/location permission model before switcher |
| Responsive work | MarginEdge, MarketMan, 7shifts and TouchBistro mobile workflows | Test counts/report tasks at tablet width and with keyboard |
| Explainable recommendations | Tenzo forecast review and connected reports | Cite inputs, history cutoff, uncertainty and manager action |
| Support | Public support portals and guided onboarding | Setup diagnostics, correlation IDs, support owner and bounded permissions |
| AI/admin detail | Public AI claims and enterprise packaging vary | Detailed permissions, SLAs, accessibility and AI isolation remain unverified without a trial/contract |

The opportunity is a hypothesis about usability, evidence and setup cost.
Forecasts, stock insight and AI already exist in the market. Customer interviews
must establish whether RestroPilot is meaningfully better for its chosen segment.

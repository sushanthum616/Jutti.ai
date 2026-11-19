# Research and standards review

Primary publisher, author and standards sources reviewed November 18, 2026.
The reviews below summarize applicable findings. Restaurant case-study results
are context-specific. No accuracy, waste reduction or profitability improvement
is transferred to RestroPilot without its own measurement.

## Forecasting and operational value

| Source | Finding relevant to the product | Decision and measurable check |
| --- | --- | --- |
| Hyndman and Athanasopoulos, Forecasting Principles and Practice, forecaster's toolbox | Evaluate predictions on future observations and use time-ordered origins; training fit cannot estimate future quality | Use chronological selection/holdout plus rolling-origin checks; report MAE, a scaled or weighted measure, eligible coverage and baseline |
| Same authors, practical forecasting issues | Low counts and intermittent demand need appropriate methods and uncertainty treatment | Compare simple seasonal/trailing baselines before adding complexity; known zero and unknown day remain separate |
| Development of an AI-based restaurant menu demand prediction model utilizing sales and meteorological data, primary full text | Menu forecasting can use sales and contextual covariates in a restaurant-specific study | Evaluate weather only when timely data is permitted and adds held-out benefit; no promised accuracy uplift |
| Machine learning models for short-term demand forecasting in food catering services, Journal of Cleaner Production | Catering demand prediction is a plausible food-waste planning input | Pilot actual over-preparation/waste and shortages alongside error; source scope differs from every restaurant |
| Machine-learning-based demand forecasting against food waste, Journal of Industrial Ecology | Bakery case study evaluates environmental consequences as well as forecasting | Measure operational outcomes and compute cost; forecasts alone do not prove avoided waste |
| Sculley et al., Hidden Technical Debt in Machine Learning Systems, NeurIPS 2015 | Data dependencies and system integration create ongoing ML maintenance costs | Version source/model/feature meaning, define consumers and monitor freshness and eligibility |

[Forecast evaluation](https://otexts.com/fpp3/toolbox.html) ·
[Practical forecasting](https://otexts.com/fpp3/practical.html) ·
[Restaurant menu study](https://pmc.ncbi.nlm.nih.gov/articles/PMC12528577/) ·
[Catering study](https://www.sciencedirect.com/science/article/pii/S0959652623044232) ·
[Bakery case study](https://onlinelibrary.wiley.com/doi/full/10.1111/jiec.13528) ·
[ML technical debt](https://research.google/pubs/hidden-technical-debt-in-machine-learning-systems/)

For the catering and bakery papers, the accessible publisher summaries were used.
Full methods and supplemental data were not independently reproduced. They
motivate pilot questions, rather than model selection or savings estimates.

## Grounded AI and evaluation

Lewis et al., Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks
(NeurIPS 2020), demonstrates retrieval combined with generation on benchmark
knowledge tasks. For RestroPilot this motivates retaining inspectable source
material. It does not establish restaurant permissions or guarantee truthful
answers. Evaluate citation correctness, supported facts and refusal separately.
[Paper](https://arxiv.org/abs/2005.11401)

Liu et al., Lost in the Middle (TACL 2024), finds sensitivity to where relevant
facts occur in long contexts. Use bounded relevant passages, adversarial distractors
and retrieval evaluation rather than assuming a larger prompt fixes quality.
Test incorrect/foreign policy documents and stale facts in the restaurant setting.
[Paper](https://aclanthology.org/2024.tacl-1.9/)

The agent product gate should check authorized tool selection, numeric fidelity,
evidence destination, unsupported/refused answers, prompt injection and concurrent
tenant requests. Record prompt/model/tool versions, source time and cost/latency.
Use human review of a fixed representative question set, with automated checks
where answers have deterministic truth.

## Standards and industry guidance

| Reference | Verified version or scope | Product application |
| --- | --- | --- |
| OWASP ASVS | 5.0.0 stable | Trace controls to concrete tests; proposed Level 2 target |
| OWASP Top 10 | 2025 edition | Risk prioritization alongside detailed verification |
| NIST SSDF | 1.1 final; 1.2 draft listed separately | Secure development and supplier/release process |
| OAuth security BCP | RFC 9700, January 2025 | Review authorization-code/PKCE, redirect and token lifecycle |
| W3C WCAG | 2.2 Recommendation | Keyboard, focus, authentication, contrast and responsive usability |
| PostgreSQL | Version 16 row-security and transaction documentation | Pool/role/isolation-aware defense in depth and migration design |
| AWS SaaS isolation paper | Isolation strategies, no universal deployment choice | Distinguish identity from tenant isolation |
| OpenTelemetry | Current concepts and API/SDK model | Minimal redacted correlation before large telemetry platform |
| SLSA | 1.2 approved specification retrieved | Incremental source/build provenance design, no achieved level claimed |
| GitHub Actions secure use | Current official reference | Least privilege, untrusted-input controls, action pinning and protected deployment |

[ASVS](https://asvs.owasp.org/) ·
[Top 10](https://top10.owasp.org/2025/) ·
[NIST SSDF](https://csrc.nist.gov/Projects/ssdf/publications) ·
[OAuth RFC](https://www.rfc-editor.org/rfc/rfc9700) ·
[WCAG](https://www.w3.org/TR/WCAG22/) ·
[PostgreSQL RLS](https://www.postgresql.org/docs/16/ddl-rowsecurity.html) ·
[AWS isolation](https://docs.aws.amazon.com/whitepapers/latest/saas-tenant-isolation-strategies/saas-tenant-isolation-strategies.html) ·
[OpenTelemetry](https://opentelemetry.io/docs/concepts/observability-primer/) ·
[SLSA](https://slsa.dev/spec/v1.2/) ·
[GitHub secure use](https://docs.github.com/en/actions/reference/security/secure-use)

## Consequences for the existing ML product

The current takeaway model predicts recorded item quantities on observed historical
days, with unknown completeness/completed-sale semantics and source timezone.
It is not eligible for present-day sales inference on Harbor Kitchen. A model
validated on one source cannot be relabeled as a different restaurant's model.

The user selected both controlled test-history and real-sales forecasting tracks.
For each, agree target, source location/item mapping, history cutoff, day availability,
units, timezone, baseline, eligibility and model generation. Controlled demo data
must remain explicitly labeled. Real customer training needs permission.
[Current ML handoff](../ml-takeaway-backend-handoff.md)

## Research stop rule and remaining validation

Across the reviewed product/repository categories, the recurring needs were trusted
identity/scope, reliable data contracts, simple modular services, durable effects,
recovery and observable failures. More interchangeable frameworks would add less
value than validating these controls and customer needs.

Customer interviews, actual POS commercial/API terms, data quality, load profiles
and operational cost remain open. These require a pilot and explicit operational
inputs; more papers cannot settle them.

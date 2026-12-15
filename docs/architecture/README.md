# bc1q21 Retail architecture and documentation index

This index describes the accepted Retail baseline after PR #91, not a fresh audit
of installed production configuration. See the [current status and qualifications](../housekeeping/RETAIL_STATUS_AND_QUALIFICATIONS.md).

## Application and data flow

| Component | Role | Source |
| --- | --- | --- |
| Website | Public information, creator entry and optional contact form | [Website](../../Website/index.html) |
| Frontend | Browser planning, wallet/transaction processing and signing | [Creator](../../Frontend/index.html), [beneficiary](../../Frontend/gift/index.html) |
| Offline | Separate local key/transaction/recovery tools | [Offline entry](../../Offline/index.html) |
| Backend | Bitcoin queries/submission, fee/pricing information, PDF/contact/security-report endpoints | [FastAPI source](../../Backend/main.py) |
| Infrastructure | Privileged deployment and server configuration references | [Infrastructure guide](../../infrastructure/README.md) |

Retail uses browser/offline cryptographic processing together with hosted backend
services; it is not the same public-service-only architecture as Professional.
Never infer that offline tools may be run safely with secrets on an untrusted or
network-connected computer. This index changes no handling or validation behavior.

## Deployment and recovery of service

- [Deployment and rollback reference](../../infrastructure/README.md).
- [Exact-SHA deployment helper](../../infrastructure/deployment/bc1q21-deploy.sh).
- [Production workflow](../../.github/workflows/deploy.yml).
- [nginx reference and installation boundaries](../../infrastructure/nginx/README.md).
- [Backend service reference](../../infrastructure/systemd/bc1q21.service).

Retail serves static content through paths linked to its in-place checkout. It does
not use Professional's immutable release-directory/55-file deployment system. Static
changes become visible at checkout reset; rollback and shared dependency restoration
have the limitations described in the infrastructure guide. No command in a document
is authorization to deploy, restart a service or change production configuration.

## Tests and qualification records

- [Recipient claimed-status regressions](../../tests/recipient-claimed-status.test.cjs).
- [Public-preview status regressions](../../tests/recipient-public-preview-status.test.cjs).
- [Backend input-validation regressions](../../Backend/test_a5_input_validation.py).
- [Recipient CI workflow](../../.github/workflows/recipient-status-tests.yml): SRI,
  syntax and Node checks, plus a fixed public transaction lookup. That live lookup
  is distinct from mocked regression cases and is not a Bitcoin transaction operation.

This is an index of existing coverage, not a claim of a fresh passing full suite,
physical-device acceptance or a complete security audit. Stage 3C performs static
proposal verification only. Retained R1-01 browser/production and owner iPhone visual
receipts remain evidence within their original scope; Android and separate physical
click-through acceptance were not explicitly reported. Earlier fallback-font and
Webflow CSP qualifications remain visible in the status register.

The root [independent review statement](../../README.md#independent-security-review)
distinguishes the original external scanning engagement from later internal remediation.
Raw engineering evidence and owner receipts remain in retained development evidence
collections, not newly published here. The exact Step 174 report is not available in
the targeted retained paths; its findings are not silently declared resolved.

## Historical architecture

The [September 2, 2026 architecture overview](bc1q21-20260902_%28ChatGPT%29%20Server_Architecture_Deployment_Overview.docx)
is preserved as a historical document. Its date and scope must be considered before
using any deployment or server instructions. The source references and qualified
current status above take precedence for this proposal; neither proves that every
installed production file currently matches a repository reference.

Historical Professional work in the retained branches preserves engineering records,
including material not imported wholesale into the dedicated Professional repository.
See [intentional branch retention](../housekeeping/RETAIL_STATUS_AND_QUALIFICATIONS.md#intentional-branch-retention).
No historical document, licence, legal text, evidence collection or branch is removed
or rewritten by this index.

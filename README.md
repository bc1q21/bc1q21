# bc1q21

Smart Contract Giving, powered by bc1q21.com 

A Bitcoin-native gifting platform that enables users to create non-custodial time-locked Bitcoin gifts.

---

## What is this?

bc1q21 is a simple tool that allows anyone to lock Bitcoin into the future using Bitcoin’s built-in time-lock functionality.

Once a gift is created, the Bitcoin is secured and enforced by the Bitcoin network itself — not by this website, not by any company, and not by any third party.

---

## Processing and privacy boundaries

Gift planning, key derivation, transaction construction and signing are performed
in the browser. The intended architecture
is non-custodial: the service does not hold the customer's signing keys or take
control of the gift. Keep recovery material private and follow the appropriate
gift creation and recovery instructions; non-custodial does not mean risk-free.

The hosted application also uses a bc1q21 backend for public Bitcoin queries,
fee estimates, transaction submission and pricing. The backend communicates with
its Bitcoin node and external information services. Requested public addresses,
transaction identifiers, submitted transaction bytes and ordinary network metadata
can therefore be visible to the service and relevant upstream providers. Browser
checks and provider observations are not a guarantee of independent full-node verification.

Optional website contact forms send the information the customer chooses to provide
to the backend for email delivery. Security-policy reports can also reach the backend.
Do not submit recovery words, private keys or other secrets through contact forms.
This repository introduction does not replace the website's legal/privacy documents
or establish a new audit of logging, retention or third-party practices.

Bitcoin's consensus rules enforce funded time-lock scripts and valid spending
conditions. Website availability and backend observations do not replace those rules,
but service availability, correct software and preservation of recovery material
remain important to the customer experience.

## Core Principles

- Non-custodial Bitcoin gifting with customer-controlled signing keys.
- Bitcoin Layer-1; no altcoins or sidechains in the intended gifting architecture.
- Minimize disclosure and explain the roles of hosted and external services.
- Open-source reviewability, with explicit security and qualification limits.
- User responsibility and recovery-material sovereignty.

## Repository and documentation

- [Current architecture and documentation index](docs/architecture/README.md).
- [Production infrastructure reference](infrastructure/README.md).
- [Current housekeeping status and unresolved qualifications](docs/housekeeping/RETAIL_STATUS_AND_QUALIFICATIONS.md).
- [Creator application source](Frontend/index.html),
  [beneficiary application source](Frontend/gift/index.html).

The former standalone local Retail utility has been retired. Existing gift
recovery remains documented on the [independent recovery page](Website/claim-without-bc1q21.html).

Retail is the existing public product. The separate Professional product's launch,
branding and password-protection decisions remain separately controlled. Historical
Professional branches in this repository are intentionally retained records, not
Retail production entry points.

---

## Open Source

This project is open source. Anyone is free to review, use, or build upon this code in accordance with the Apache 2.0 license.

---

## Independent Security Review

bc1q21 engaged **sovtech.pro (Sovereign Technology S.A.S. de C.V.)** to perform independent security scanning and reporting on the project.

The findings from this review were used to inform a comprehensive internal remediation and hardening process across the application, backend, offline tools, deployment process, and server configuration.

sovtech.pro's engagement was limited to the security scanning and reporting phase. The subsequent remediation work was performed internally and has not been reviewed or verified by sovtech.pro.

Accordingly, this acknowledgement of past security review services does not constitute an endorsement, certification, or verification of the current security posture of bc1q21 by sovtech.pro.

---

## Credits

Project created and directed by Dale Wells

Software architecture and development by Edgar Borja

bc1q21 was built through close collaboration between product direction, Bitcoin time-lock concepts, and technical implementation.

Project: https://www.bc1q21.com

---

## Disclaimer

This software is provided “as is”, without warranty of any kind.

Users are fully responsible for understanding how Bitcoin transactions, private keys, and seed phrases work before using this tool.

Loss of access to private keys or misuse of this software may result in permanent loss of funds.

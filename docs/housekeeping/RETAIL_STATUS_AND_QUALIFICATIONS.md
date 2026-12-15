# Retail status and qualification disposition

Snapshot for the Stage 3C housekeeping proposal. This document records scope and
owner decisions; it does not remediate the listed security/operational items or grant
public-launch clearance to Professional.

## Approved operating baseline

| Item | Recorded identity |
| --- | --- |
| Retail main | `639971aa9ae3f4a3b4311bf7249f10cd98ada338` |
| Tree | `5f59e7a862326883b05ee9a2e9d4b4d0488c1ca8` |
| Tracked baseline | 138 paths |
| Successful protected deployment | `49028366524` |
| Deployment record | `8502339529` |

PR #91's additional home-page button was deployed and directly verified, with owner
live iPhone visual acceptance. Preserve that evidence and its scope. The proposal
changes no Website, Frontend, Offline or Backend file and supplies no new Bitcoin,
hardware or full regression qualification.

The two authorized Stage 3B cleanup batches removed eleven and six remote branches
respectively, with exact leases and atomic pushes. Six remote branches remain at this
snapshot: main, the three intentional retention branches below and the two merged
recipient-fix branches awaiting separate final deletion authorization.

## Intentional branch retention

| Branch | Preserved tip | Purpose |
| --- | --- | --- |
| professional/customer-plan-funding-guardrails | `baab6586452573b45b43e5b34439ebb83a501684` | Historical Professional development/evidence anchor; contains earlier prototype and recipient-preview histories |
| professional/wallet-qr-funding-integration | `ae6879cb381b57b534ad98135309a2d44b259982` | Distinct historical public-wallet QR integration and session records |
| security/enforce-sri-before-deploy-20261024 | `c40e46c57f355928d09c8de07f4faedfa117f61a` | Outstanding broad pre-deployment SRI checker proposal, not incorporated into main |

The first two retain historical records not imported wholesale into the dedicated
Professional source; 29 identified record paths remain covered across the anchors.
The third preserves unmerged security development. Retention is intentional, not an
incomplete deletion task. It does not authorize running old workflows or redeploying
prototype code. Preserve local references, workspaces and original evidence as well.

The Stage 3C workflow proposal removes only obsolete push filters naming
`fix/recipient-spent-status-verification` and `fix/recipient-status-outspends-20261101`.
PR-to-main CI and all job assertions remain. That retires branch-specific push checks;
it is not a claim that no trigger was removed. No active development/run dependency was
found for those merged branches. Branches themselves remain until separate authorization.

## Outstanding findings and dispositions

| ID | Item | Disposition and qualification |
| --- | --- | --- |
| S01 | Manual deployment defense in depth | Existing main-only, owner-reviewed environment remains essential; job-level main condition is not implemented. Separate improvement; no current bypass demonstrated. |
| S02 | Comprehensive pre-deployment SRI | Broad checker/workflow/deploy gate remains unmerged. Narrow recipient-script CI and browser SRI are different protections. Preserve proposal; separately review/qualify before adoption. |
| S03 | Classic branch protection visibility | API returns HTTP 403. Accessible ruleset/environment evidence does not establish every classic rule. Do not infer absent protection or silently declare complete verification. |
| S04 | In-place deployment/rollback | Static checkout reset is not atomic; shared virtual-environment restoration is best-effort and rollback attempts may fail. No new rollback failure demonstrated. Preserve documented limits and owner-controlled verification. |
| S05 | Earlier font/CSP evidence | R1-01 simulated rendering used fallback fonts; an inherited Webflow embedded-font CSP warning remained. No new hosted font or comprehensive enforcement qualification is implied. |
| S06 | Privacy description | README now distinguishes browser/offline processing from hosted queries, transaction submission, pricing, contact email and security reports. This is not legal-policy revision or a new logging/retention audit. |
| S07 | Unlocated Step 174 report | Exact earlier report was not located in targeted retained paths. No earlier finding is closed on that basis; preserve the limitation and any later owner-supplied record. |
| S08 | Open issue #77 | Minimal unrelated wallet-link content needs owner relevance/closure decision. No issue closure is performed. |
| S09 | Evidence preservation | Professional D10 independent engineering backup remains owner-approved deferred after platform transfer failures; no completed backup is claimed. |

PR #79 being closed without merge is not evidence that the broad SRI improvement was
implemented or rejected as a security policy. No review record establishing that reason
was found. This housekeeping proposal leaves all security settings and application
validation unchanged. It is not a new comprehensive security assessment.

## Relationship to Professional public launch

No new demonstrated funds/private-key vulnerability or material Professional launch
blocker was established by this narrow Retail assessment. This is not unconditional
launch clearance. Retail's workflow changes do not alter Professional runtime,
password protection or approval gates. The products share host/service infrastructure;
a later Retail deployment may restart its backend and requires ordinary operational
review even when hosted file bytes are unchanged.

Professional's existing standalone provider/CORS and physical recovery qualifications,
local-worker HTTP-CSP review, older verifier provenance, GitHub access limitations,
accepted cosmetic deferral and D10 remain separate carry-forward items. Their detailed
security disposition and Professional branding/public-access/release authorization
must not be silently resolved through Retail housekeeping. A newly established shared
infrastructure or credential-boundary problem would require separate material review;
none is demonstrated here.

## Historical records and future actions

Preserve the architecture DOCX, licences, legal documents, security review attribution,
qualification records, Actions artifacts and historical workflow/PR/issue records.
Do not run or disable historical workflows as a side effect of indexing them.
Documentation/CI merge, deployment approval and final recipient-branch deletion are
separate owner decisions. No tests or Bitcoin lifecycle were repeated for this proposal.

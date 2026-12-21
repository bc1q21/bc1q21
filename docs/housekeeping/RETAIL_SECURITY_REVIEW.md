# Retail read-only security review (v0.4.1)

Owner-operated report-only utility. **No schedule enabled; no auto-remediation,
deployment, DNS/email changes or Professional review.** The isolated CI fixture
runs synthetic tests and aggregate inventory only; never run a live review in
public CI or upload its detailed report as an Actions artifact.

## Private operation

On a trusted POSIX environment, with Python 3 and Git available and a clean,
complete, owner-verified Retail checkout of the **approved live release**, create
an owner-only directory outside every checkout (e.g. `install -d -m 700 "$HOME/private-bc1q21-review"`).
Use unique absolute output filenames and separately approved same-mode v0.4.1
baseline files with mode 0600. Do not use the draft branch as the reference for
a production verdict. v0.4.1 requests exact JSON media type for both DNS-over-HTTPS resolvers and reports non-200 HTTP status before attempting JSON parsing. Do not commit or synchronize reports to public locations.

```sh
# Replace /path/to/retail with the trusted checkout. Use a new report path on every run.
repo=/path/to/retail
private="$HOME/private-bc1q21-review"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
python3 "$repo/scripts/bc1q21_review.py" --mode weekly --repo "$repo" \
  --baseline "$private/approved-weekly.json" --output "$private/weekly-$stamp.json"
# Monthly is a separate baseline and includes weekly observations plus deeper source/asset checks.
python3 "$repo/scripts/bc1q21_review.py" --mode monthly --repo "$repo" \
  --baseline "$private/approved-monthly.json" --output "$private/monthly-$stamp.json"
```

For first post-release runs omit `--baseline`. The JSON explicitly says
NOT_PROVIDED, **not** "no regressions". Review results and outstanding/manual
controls privately before the owner designates separate approved weekly and
monthly baseline copies (0600). Never automatically replace a baseline with a
new, failing or unverified report; keep history. Old schemas and cross-cadence
baselines are rejected. Comparison records baseline file SHA-256 and timestamp.
Use `--material-change` when lifecycle evidence is due. Do not perform actual
funding, signing, transaction submission or gift recovery through this utility.

Exit 0: no automated fail, unverified, warning, due-manual check or baseline
change. Exit 1: failure/unverified or detected regression/lost coverage, or
report setup/validation failure (in that case no trustworthy report).
Exit 2: owner attention required (baseline missing, drift, warnings, manual
evidence due); not an assertion of all-pass. Both exit 1 and 2 require review;
these are not deployment gates. Even a green isolated fixture is not a live
security certification. Console shows aggregate counts only.

- PASS: observed control meets the narrow tested predicate.
- FAIL: observed discrepancy; confirm privately before declaring a vulnerability.
- WARN: renewal or security improvement attention (such as near expiry or
  missing policy); INFO: descriptive observation, not a verdict.
- UNVERIFIED: missing evidence, failed retrieval, absent reference, unsupported
  external asset, unresolved inventory or disagreement. Never a pass.
- MANUAL_DUE: authorized evidence is required separately; NOT_DUE: cadence or
  trigger does not call for it, not a pass.
- REGRESSION: new/worsened adverse status or loss of prior observation; other
  evidence/status changes still need triage. IMPROVEMENT does not close a control
  automatically. A changed valid digest, DNS record or policy is evidence drift,
  not automatically a vulnerability. Compare privately with the approved release.

## Coverage

Weekly: fixed public homepage/app/recipient routes and redirects, safe missing
file and price route, security headers, policy predicates, TLS 1.2/1.3 with
certificate verification and expiry, checked-in page byte comparison,
asset-declaration observations; security.txt HTTPS 200, text/plain UTF-8,
approved contact/canonical/language and RFC 3339 expiry. Warn 30 days before
expiry; expired/malformed/wrong contact or missing endpoint is not a pass.
Owner checks actual mailbox handling separately. DNS public records queried
through two independent validating resolver APIs; agreement on data does not
prove mail delivery or mail alignment.

Monthly: additionally fixed existing public marketing pages and byte matching
for bounded, approved manifest-linked scripts/styles (including missing pins)
and the one previously pinned jQuery source; local Website/Frontend
inventory. External sources not allowlisted are not fetched and remain
UNVERIFIED. Inline CSP/dynamic CSS/font/import behavior and unpinned external
dependencies require separate verification. All network access is bounded,
GET-only, exact allowlisted, TLS-verified and non-redirecting; no forms or real
recipient/address parameters, no full port scan or intrusive payload.

Required owner/manual evidence includes GitHub approvals, contact monitoring,
mail delivery/alignment, complete TLS/cipher coverage, actual runtime CSP and
browser/privacy, host/backup/renewal, dependency advisories and provenance,
accepted-risk/private closure register, full dynamic/asset coverage and,
after material changes, controlled Bitcoin lifecycle. Collect in a separate
private evidence register with timestamp, result, evidence source, owner,
acceptance/repair, test and next due date. Do not re-label automated unverified
observations PASS or publish the register. Verify current production version,
root config and access gates only via separate owner-authorized procedure.

No SEO, indexing, marketing or Professional changes or checks are implied.

The standalone Retail utility has been retired from the current source. Review
utility 0.4.2 expects the Website and Frontend source roots and rejects a
reintroduced retired utility. The inventory scope changed: qualify new weekly
and monthly baselines against the approved deployed commit using the existing
private owner-controlled baseline procedure. Preserve the previous 0.4.1
evidence; do not silently replace it or treat a version mismatch as a pass.
Before activation, obtain owner approval for the approved live baseline, exact
cadence, private reporting destination, environment and failure/renewal alert
handling. Do not schedule unattended fixes.

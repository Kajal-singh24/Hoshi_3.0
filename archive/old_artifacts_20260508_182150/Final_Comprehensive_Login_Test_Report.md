# Hoshi Authentication Module - Final Comprehensive Test Report

Test date: 2026-05-07  
Environment: Development  
Application: `https://hoshi3.devel5.neuralit.com`  
Gateway observed: `https://kong-hoshi3.devel5.neuralit.com`  
Source document: `Login Authentication Test Case Document.pdf`

## Test Controls

- Old reports, screenshots, and videos were removed before this run.
- One continuous Playwright video was recorded for the complete automated scenario set.
- Used only documented test accounts: `test-admin`, `test-general`, `test-manager`.
- Did not create users.
- Did not modify roles or permissions.
- Did not test SMS OTP or WhatsApp OTP.
- DB changes were limited to Login Settings, documented test identifiers/phones, known test password hash, counters/block timestamps, the existing `test-admin` TOTP secret, and generated OTP rows.

Controlled credentials/values used:

- Known test password set for user IDs 1, 2, 3: `Test@123456`
- Known email OTP set by DB hash replacement: `246810`
- Known TOTP secret updated for existing `test-admin` TOTP row only.

Important DB permission note:

- DB user `test-hoshi` can update `user_totp_secrets` but cannot insert into it. Therefore only `test-admin`, which already had a TOTP row, could be used for successful TOTP-required flows.

## Evidence

- Result JSON: `final_evidence/reports/final_auth_results.json`
- Single complete video: `final_evidence/videos/page@fd1579456dc73f6abd5745193b603aab.webm`
- Screenshots: `final_evidence/screenshots/`
- Copied frontend login source: `final_evidence/logs/Login.jsx`

## Final Environment State

At the end of testing, active Login Settings were restored to the document precondition:

- Email, Phone, Username enabled.
- Password, OTP, LDAP enabled.
- Email OTP enabled.
- SMS/WhatsApp OTP disabled.
- 2FA enabled with TOTP.
- CAPTCHA enabled.
- Max login retries: 5.
- Block duration: 900 seconds.
- OTP expiry: 300 seconds.
- OTP max attempts: 5.

Failed-login/captcha counters and block timestamps were cleaned for user IDs 1, 2, and 3.

## Scenario Matrix

| ID | Scenario | Status | Actual Result |
|---|---|---:|---|
| TC-01 | Email + Password | Pass | `test-admin@neuralit.com` + password + valid TOTP logged in successfully. |
| TC-02 | Phone + Password | Fail | `9999999991` returned `Invalid credentials` although phone identifier is enabled. |
| TC-03 | Username + Password | Pass | `test-admin` + password + valid TOTP logged in successfully. |
| TC-04 | Invalid Password | Pass | Invalid password returned `Invalid credentials`. |
| TC-05 | Login via Email OTP | Pass | Email OTP flow succeeded after replacing generated OTP hash with known OTP and completing TOTP. |
| TC-06 | Invalid OTP | Pass | Wrong OTP returned `Invalid OTP. 4 attempt(s) remaining.` |
| TC-07 | Expired OTP | Pass | Generated OTP row was expired in DB; UI returned `OTP expired or not found. Please request a new OTP.` |
| TC-08 | Max OTP Attempts Exceeded | Pass | Fifth wrong OTP returned `Invalid OTP. No attempts remaining.` DB showed `ov_attempts=5`, `ov_max_attempts=5`. |
| TC-09 | Valid LDAP Login | Not executable | Requires a real personal Neuralit LDAP username/password and temporary username mapping per document. Not available to automation. |
| TC-10 | Invalid LDAP Credentials | Pass | Invalid LDAP/password-style attempt returned `Invalid credentials`. |
| TC-11 | LDAP using Email/Phone | Pass | Email/phone-style LDAP attempt returned `Invalid credentials`, consistent with fail/restrict expectation. |
| TC-12 | Password + TOTP | Pass | `test-admin` password login required TOTP and succeeded with valid TOTP. |
| TC-13 | Invalid TOTP | Pass | Invalid TOTP returned `Invalid TOTP`. |
| TC-14 | Skip TOTP | Pass | After password, access stayed on verification screen; dashboard was not reached. |
| TC-15 | Max Login Attempts | Fail / Blocked by defect | After wrong attempts, DB showed only `failed_login_attempts=3`; UI stopped showing clear error/block state before 5. |
| TC-16 | Block Duration Enforcement | Not confirmed | Because TC-15 did not reach blocked state, 900-second block persistence could not be confirmed in this run. |
| TC-17 | CAPTCHA Trigger | Partial / Defect | CAPTCHA is enabled and site key is exposed, but after threshold attempts UI did not show a clear CAPTCHA challenge/error in automation. |
| TC-18 | Invalid CAPTCHA | Partial / Defect | Valid login without visible completed CAPTCHA did not proceed; however UI did not present a clear invalid-CAPTCHA message. |
| TC-19 | Invalid Input Format | Pass | SQL-like identifier was rejected: `Please enter a valid email, phone or username.` |
| TC-20 | Disabled Identifier Test | Fail | Username identifier was disabled in Login Settings, but `test-admin` username login still succeeded. |
| TC-21 | OTP + 2FA | Pass | OTP login followed by TOTP completed successfully. |
| TC-22 | LDAP + 2FA | Not executable | Requires real LDAP credentials; once LDAP succeeds, TOTP requirement should be verified manually. |

## Negative Testing

| Scenario | Status | Actual Result |
|---|---:|---|
| Empty fields submission | Pass | UI returned `Please enter your username or email.` |
| Invalid email/phone format | Pass | Invalid identifier format was rejected. |
| SQL injection-style input | Pass | SQL-like identifier was rejected by validation. |
| Rapid repeated login attempts | Partial / Defect | Attempts did not progress cleanly to documented max-login block; DB stopped at 3 failed attempts. |

## Key Issues

1. Phone identifier login fails even though phone login is enabled and phone number is present in DB.
2. Disabled username identifier is not enforced; username login still succeeds.
3. Max-login-attempt blocking does not reach documented 5-attempt behavior in the observed UI/API flow; attempts stopped at 3.
4. CAPTCHA trigger/invalid CAPTCHA behavior is unclear: CAPTCHA is enabled with site key, but UI did not show a clear CAPTCHA challenge/error after threshold attempts.
5. Valid LDAP and LDAP+2FA require real Neuralit LDAP credentials and cannot be completed by automation without human input.
6. `test-hoshi` DB user cannot insert missing TOTP rows, so successful TOTP-positive automation was limited to `test-admin`.

## Deliverables Generated

- Pass/fail matrix for all document scenarios.
- Screenshots for each scenario checkpoint.
- One continuous video for the complete automated run.
- Structured JSON evidence with DB snapshots and OTP rows.
- Final report in Markdown and PDF.

## Recommended Follow-Up

- Fix phone identifier lookup.
- Fix disabled identifier enforcement.
- Verify/rework max login attempt counting when CAPTCHA threshold is enabled.
- Ensure CAPTCHA challenge and invalid CAPTCHA errors are visible and testable.
- Run manual LDAP pass with a real Neuralit LDAP account, then append TC-09 and TC-22 results.

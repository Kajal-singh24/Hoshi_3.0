# Hoshi Authentication Module - Final Comprehensive Test Report

Test date: 2026-05-09  
Environment: Development  
Application: `https://hoshi3.devel5.neuralit.com`  
Gateway observed: `https://kong-hoshi3.devel5.neuralit.com`  
Source document: `Login Authentication Test Case Document.pdf`  
Final evidence batch: `20260509_130354`

## Executive Summary

The authentication module was validated against the documented login scenarios using Playwright automation and controlled test data for the documented test accounts: `test-admin`, `test-general`, and `test-manager`.

The latest evidence batch contains all 8 category videos and 41 screenshots. Core email/username password login, email OTP, TOTP, invalid OTP, expired OTP, invalid input, empty field validation, and OTP + 2FA flows were captured successfully. A few important defects remain around phone identifier login, disabled username enforcement, max-login blocking, and CAPTCHA visibility/feedback. Positive LDAP scenarios remain not executable without a real Neuralit LDAP account.

## Test Controls

- Test users were limited to documented accounts: `test-admin`, `test-general`, and `test-manager`.
- No new users were created.
- Roles and permissions were not modified.
- SMS OTP and WhatsApp OTP were not tested.
- Controlled DB updates were limited to login settings, documented test identifiers/phones, known test password hash, generated OTP rows, failed-attempt counters, block timestamps, and existing TOTP test data.
- Known test password used for automation: `Test@123456`.
- Known email OTP used after replacing generated OTP hash: `246810`.
- TOTP-positive automation was limited to accounts with an existing TOTP secret row.

## Final Evidence Inventory

| Category | Screenshots | Video |
|---|---:|---|
| 7.1 Password-Based Login | 4 | `final_evidence/category_runs/7.1_Password-Based_Login/20260509_130354/videos/7.1_Password-Based_Login_20260509_130354.webm` |
| 7.2 OTP Login Email Only | 10 | `final_evidence/category_runs/7.2_OTP_Login_Email_Only/20260509_130354/videos/7.2_OTP_Login_Email_Only_20260509_130354.webm` |
| 7.3 LDAP Login | 3 | `final_evidence/category_runs/7.3_LDAP_Login/20260509_130354/videos/7.3_LDAP_Login_20260509_130354.webm` |
| 7.4 Two-Factor Authentication TOTP | 3 | `final_evidence/category_runs/7.4_Two-Factor_Authentication_TOTP/20260509_130354/videos/7.4_Two-Factor_Authentication_TOTP_20260509_130354.webm` |
| 7.5 Security Testing | 10 | `final_evidence/category_runs/7.5_Security_Testing/20260509_130354/videos/7.5_Security_Testing_20260509_130354.webm` |
| 7.6 Identifier Validation | 2 | `final_evidence/category_runs/7.6_Identifier_Validation/20260509_130354/videos/7.6_Identifier_Validation_20260509_130354.webm` |
| 7.7 Combined Flow Testing | 3 | `final_evidence/category_runs/7.7_Combined_Flow_Testing/20260509_130354/videos/7.7_Combined_Flow_Testing_20260509_130354.webm` |
| 8 Negative Testing | 6 | `final_evidence/category_runs/8_Negative_Testing/20260509_130354/videos/8_Negative_Testing_20260509_130354.webm` |

Manifest files are available under each category's `reports/manifest.json` folder.

## Scenario Matrix

| ID | Scenario | Status | Actual Result |
|---|---|---:|---|
| TC-01 | Email + Password | Pass | Email password login reached TOTP and completed with a valid TOTP. |
| TC-02 | Phone + Password | Fail | Phone identifier login returned invalid credentials although phone login was enabled. |
| TC-03 | Username + Password | Pass | Username password login reached TOTP and completed with a valid TOTP. |
| TC-04 | Invalid Password | Pass | Invalid password was rejected. |
| TC-05 | Login via Email OTP | Pass | Email OTP flow completed after generated OTP hash was replaced with the known OTP and TOTP was completed. |
| TC-06 | Invalid OTP | Pass | Wrong OTP was rejected and remaining-attempt feedback was shown. |
| TC-07 | Expired OTP | Pass | Expired OTP was rejected. |
| TC-08 | Max OTP Attempts Exceeded | Pass | Repeated wrong OTP attempts reached the no-attempts-remaining state. |
| TC-09 | Valid LDAP Login | Not executable | Requires real Neuralit LDAP credentials that were not available to automation. |
| TC-10 | Invalid LDAP Credentials | Pass | Invalid LDAP-style credentials were rejected. |
| TC-11 | LDAP using Email/Phone | Pass | Email/phone LDAP-style attempts were rejected. |
| TC-12 | Password + TOTP | Pass | Password login required TOTP and succeeded with a valid TOTP. |
| TC-13 | Invalid TOTP | Pass | Invalid TOTP was rejected. |
| TC-14 | Skip TOTP | Pass | Access remained on the verification step and dashboard was not reached. |
| TC-15 | Max Login Attempts | Fail / Defect | The flow did not consistently reach the documented 5-attempt blocked state. |
| TC-16 | Block Duration Enforcement | Not confirmed | Block duration could not be fully confirmed because TC-15 did not reliably reach blocked state. |
| TC-17 | CAPTCHA Trigger | Partial / Defect | CAPTCHA settings were enabled, but the UI did not show a clear challenge/error in the automated flow. |
| TC-18 | Invalid CAPTCHA | Partial / Defect | Login did not proceed without CAPTCHA completion, but a clear invalid-CAPTCHA message was not observed. |
| TC-19 | Invalid Input Format | Pass | SQL-like/invalid identifier input was rejected by validation. |
| TC-20 | Disabled Identifier Test | Fail | Username login still succeeded when username identifier login was disabled. |
| TC-21 | OTP + 2FA | Pass | OTP login followed by TOTP completed successfully. |
| TC-22 | LDAP + 2FA | Not executable | Requires real LDAP credentials before the 2FA step can be validated. |

## Negative Testing

| Scenario | Status | Actual Result |
|---|---:|---|
| Empty fields submission | Pass | Required identifier validation was shown. |
| Invalid email/phone format | Pass | Invalid identifier format was rejected. |
| SQL injection-style input | Pass | SQL-like identifier was rejected by validation. |
| Rapid repeated login attempts | Partial / Defect | Repeated attempts did not progress cleanly to the documented max-login block behavior. |

## Key Issues

1. Phone identifier login fails even when phone login is enabled and the phone number exists for the user.
2. Disabled username identifier setting is not enforced; username login still succeeds.
3. Max-login-attempt blocking does not reliably reach the documented 5-attempt blocked behavior.
4. CAPTCHA trigger and invalid-CAPTCHA feedback are unclear in the UI during automated validation.
5. Valid LDAP and LDAP + 2FA positive cases require real Neuralit LDAP credentials and were not executable in this automated run.

## Final Environment State

The automated runners are designed to restore the active login configuration after execution:

- Email, Phone, and Username identifiers enabled.
- Password, OTP, and LDAP login enabled.
- Email OTP enabled.
- SMS and WhatsApp OTP disabled.
- 2FA enabled with TOTP.
- CAPTCHA enabled.
- Max login retries: 5.
- Block duration: 900 seconds.
- OTP expiry: 300 seconds.
- OTP max attempts: 5.

Failed-login counters, CAPTCHA counters, and block timestamps are cleaned for the documented test users at the end of the runner.

## Deliverables

- Final Markdown report: `final_evidence/reports/Final_Comprehensive_Login_Test_Report_20260509.md`
- Final PDF report: `final_evidence/reports/Final_Comprehensive_Login_Test_Report_20260509.pdf`
- Category evidence videos: `final_evidence/category_runs/*/20260509_130354/videos/`
- Category screenshots: `final_evidence/category_runs/*/20260509_130354/screenshots/`
- Category manifests: `final_evidence/category_runs/*/20260509_130354/reports/manifest.json`

## Recommended Follow-Up

- Fix phone identifier lookup.
- Enforce disabled identifier settings consistently.
- Rework or verify max login attempt counting and blocked-state feedback.
- Make CAPTCHA challenge and invalid-CAPTCHA errors visible and testable.
- Run manual LDAP-positive validation with a real Neuralit LDAP account, then append TC-09 and TC-22 results.

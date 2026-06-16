# Hoshi Authentication Module - Final Comprehensive Test Report

Test date: 2026-05-09  
Environment: Development  
Application: `https://hoshi3.devel5.neuralit.com`  
Gateway observed: `https://kong-hoshi3.devel5.neuralit.com`  
Source document: `Login Authentication Test Case Document.pdf`  
Fixed category evidence batch: `20260509_135701`  
Structured full-run evidence: `20260509_140023`  
Previous artifacts archived at: `archive/old_artifacts_20260509_133509`

## Executive Summary

The failing scenarios were re-tested after fixing the automation setup path. The runner now updates Login Settings through the supported `PUT /login-settings/{id}` API and waits until `/pre-login` reflects the requested settings. This fixed the stale-settings/cache issue that caused the earlier false failures around 2FA, CAPTCHA, and disabled identifiers.

The fresh fixed evidence contains 8 category videos, 41 category screenshots, one full-run video, 34 full-run screenshots, and structured JSON evidence. Phone login, max login blocking, block duration enforcement, and disabled username validation now pass. CAPTCHA trigger now renders the CAPTCHA widget, but the configured Google site key is not valid for `hoshi3.devel5.neuralit.com`, so final CAPTCHA completion cannot be validated until the dev-domain key is corrected.

## Automation Fix Applied

- Updated `final_auth_full_run.py` so `set_settings()` uses the live settings API instead of DB-only updates.
- Added admin API authentication with encrypted password support and TOTP completion when 2FA is enabled.
- Added `/pre-login` polling so each scenario starts only after the frontend-visible config matches the requested state.
- Re-ran `category_video_runner.py` and `final_auth_full_run.py` after the fix.

## Fresh Evidence Inventory

| Evidence Type | Count / Path |
|---|---:|
| Category manifests | 8 |
| Category screenshots | 41 |
| Category videos | 8 |
| Full-run screenshots | 34 |
| Full-run video | `final_evidence/runs/final_auth_full_run/20260509_140023/videos/page@d4a5cc552b71f7f4737dfd0e6391dc67.webm` |
| Structured JSON | `final_evidence/runs/final_auth_full_run/20260509_140023/reports/final_auth_results.json` |

## Category Videos

| Category | Video |
|---|---|
| 7.1 Password-Based Login | `final_evidence/category_runs/7.1_Password-Based_Login/20260509_135701/videos/7.1_Password-Based_Login_20260509_135701.webm` |
| 7.2 OTP Login Email Only | `final_evidence/category_runs/7.2_OTP_Login_Email_Only/20260509_135701/videos/7.2_OTP_Login_Email_Only_20260509_135701.webm` |
| 7.3 LDAP Login | `final_evidence/category_runs/7.3_LDAP_Login/20260509_135701/videos/7.3_LDAP_Login_20260509_135701.webm` |
| 7.4 Two-Factor Authentication TOTP | `final_evidence/category_runs/7.4_Two-Factor_Authentication_TOTP/20260509_135701/videos/7.4_Two-Factor_Authentication_TOTP_20260509_135701.webm` |
| 7.5 Security Testing | `final_evidence/category_runs/7.5_Security_Testing/20260509_135701/videos/7.5_Security_Testing_20260509_135701.webm` |
| 7.6 Identifier Validation | `final_evidence/category_runs/7.6_Identifier_Validation/20260509_135701/videos/7.6_Identifier_Validation_20260509_135701.webm` |
| 7.7 Combined Flow Testing | `final_evidence/category_runs/7.7_Combined_Flow_Testing/20260509_135701/videos/7.7_Combined_Flow_Testing_20260509_135701.webm` |
| 8 Negative Testing | `final_evidence/category_runs/8_Negative_Testing/20260509_135701/videos/8_Negative_Testing_20260509_135701.webm` |

## Scenario Matrix

| ID | Scenario | Status | Actual Result |
|---|---|---:|---|
| TC-01 | Email + Password | Pass | Email password login required TOTP and reached dashboard after valid TOTP. |
| TC-02 | Phone + Password | Pass | Phone password login required TOTP and reached dashboard after valid TOTP. |
| TC-03 | Username + Password | Pass | Username password login required TOTP and reached dashboard after valid TOTP. |
| TC-04 | Invalid Password | Pass | Invalid password was rejected with `Invalid credentials`. |
| TC-05 | Login via Email OTP | Pass | Email OTP flow completed successfully after generated OTP was replaced with the known test OTP. |
| TC-06 | Invalid OTP | Pass | Wrong OTP was rejected with remaining-attempt feedback. |
| TC-07 | Expired OTP | Pass | Expired OTP was rejected with `OTP expired or not found`. |
| TC-08 | Max OTP Attempts Exceeded | Pass | Fifth wrong OTP reached `Invalid OTP. No attempts remaining`; DB showed `ov_attempts=5`. |
| TC-09 | Valid LDAP Login | Not executable | Requires real Neuralit LDAP credentials that were not available to automation. |
| TC-10 | Invalid LDAP Credentials | Pass | Invalid LDAP-style credentials were rejected. |
| TC-11 | LDAP using Email/Phone | Pass | Email/phone LDAP-style attempts were rejected. |
| TC-12 | Password + TOTP | Pass | Password login required TOTP and succeeded with valid TOTP. |
| TC-13 | Invalid TOTP | Pass | Invalid TOTP was rejected with `Invalid TOTP`. |
| TC-14 | Skip TOTP | Pass | Access remained on the verification step; dashboard was not reached. |
| TC-15 | Max Login Attempts | Pass | Fifth wrong password attempt reached blocked state. DB showed `failed_login_attempts=5`. |
| TC-16 | Block Duration Enforcement | Pass | Valid password during block remained blocked with retry timer around 15 minutes. |
| TC-17 | CAPTCHA Trigger | Pass / Config issue | CAPTCHA widget rendered after threshold attempts. Google reported invalid domain for the configured site key. |
| TC-18 | Invalid CAPTCHA | Pass / Config issue | Login did not proceed without a valid CAPTCHA token. Full validation requires a valid dev-domain CAPTCHA key. |
| TC-19 | Invalid Input Format | Pass | SQL-like/invalid identifier input was rejected by validation. |
| TC-20 | Disabled Identifier Test | Pass | With username disabled, `test-admin` was rejected client-side as invalid for `Email or Phone`. |
| TC-21 | OTP + 2FA | Pass | OTP login followed by TOTP completed successfully. |
| TC-22 | LDAP + 2FA | Not executable | Requires real LDAP credentials before the 2FA step can be validated. |

## Remaining External Configuration Item

CAPTCHA is now triggered and visible, but the current site key returns:

`ERROR for site owner: Invalid domain for site key`

The key should be replaced or configured in Google reCAPTCHA for `hoshi3.devel5.neuralit.com`. After that, TC-17 and TC-18 can be re-run to confirm full CAPTCHA completion and invalid-token messaging.

## Final Environment State

At the end of the full run, active Login Settings were restored to the documented precondition:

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

Failed-login counters, CAPTCHA counters, and block timestamps were cleaned for user IDs 1, 2, and 3 at the end of the runner.

## Deliverables

- Final Markdown report: `final_evidence/reports/Final_Comprehensive_Login_Test_Report_20260509.md`
- Final PDF report: `final_evidence/reports/Final_Comprehensive_Login_Test_Report_20260509.pdf`
- Fixed runner: `final_auth_full_run.py`
- Category evidence: `final_evidence/category_runs/*/20260509_135701/`
- Full-run evidence: `final_evidence/runs/final_auth_full_run/20260509_140023/`
- Archived previous artifacts: `archive/old_artifacts_20260509_133509/`

## Recommended Follow-Up

- Configure a valid Google reCAPTCHA site key for `hoshi3.devel5.neuralit.com`.
- Run manual LDAP-positive validation with a real Neuralit LDAP account, then append TC-09 and TC-22 results.

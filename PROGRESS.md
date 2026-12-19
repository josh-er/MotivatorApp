# Motivator — Implementation Progress

Last updated: 2026-12-18

---

## What this document is

A snapshot of where the codebase stands against SPEC.md. Written after a full audit and a round of fixes. Items are grouped by status, not by discovery order.

---

## Completed

### iOS — full styling pass on MotivatorUI (2026-09-05)
Colors, typography, and logo only — no logic, layout structure, or copy changes.

- **13 named color tokens** added to `Assets.xcassets`, each with light/dark variants: `appBackground`, `textPrimary`, `textSecondary`, `inputBorder`, `disabledBackground`, `disabledText`, `accentGreen`, `accentGreenText`, `successGreen`, `elevatedSurface`, `errorText`, `errorBorder`, `errorBackground`.
- **`AppLogo`** (pre-existing image set with light/dark variants) added centered at the top of `PhoneEntryView`, `PostSignupInfoView`, and `ReturningUserView`.
- **Shared styling components** added under a new `Styles/` folder: `PrimaryButtonStyle` (accentGreen/white when enabled, disabledBackground/disabledText when disabled — used by the Sign up and both Get settings link buttons) and `InputBorderModifier`/`.inputBordered()` (inputBorder-stroked rounded rect — used by all text fields and the timezone/delivery-time pickers).
- **`SettingsLinkViewModel`** gained a minimal `isError` flag (`false` on success, `true` on failure) so its status message — shown on both `PostSignupInfoView` and `ReturningUserView` — can be styled with errorText/errorBorder/errorBackground on failure, matching the equivalent styling already possible on `PhoneEntryView`'s status message (which infers error state from a non-empty message, since success there navigates away before any message is shown).
- Consent checkbox checked-state → successGreen; secondary/disclosure/helper text → textSecondary; card background in `PostSignupInfoView` → elevatedSurface.
- Verified via `xcodebuild ... build` (BUILD SUCCEEDED) after each change.

### iOS — settings-link button disabled state matches signup (2026-09-05)
- `SettingsLinkViewModel` gained a `canRequestSettingsLink` computed property (`!phone.isEmpty`), mirroring `PhoneEntryViewModel.canSubmit`'s pattern. The "Get settings link" button on both `ReturningUserView` and `PostSignupInfoView` is now `.disabled(!canRequestSettingsLink)` instead of allowing a tap on an empty phone field. The `requestSettingsLink()` guard that set `message = "Phone required"` on tap was removed, since the button can no longer be tapped in that state.

### iOS — phone validation tightened to exactly 10 digits (2026-09-05)
Both `canRequestSettingsLink` (`SettingsLinkViewModel`) and `canSubmit` (`PhoneEntryViewModel`) previously only checked `!phone.isEmpty`, so a single stray digit (or punctuation-only input) could enable their buttons. Both now require `phone.filter(\.isNumber).count == 10` (stripping formatting characters before counting), matching the backend's 10-digit US number expectation (`normalize_phone()`, §3/§9). Verified via `xcodebuild ... build` (BUILD SUCCEEDED).

**Required a second pass**: the `canSubmit` fix above didn't actually reach the signup button. `SubmitButton` (a private child view introduced in the 2026-08-25 per-field-observation refactor) had its own local `.disabled(...)` condition — `!(consent.consentChecked && timezone.timezone != nil)` — computed independently of `vm.canSubmit` and only observing `ConsentViewModel`/`TimezoneViewModel`, since at the time of that refactor those were the only two fields gating submission. It never observed `PhoneNumberViewModel`, so the phone field's digit count had no effect on the button regardless of what `canSubmit` said. Fixed by adding `@ObservedObject var phoneNumber: PhoneNumberViewModel` to `SubmitButton` and folding the same 10-digit check into its disabled condition, and updating the call site in `PhoneEntryView.body` to pass `vm.phoneNumber` through. Lesson: after this refactor, a view model's computed `canSubmit`-style property is not sufficient on its own — every child view with its own local disabled/enabled logic must be checked and updated too.

### Signup flow overhaul (§4)
The original code created users via SMS START. The flow is now:
- **New users sign up through `POST /submit`** — sends phone, `local_time`, timezone, and `consent=true`. Backend creates the user and immediately sends the TCPA compliance SMS.
- **SMS START is re-activation only** — if a known user's `opted_in` is false, START re-enables them and sends a settings link. Unknown numbers texting START receive: "To sign up for Motivator, please download the app." No user record is created.
- **Settings link is change-preferences flow** — not initial setup.

### Consent validation (§4, TCPA)
`POST /submit` requires `consent=true`. Returns HTTP 400 if absent. The compliance SMS is sent immediately after user creation.

Disclosure text shown on the iOS form (must accompany an unchecked checkbox):
> "By checking this box, you agree to receive approximately 1 automated motivational SMS per day from Motivator at the phone number provided above. Consent is not required to use any service. Msg & data rates may apply. Reply STOP to cancel at any time, HELP for help."

### Compliance SMS crash fixed (send_quotes.py)
`send_compliance` was calling `send_sms(user.phone)` with no message argument — a guaranteed `TypeError` at runtime. Fixed to pass the approved compliance message text.

### Schema — `created_at` added (§6)
Column added to the `User` model. Migration written at `migrations/versions/add_created_at_to_users.py`. Applied to the database on 2026-06-25.

### SPEC.md brought in sync with code
The following spec errors were corrected to reflect intentional implementation choices:
- **Token expiry**: 15 min → 30 min (§5.2)
- **Scheduler comparison**: `==` → `>=` with a note on late-fire behavior (§7.2)
- **STOP reply**: spec no longer requires app-level confirmation SMS — Twilio handles it natively (§8)
- **Schema**: merged `delivery_preferences` into `users` table; removed `status`, `frequency`, `updated_at`; corrected `last_sent` type to DATE; corrected field name to `local_time` (§5.4, §6, §7)
- **User flow**: §4 rewritten to match current app signup model

### #1 — Phone normalization (§3, §9)
`normalize_phone()` added in `utils/phone.py`. Strips non-digits, accepts 10-digit US numbers (prefixes `+1`) or 11-digit numbers starting with `1`; rejects anything else with HTTP 400. Applied to `POST /submit`, `POST /request-settings-link`, and the admin add-user form. The inbound SMS path was already safe (Twilio normalizes to E.164). §9's "Authoritative phone normalization" guarantee is now true.

### #7 — Token hashing (§5.2)
`hash_token()` added in `utils/tokens.py` (`sha256(raw).hexdigest()`). `generate_settings_token()` now stores the hash; all three lookup sites (`GET /settings`, `GET /api/settings`, `POST /settings`) hash the incoming value before querying. The raw token still travels in the SMS link — only the stored value changed. Existing plaintext tokens were invalidated on deploy (30-min expiry makes this a non-issue).

### #9 — Server-side token validation on GET /settings (§5.3)
`settings_page()` now validates the token in the GET handler before rendering anything. Invalid/expired/used tokens render an inline error message; the form is never shown. Valid tokens prefill `local_time` and `timezone` server-side via Jinja2 — the client-side `loadSettings()` fetch to `/api/settings` has been removed.

### #10 — Timezone selector expanded (§5.3)
`US_TIMEZONES` constant defined in `admin/routes.py` with 12 entries covering all major US zones including Phoenix (MT no DST), Honolulu (Hawaii no DST), Anchorage/Nome/Juneau (Alaska), Adak (Hawaii-Aleutian), Indianapolis (Eastern no DST), and Boise (Mountain). Passed server-side to both `settings.html` and `admin/users.html`; both now render options with Jinja2. The admin add-user form also upgraded from a hidden `America/New_York` input to a full select.

### iOS signup form — consent, local_time, timezone (§4, TCPA)
`PhoneEntryView` and `PhoneEntryViewModel` updated to match the backend contract:
- **Consent checkbox**: custom checkbox control (SF Symbols `checkmark.square.fill` / `square`) with the approved TCPA disclosure text. Tapping anywhere on the row (icon or text) toggles the state.
- **Timezone picker**: sorted `Picker` over the same 12-zone list as the backend's `US_TIMEZONES` constant in `admin/routes.py`. Defaults to nil ("Select timezone") — a real selection is required.
- **Delivery time**: `DatePicker` (hour and minute only, `.compact` style).
- **Payload**: `POST /submit` now sends `phone`, `local_time` (formatted `HH:mm`), `timezone`, and `consent: true`.
- **Submit guard**: button disabled until both consent is checked and a timezone is selected. `signUp()` also guards on `canSubmit` as a belt-and-suspenders check.

Backend and frontend are now aligned on the `/submit` contract. Ready for end-to-end testing.

### Admin log gap closed — swallowed errors now reach EventLog (§11.2)
Investigation found a root-cause bug: `log_event()` is keyword-only (`db, *, user_id, event_type, source`) but `send_quotes.py` called it positionally, raising `TypeError` on every successful quote send and masking the failure inside a silent `except Exception` block — the SMS still went out, but `EventLog` never got the `"quote_sent"` row. Fixes:
- Corrected the `log_event` call site in `send_quotes.py`.
- Added a nullable `error_message` column to `EventLog` (migration `add_error_message_to_event_logs`, applied to the Render Postgres DB).
- `send_quotes.py`'s per-user send failure path and `scheduler.py`'s top-level loop failure path now both write an `EventLog` row (`quote_send_failed`, `scheduler_loop_failed`) with `error_message` populated, using a dedicated DB session so a broken primary session can't block the log write. Neither re-raises, since both run inside loops that must keep processing remaining users/ticks.
- All six previously flash-only admin panel exception handlers (`add_user` ×3, `delete_user`, `add_quote`, `delete_quote`) now also write an `EventLog` row (`source="admin"`, `error_message` populated) via a shared `_log_admin_failure()` helper, alongside the existing `flash()` messages.

Admins can now see every error case above in `/admin/events` — no more scenarios that require checking Render's raw logs directly.

### Rate limiting on settings link requests (§5.5)
`POST /request-settings-link` now enforces one link per phone number per 30-minute window (measured from the most recently issued token's `created_at`). Requesting within the window returns HTTP 429 with the remaining wait time. Requesting after the window invalidates any prior unexpired, unused token for that phone before issuing a new one. Known limitation (documented in code): no row-level locking, so two truly concurrent requests could both pass the check — acceptable for this low-traffic, user-triggered flow.

### Security audit — COMPLETE (2026-07-03)
Full-codebase review for SQL injection, token predictability, webhook auth, and rate limiting. No SQL injection found (ORM parameterized everywhere); tokens already `secrets.token_urlsafe` + sha256-hashed at rest. Fixes applied:

- **Twilio webhook signature verification** — `POST /sms/inbound` had zero authentication; anyone could forge `From`/`Body` to opt any user in or out. Now validated via `twilio.request_validator.RequestValidator` against `X-Twilio-Signature`, fails closed (403) if the signature is missing/invalid or `TWILIO_AUTH_TOKEN` isn't configured.
- **Hardcoded fallback secrets in production** — `FLASK_SECRET_KEY` (session signing) and `ADMIN_PASSWORD` defaulted to `"dev-secret"`/`"testpass"` if unset, and `render.yaml` never declared either for the web service. `app.py` now raises `RuntimeError` at startup if either is missing while `IS_PRODUCTION` (reusing `db.py`'s existing `RENDER`/`FLASK_ENV` detection) — dev keeps the convenience defaults.
- **Inconsistent production detection** — `app.py` gated `/init-db` and `/debug/users` on its own `ENV` var, which `render.yaml` never set (only `FLASK_ENV`), so those debug routes were reachable in production. Now gated on the same `IS_PRODUCTION` flag as `db.py`.
- **`log_event()` positional-args bug, second occurrence** — same shape as the `send_quotes.py` bug fixed above, found in two more call sites: `POST /submit` (app.py) and the SMS `START` re-activation handler (app.py). Both now use keyword args; signup and re-activation no longer 500 after already succeeding.
- **`/submit` `local_time` validation** — malformed `local_time` reached `datetime.strptime` unvalidated and threw an unhandled 500. Now validated against `HH:MM` up front, returns 400.
- **Settings-link re-activation rate limiting** — the `START` handler minted settings-link tokens with no rate limit or prior-token invalidation, unlike `POST /request-settings-link`. Now mirrors the same 30-minute-window + invalidate-prior-token logic.
- **Non-constant-time secret comparisons** — `admin_login` password check and both `X-Admin-Key` checks (`app.py`, `admin/auth.py`) now use `hmac.compare_digest`.
- **CSRF protection on admin panel** — the 4 state-changing admin forms (add/delete user, add/delete quote) had no CSRF protection. Added a per-session token (`secrets.token_urlsafe`) via a `context_processor` + `before_request` hook scoped to `admin_bp`, validated with `hmac.compare_digest`. No new dependency.
- **Admin login rate limiting** — no brute-force protection on `/admin/login`. Added an in-process, IP-keyed lockout (5 attempts / 5 minutes). Documented limitation: not persisted or shared across gunicorn's `--workers=2`, so the effective ceiling is up to 2× the stated limit — accepted tradeoff for a single shared admin password rather than a new DB table.
- **`POST /request-settings-link` account-takeover bug** — this endpoint never sent the settings link via SMS at all (`send_sms` wasn't even imported); it returned the raw, usable link directly in the JSON response. Anyone who knew a user's phone number could fetch and use a valid settings-change link without any SMS interception, defeating the "SMS is the control surface" design (§10). Now sends the link via `send_sms` (matching the `START` handler) and always returns an identical generic `{"status": "ok", ...}` body whether or not the phone is registered — this also closes a phone-number-enumeration side channel the same bug created. Also fixed a hardcoded `https://motivatorapp.onrender.com` domain in the link — now uses the `BASE_URL` env var like the rest of the app. **The link is no longer present in the response body under any circumstance** (SPEC.md §4 updated accordingly).

**Residual risk (accepted, deferred to post-launch)**: `POST /submit` has no per-phone or per-IP rate limiting. The `users.phone` unique constraint permanently blocks a second signup for a number that already has a user, but an attacker can still submit many *distinct* numbers, each triggering one real compliance SMS (an SMS-reflector / cost-abuse risk). Deferred until proper IP-based throttling (or a signup CAPTCHA) can be added post-launch.

**Audit status: all identified findings fixed except the one residual risk above, which is a deliberate, accepted tradeoff — not an oversight.**

### iOS — `POST /request-settings-link` response handling (2026-07-05)
`PhoneEntryViewModel.requestSettingsLink()` already didn't read `settings_link` from the response — `APIClient.postJSON` doesn't even decode a response body, and the view model just shows a generic message on success. The only leftover was an unused `SettingsLinkResponse` struct (with a `settings_link` field) in `APIModels.swift`, which has been deleted. No behavioral change; item closed.

### Testing pass — COMPLETE (2026-07-03)
Added an automated `pytest` suite (`tests/`, `pytest.ini`, `requirements-dev.txt`) covering every flow below via Flask's test client plus direct DB manipulation for time-based states (token expiry, rate-limit windows). 35 tests, all passing:
- `test_submit.py` — valid signup, duplicate phone, missing consent (absent + `false`), malformed `local_time`, invalid phone format
- `test_sms_inbound.py` — unknown-number START, opted-out START re-activation, STOP, forged/unsigned webhook requests (403), unknown-number no-op
- `test_settings_flow.py` — request link, GET valid/expired/used token, POST valid, POST replayed token (403)
- `test_rate_limiting.py` — settings-link 429 within the 30-min window + success after the window with prior-token invalidation, START re-activation rate limiting
- `test_scheduler.py` — `is_user_due` correctness, correct user selection at delivery time, `last_sent` dedup, opted-out exclusion
- `test_admin.py` — wrong password, correct password, 6th-attempt login lockout, CSRF rejected/accepted, `/debug/users` and `/init-db` confirmed unregistered when `RENDER=1`

Test env safety: `tests/conftest.py` sets sqlite/dummy-Twilio env vars before any `Motivator` module is imported, so the real Postgres `DATABASE_URL` and live Twilio credentials in `.env` are never touched.

Also fixed while writing tests: four `SQLAlchemy 2.0` `Query.get()` deprecation warnings surfaced by the suite, in `admin/routes.py` (`delete_user`, `settings_page`, `update_settings`, `get_settings`) — replaced with `db.get(Model, id)`.

### MotivatorUI added to the repo, Xcode cruft cleaned up (2026-07-07)
`MotivatorUI/` moved into the repo as a subfolder. `.gitignore` gained the missing Xcode entries (`DerivedData/`, `.build/`, `*.xcuserstate`, `xcuserdata/`, `.swiftpm/`); a stray `.DS_Store` and committed `xcuserdata/` directories were removed. No `DerivedData`/`.build` were present.

### iOS — returning-user flow and post-signup screen rework (2026-07-07)
- `PhoneEntryViewModel` now takes an `onSignUpSuccess` closure; a successful `POST /submit` sets `UserDefaults["hasSignedUp"] = true` and invokes it with the phone number instead of just showing a message.
- `ContentView` routes at launch based on `@AppStorage("hasSignedUp")`: fresh signup → `PostSignupInfoView`, returning user → new `ReturningUserView` (phone field + "Get settings link" button only), otherwise the normal signup form.
- New shared `SettingsLinkViewModel` backs the phone field + settings-link request on both `ReturningUserView` and `PostSignupInfoView`.
- `PostSignupInfoView` rewritten: confirmation message ("You're signed up. Check your phone for a confirmation text.") plus a visually distinct card (background + rounded corners) with the phone pre-filled and a "Get settings link" button.
- All "START" references removed from the app's UI text.
- The "Get settings link" button and its handler were subsequently removed from `PhoneEntryView`/`PhoneEntryViewModel` (dead code) since that functionality now lives only on `PostSignupInfoView`/`ReturningUserView`.

### iOS — configurable API base URL (2026-07-07)
`APIEndpoints.baseURL` now resolves via `#if DEBUG`/`#else`: `http://127.0.0.1:5000` for debug builds, `https://motivatorapp.onrender.com` for release builds. Uses Xcode's default `DEBUG` compilation condition on the Debug configuration — no project-settings changes needed. Both configurations verified to build clean.

### iOS — 429 rate-limit message on settings-link request (2026-07-07)
`SettingsLinkViewModel.requestSettingsLink()` now shows a user-friendly message on HTTP 429 instead of a generic failure: "A settings link was recently sent to your phone. Please wait 30 minutes before requesting another."

Fixing this surfaced a latent bug: `APIClient.postJSON` never inspected the HTTP response status code at all — any non-2xx response (429 included) was reported to callers as `.success`. Added `APIError.httpStatus(Int)`; `postJSON` now checks the status code and surfaces non-2xx responses as `.failure(APIError.httpStatus(code))`. `SettingsLinkViewModel` matches on 429 specifically; `PhoneEntryViewModel`'s generic `.failure` handling is unaffected (previously-silent non-2xx failures on `/submit` are now correctly reported as "Sign up failed.").

### iOS — `PhoneEntryViewModel` split into narrow view models (2026-08-25)
Performance refactor: `PhoneEntryViewModel`'s 6 `@Published` properties (each edit re-rendering the entire signup form) were split into five focused `ObservableObject`s, each with its own `@Published` state:
- `PhoneNumberViewModel` (`phone`)
- `DeliveryTimeViewModel` (`selectedTime`, plus `formattedLocalTime` for the `HH:mm` payload string)
- `TimezoneViewModel` (`timezone`)
- `ConsentViewModel` (`consentChecked`)
- `SubmissionStatusViewModel` (`message`, `isLoading`)

`PhoneEntryViewModel` is now a coordinator: it owns one instance of each, exposes `canSubmit`/`signUp()`, and no longer declares any `@Published` properties of its own. `PhoneEntryView` was split to match — `PhoneNumberField`, `DeliveryTimePicker`, `TimezonePicker`, `ConsentCheckboxRow`, `SubmitButton`, and `SubmissionStatusView` are private child views, each `@ObservedObject`-bound to only the view model(s) it needs. `SubmitButton` observes `ConsentViewModel` + `TimezoneViewModel` directly (the only two that gate `canSubmit`) so the button's disabled state stays live without the parent view re-rendering. Net effect: typing in the phone field, moving the time picker, etc. now only re-renders the one field touched, not the whole form. Build verified via `xcodebuild ... build` (BUILD SUCCEEDED).

### Backend — machine-readable `user_exists` error code (2026-09-02)
`POST /submit`'s duplicate-phone 400 response (`app.py:188`) now returns `{"error": "user_exists"}` instead of the free-text `"User already exists"`, so clients can branch on a stable code rather than string-matching. Covered by `tests/test_submit.py`. Note: `admin/routes.py`'s add-user form still flashes the human-readable `"User already exists"` — that's a Flask `flash()` message for the admin UI, not an API response, and was left as-is.

### iOS — signup error handling mapped to backend error codes (2026-09-02)
`PhoneEntryViewModel.signUp()`'s failure branch now matches on `APIError.httpStatus` instead of showing one generic failure message for every non-2xx response:
- `400` + `"user_exists"` → "This number is already registered. Use the settings link below to update your preferences."
- `429` → "Too many attempts. Please try again later."
- `APIError.network` → "Couldn't connect. Check your internet connection and try again."
- Any other failure → "Something went wrong. Please try again." (unchanged fallback)

Depends on the backend's new `user_exists` error code above.

### iOS — settings-link discoverability and navigation fixes (2026-09-05)
Four related UI fixes across `PhoneEntryView` and `ReturningUserView`:

- **Back button on `ReturningUserView`** — an optional `onBack` closure renders a "Back" chevron button at the top when supplied. `ContentView` passes it only on the link-triggered path (`showReturningUser`), not when `ReturningUserView` is shown because the user is a genuine returning user (`hasSignedUp`) — there's nothing sensible to navigate back to in that case, so no dead-end back button is shown there.
- **No duplicate settings-link prompt** — the permanent "Already signed up? Get a settings link." link now hides itself once the contextual `user_exists` error and its own "Get a settings link instead" link appear, avoiding two links on screen at once.
- **Settings-link buttons styled as buttons** — both the permanent link and the contextual `user_exists` link now use `.buttonStyle(.bordered)` instead of plain grey footnote text, so they read as tappable.
- **Fix: permanent link wasn't actually hiding** — the first attempt at the hide-on-duplicate behavior above checked `vm.submissionStatus.showSettingsLinkPrompt` directly inside `PhoneEntryView.body`, but `PhoneEntryView` only holds `PhoneEntryViewModel` as `@StateObject`, which has no `@Published` properties of its own — it never re-publishes when the *nested* `submissionStatus`'s `@Published` flag changes, so that `if` was evaluated once and went stale. Fixed by extracting the link into a dedicated `ReturningUserLinkButton` view holding `@ObservedObject var vm: SubmissionStatusViewModel` directly, consistent with the narrow per-field observation pattern already used elsewhere in `PhoneEntryView` (`PhoneNumberField`, `TimezonePicker`, etc. each observe only the view model they need).

### iOS — `ReturningUserView` logo position matches `PhoneEntryView` (2026-09-05)
`ReturningUserView`'s back button (`onBack`) lived inside the same `VStack(spacing: 24)` as the logo, so when a back button was shown it added a full row plus 24pt of spacing above the logo, pushing it lower than on `PhoneEntryView`. Both views already used the same `.padding(.top, 24)` on the logo itself — the discrepancy was purely from the back button consuming vertical space in the stack, not a padding mismatch. Fixed by moving the back button into a `ZStack` overlay (`alignment: .topLeading`) rendered on top of the main `VStack` instead of inside it, so its presence no longer affects the logo's position in either the back-button or no-back-button case.

### iOS — replaced default system-blue accents with app color tokens (2026-09-05)
Three controls were still rendering in the default system blue instead of the app's named colors:
- `TimezonePicker`'s placeholder took two passes to fix. First attempt set `.foregroundColor(.accentGreenText)` directly on the `Text("Select timezone")` option — this had no effect, because `.pickerStyle(.menu)` outside a `Form`/`List` doesn't render the option `Text` views for the button's displayed title; it only reads their string content and paints that title using `.tint`, not `.foregroundColor`. Fixed by replacing that with `.tint(vm.timezone == nil ? .accentGreenText : .textPrimary)` on the `Picker` itself, so the displayed title is green while the placeholder shows and reverts to `textPrimary` once a real timezone is selected.
- `PhoneNumberField`'s `TextField` (`PhoneEntryView` and `ReturningUserView`) now has `.tint(.textPrimary)` so the text-insertion cursor matches the field's text color instead of system blue.
- `DeliveryTimePicker`'s compact `DatePicker` now has `.tint(.accentGreenText)`, since `.foregroundColor` alone doesn't affect the picker's accent-colored selection button.

### Privacy Policy link added — iOS signup form and settings page (2026-09-07)
- **iOS**: `ConsentCheckboxRow` (`PhoneEntryView.swift`) now builds its disclosure text as an `AttributedString` with a "Privacy Policy" run appended inline (native `.link` attribute, styled `accentGreenText`), followed by a non-linked "." run — so the paragraph reads "...Reply STOP to cancel. Privacy Policy." with only "Privacy Policy" tappable, opening the Google Doc via the environment's `openURL`. This required splitting the row's tap target: the checkbox icon is now its own `Button` (tap to toggle), while the paragraph `Text` beside it is unbuttoned so the inline link can receive its own tap — tapping elsewhere in the paragraph text no longer toggles the checkbox (previously the whole row did).
- **Settings page**: `settings.html` gained a centered "Privacy Policy" link at the bottom of the page (outside the error/form conditional, so it always renders), styled via a new `.privacy-link` class reusing the existing `--link-text` CSS variable (already the same accent-green light/dark values as the app's `accentGreenText`). Links to the same Google Doc URL as iOS, opens in a new tab.

Both link to: `https://docs.google.com/document/d/16zsntoWuxRf1EDgW2efdQAfmp1msyqJFEbRj8hkmlxk/edit?usp=sharing`.

### iOS — delivery-time disclaimer added (2026-09-07)
`DeliveryTimePicker` (`PhoneEntryView.swift`) now shows a footnote-style disclaimer below the delivery time picker: "If your chosen time has already passed today, you'll receive your first message shortly." Styled `.footnote`/`.textSecondary`, left-aligned to match the other form fields. Verified via `xcodebuild ... build` (BUILD SUCCEEDED).

### Settings page — color palette and logo (2026-09-07)
`settings.html` updated to match the app's visual identity. CSS/HTML only — no form fields, endpoints, JS, or backend logic touched:
- Light/dark mode implemented via CSS custom properties (`:root` + `prefers-color-scheme: dark` media query), covering background, text primary/secondary, input border, button background/text, and error text/border/background tokens.
- Centered logo added at the top of the page (60px height), swapping between `motivator_logo_light.svg` and `motivator_logo_dark.svg` (pre-existing files in `Motivator/static/`) via the same media query, served from Flask's default `/static/` route.

### Settings page — mobile-friendly styling (2026-09-02)
`settings.html` rendered poorly on mobile (form in the upper-left, tiny text, required zooming). Fixed with CSS/markup-only changes — no form fields, endpoints, or backend logic touched:
- Added the missing `<meta name="viewport" content="width=device-width, initial-scale=1">` tag.
- Wrapped the form in a centered `.container` (max-width 420px) with larger base font size.
- Made inputs, select, and button full-width with touch-friendly sizing (44-48px min-height).
- Fixed the time input (`#local_time`) overflowing/cutting off on the right on narrow screens — mobile Safari sizes `input[type="time"]` by its native clock-widget content rather than respecting `width: 100%`. Added a targeted `input[type="time"] { -webkit-appearance: none; appearance: none; min-width: 0; }` rule so it honors full width like the other fields.

### iOS — `textSecondary` light-mode contrast fix (2026-09-07)
`textSecondary.colorset`'s light-mode value was `#B4B2A9`, insufficient contrast against the light background. Changed to `#6B6966` (darker grey). Dark-mode value unchanged at `#B4B2A9`.

### Settings page — `--text-secondary` light-mode contrast fix (2026-09-07)
`settings.html`'s `:root` (light mode) `--text-secondary` CSS variable updated from `#B4B2A9` to `#6B6966` to match the iOS `textSecondary` color fix above. Dark-mode value (inside the `prefers-color-scheme: dark` media query) unchanged at `#B4B2A9`.

### iOS — "Manage your data" section added to ReturningUserView (2026-09-07)
`ReturningUserView` gained a `Divider()`-separated section at the bottom of the form with two items: a `textSecondary` `.footnote` line ("To stop receiving messages, reply STOP to any text from us.") and an `accentGreenText` `.footnote` `Link` ("Request data deletion") that opens a `mailto:` URL to `motivatorapphelp@gmail.com` with subject "Data Deletion Request" and a body pre-filled with `vm.phone` (blank if the field is empty). Built via `URLComponents` (scheme `mailto`, path as the address, `subject`/`body` as query items) so special characters in the phone number are safely percent-encoded. Verified via `xcodebuild ... build` (BUILD SUCCEEDED).

Follow-up: when `vm.phone` is empty, the body now shows the placeholder "[enter your phone number here]" instead of pre-filling with an empty string.

### HELP SMS support email updated (2026-09-07)
`app.py`'s SMS `HELP` reply (`app.py:263`) referenced `support@motivator.app`, an address that isn't set up. Changed to `motivatorapphelp@gmail.com`. This was the only occurrence in the codebase.

### HELP handler no longer sends an app-level reply (2026-09-23)
`app.py`'s SMS `HELP` handler (`app.py:262-263`) now returns an empty TwiML response instead of composing its own message, matching the existing `STOP` handler's pattern. Twilio handles `HELP` natively via its keyword configuration, so the app-level reply was redundant — it fixed a double-response bug where users received two separate HELP replies (one from Twilio, one from the app). Checked `tests/test_sms_inbound.py` and the rest of `tests/` for a test asserting on the old HELP message text; none existed. Full suite re-run: 35 passed.

### render.yaml audit and requirements.txt cleanup (2026-07-07)
Audited `render.yaml` against the actual repo: every `buildCommand`/`startCommand` file reference and the `databases:`/`fromDatabase` name pairing were checked for existence and consistency.

- **Scheduler `startCommand` fixed** — was `python Motivator/run_scheduler.py`, a file that doesn't exist anywhere in the repo (the module is `Motivator/scheduler.py`, which has an `if __name__ == "__main__":` block and is already imported elsewhere as `Motivator.scheduler`). This would have made the `motivator-scheduler` worker fail to start on every deploy. Now `python -m Motivator.scheduler`.
- Web service's `gunicorn Motivator.app:app` target confirmed valid (`app = Flask(__name__)` at `app.py:53`).
- **`requirements.txt` — removed `APScheduler` and `PyJWT`**, both unused: grepped clean across `Motivator/`, `tests/`, `scripts/`, `migrations/`. `scheduler.py` implements its own polling loop rather than using APScheduler; settings tokens (`utils/tokens.py`) use `hashlib`/`secrets`, not JWT.

### iOS — TestFlight text truncation fix (2026-09-10)
Several `Text` elements were being clipped to one line in the TestFlight build despite no explicit `.lineLimit(1)` — SwiftUI's default layout was compressing them inside their parent `VStack`s. Added `.fixedSize(horizontal: false, vertical: true)` to force full vertical growth:
- `PhoneEntryView.swift` — `DeliveryTimePicker`'s disclaimer text below the delivery time picker.
- `PhoneEntryView.swift` — `ConsentCheckboxRow`'s TCPA disclosure text.
- `ReturningUserView.swift` — the status/error message `Text(vm.message)` (covers both the success message after requesting a settings link and error messages like the 30-minute rate-limit text); also added `.multilineTextAlignment(.center)` since it's centered in the layout.

Verified via `xcodebuild ... build` (BUILD SUCCEEDED).

### iOS — `PhoneEntryView` keyboard behavior fixes (2026-09-10)
- **Scrollable form** — the form's `VStack` is now wrapped in a `ScrollView` so the logo and bottom elements (submit button, settings-link prompt, status message) are no longer hidden behind the keyboard when a field is focused; the user can scroll to reach them.
- **Tap-to-dismiss keyboard** — an `.onTapGesture` on the `ScrollView` calls `resignFirstResponder` via `UIApplication.shared.sendAction`, dismissing the keyboard when tapping outside the phone number field. Required adding `import UIKit` to the file.

Verified via `xcodebuild ... build` (BUILD SUCCEEDED).

### iOS — "Wrong number? Start over" escape hatch (2026-09-30)
Previously nothing ever reset `hasSignedUp`, so a user who signed up with the wrong number was stuck on `ReturningUserView` (no back button) and could only recover by deleting and reinstalling the app. `PostSignupInfoView` and `ReturningUserView` now show a "Wrong number? Start over" button at the bottom of the screen, below the other content (after the `Spacer()`), styled as a plain `.footnote`/`textSecondary` link. Both take an `onStartOver` closure; `ContentView.startOver()` sets `hasSignedUp = false` (via `@AppStorage`, i.e. UserDefaults), clears `justSignedUpPhone` and `showReturningUser`, and routes back to `PhoneEntryView`. `ReturningUserView`'s `onStartOver` is optional and is only passed on the `hasSignedUp` path. The link-triggered path (`showReturningUser`) already has a Back button and no signup to undo. Client-side only: the wrong number stays registered on the backend and keeps getting texts until it replies STOP or support deletes it. Verified via `xcodebuild ... build` (BUILD SUCCEEDED).

### iOS — `PostSignupInfoView` phone field cursor tint (2026-10-10)
The 2026-09-05 system-blue accent pass added `.tint(.textPrimary)` to the phone `TextField` on `PhoneEntryView` and `ReturningUserView` but missed `PostSignupInfoView`, which has its own `TextField` bound to `settingsVM.phone`. Added `.tint(.textPrimary)` there so the cursor matches the text color. Verified via `xcodebuild ... build` (BUILD SUCCEEDED).

### Backend — reviewer demo mode (2026-11-26)
Lets an app-store reviewer exercise signup and the settings page without any real SMS. The reviewer signs up with the demo number in the normal form. Spec: SPEC.md §12.

- **Env vars** — `DEMO_PHONE` (default `+15555550100`) and `DEMO_SETTINGS_TOKEN` (no default). Demo mode is enabled only when `DEMO_SETTINGS_TOKEN` is non-empty; otherwise every demo code path is inert. Read at call time via `utils/demo.py` (`demo_enabled`, `demo_phone`, `is_demo_phone`, `is_demo_token`). Token comparison uses `hmac.compare_digest` on UTF-8 bytes (non-ASCII input can't raise).
- **`POST /submit`** — after the normal validation (consent, phone, timezone, `local_time` — all still enforced), a normalized phone equal to `DEMO_PHONE` goes to `_submit_demo()`: creates the user if missing (`opted_in=true`, submitted `local_time`/`timezone`), otherwise updates `local_time`/`timezone`. Returns 201 either way. No SMS, no compliance message (`received_compliance` set true), no EventLog row.
- **`POST /request-settings-link`** — superseded 2026-12-18, see the "in-app demo settings link" entry below.
- **`GET /settings`, `GET /api/settings`, `POST /settings`** — an incoming token that matches `DEMO_SETTINGS_TOKEN` is treated as valid for the `DEMO_PHONE` user: never expired, never marked used (no `SettingsToken` row is created or touched). `POST` updates that user's `local_time`/`timezone` as normal. If the demo user doesn't exist yet, the response is the standard "User not found" error. Non-matching tokens go through the normal hashed-token path unchanged.
- **Scheduler** — the due-user query moved out of the loop into `select_due_users()` (`scheduler.py`), which excludes `DEMO_PHONE`; `send_users()` (`send_quotes.py`) also skips it as a second layer.
- **Deployment note**: `DEMO_SETTINGS_TOKEN`/`DEMO_PHONE` must be set on **both** the web service and the `motivator-scheduler` worker (separate Render services). `render.yaml` was not changed. If the token is later unset, demo mode turns off entirely, including the scheduler exclusion, so an existing demo user would be treated as an ordinary user (and the fake 555 number would fail to send) — delete the demo user when retiring demo mode.
- **Tests** — `tests/test_demo_mode.py`, 32 tests: demo signup create/update/repeat/formatted phone/consent still required/custom `DEMO_PHONE`; no SMS; settings-link no-SMS/no-token/not-rate-limited and identical to unknown-phone response; demo token on all three settings routes (valid, reusable, never marked used, missing demo user, wrong token rejected); non-demo users unaffected (signup still sends compliance SMS and rejects duplicates, settings link still sent, normal tokens still single-use and expiring, other users' preferences untouched by demo POSTs); scheduler exclusion; and demo fully off when `DEMO_SETTINGS_TOKEN` is unset or empty (demo phone behaves like any user, static token rejected everywhere). Full suite: 67 passed (35 existing + 32 new).

### Backend + iOS — in-app demo settings link (2026-12-18)
Apple's reviewer entered the demo number, tapped "Get settings link" in the app, and nothing arrived (demo mode sends no SMS; the review notes said to open the link in Safari, which was missed). The in-app button now works for the demo number. **Requires a new iOS build (build 6) and a backend deploy.**

- **Backend** — `POST /request-settings-link`, when demo mode is on and the phone is `DEMO_PHONE`: creates the demo user if missing (`opted_in=true`, `local_time` 09:00, `America/New_York`, `received_compliance=true`; an existing user is left untouched), then returns `{"status": "ok", "message": ..., "demo_settings_link": "<BASE_URL>/settings?token=<DEMO_SETTINGS_TOKEN>"}` (token URL-encoded). Still no SMS, no `SettingsToken` row, no rate limit. Every other phone — and the demo phone when `DEMO_SETTINGS_TOKEN` is unset — gets the unchanged generic response with no link. SPEC §4/§9 "never in the response" now note this one exception.
- **iOS** — `APIClient.postJSONReturningData` added (returns the 2xx body); `postJSON` now delegates to it with identical behavior, so `PhoneEntryViewModel` is untouched. `SettingsLinkResponse` (decodes `demo_settings_link`) added back to `APIModels.swift`. `SettingsLinkViewModel` gets `demoSettingsLink: URL?`, set only if the link is http(s) on the same host as `APIEndpoints.baseURL` (otherwise ignored, normal message shown). New `Views/DemoSettingsLinkView.swift` ("Demo mode: tap to open your settings page", a `Link`, width-capped at 480pt for iPad) is shown on both `ReturningUserView` and `PostSignupInfoView`.
- **Tests** — `tests/test_demo_mode.py`: replaced the "demo response matches unknown phone" test with: demo phone returns the link; creates the missing user (09:00 / New York, no SMS) without resetting an existing one; link opens the settings page (200); formatted phone works; registered and unknown non-demo phones never get a link or the token; demo off returns no link, creates no user, and sends the real SMS. Full suite: 72 passed.
- **Verified**: `xcodebuild` for generic iOS Simulator — BUILD SUCCEEDED (the target already supports iPad, device family 1,2,7). Not exercised on a simulator/device against the live backend; the iPad layout is a width cap on the new control only.

---

## Remaining pre-launch items

- **Admin add-user removal** — per SPEC.md §11.1, add-user functionality must be removed from the admin panel before launch (delete, quotes management, and log viewing remain in scope).

---

## Post-launch cleanup

- **`POST /submit` rate limiting** — accepted residual risk from the security audit (see above); revisit post-launch with IP-based throttling or a signup CAPTCHA.
- **Remove legacy `User.time` column** — write-only field set in `user_service.py::create_user()`; nothing in the codebase reads it back. Predates `local_time`/`timezone` and was only kept "for compatibility during migration" (see `models.py`). Drop the column and the assignment once confirmed nothing external depends on it.
- **Rate limiting on inbound SMS webhook (`POST /sms/inbound`)** — no explicit per-number throttle on the handler itself, so rapid START/STOP cycling isn't blocked at that layer. Current mitigation: the 30-minute settings-link token window blocks settings-link spam specifically, and Twilio rate limits webhook calls generally, but neither constrains STOP/START toggling directly. Add a per-number throttle post-launch.

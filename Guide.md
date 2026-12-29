# Fern operating guide

## Local demonstration
Use Python 3.10+ with system time zone data. Double-click Start Fern.command on Mac or run python3 desk.py from this folder. Open http://127.0.0.1:8765 and use fictional information. No package installation required. Stop with Control-C. Run python3 -B check.py for isolated tests.

Choose Vaccination, then enter Bean, Alice, 2025550123, one and yes separately. Check Schedule, move the appointment and switch clinics. Try “cancel” or “emergency” and review Follow-ups. Demo transfers are simulated. Patients is a view of booking records. Data persists locally in sample.sqlite. Never publish demo mode.

## Private Twilio sandbox
Use a separate instance with a dedicated test number. Provide the following environment variables through a secret manager. No secrets belong in source control.
- BASE is the exact external HTTPS origin, without a path.
- TWILIO_TOKEN is the owning account auth token.
- CLINICS is a JSON object as illustrated below. Replace every sample value. Generate a different random key per location with python3 -c "import secrets; print(secrets.token_urlsafe(32))". Use distinct reachable, clinic-approved destination lines that never forward back to Fern.
- PORT defaults to 8765. DB defaults to clinic.sqlite. Use an absolute protected persistent path for a hosted instance.

~~~json
{"oak":{"name":"Sample Vet","zone":"America/New_York","address":"18 Oak Lane","key":"REPLACE","number":"+12025550100","staff":"+12025550101","urgent":"+12025550102"}}
~~~

Add a sibling entry for each clinic. Restart after changes. Run python3 desk.py behind an HTTPS reverse proxy. Expose only POST /voice/ followed by a numeric step to Twilio, preserve form data and X-Twilio-Signature, enforce body and rate limits. Keep the dashboard and /api behind private staff access. Enter clinic ID and key in the dashboard. Refresh to see new events. Set the Twilio number incoming voice webhook to BASE/voice/0 using HTTP POST. Configure independent fallback routing for service outages. See [Gather](https://www.twilio.com/docs/voice/twiml/gather) and [request validation](https://www.twilio.com/docs/usage/security#validating-requests). Test call, silence, transfer failure, noisy names, urgent interruption and retry with authorized test recipients before forwarding traffic.

Twilio provides speech recognition and synthesized prompts. Local rules handle intent by default. ENABLE_AI=1 plus OPENAI_API_KEY enables optional model classification of the first request, which sends that text to OpenAI. Confirm data processing terms first. No model makes calendar changes directly. AI failure falls back to staff. Optional remote classification was not tested. Network calls during a write transaction limit concurrency.

## Limits before real clients
This is pilot software. Fixed weekday 9–5 local hours, hourly starts, one calendar per clinic, no holidays, no practice software sync. Only offer dedicated slots. Caller ID is unverified. Staff must verify identity before changes. The callback queue includes transfer attempts even when answered. No automated outbound messages, reminders, subscription billing or individual staff accounts.

Keyword routing can miss emergencies or trigger on ordinary speech. No diagnosis or medical advice. Have a veterinarian approve scripts and escalation coverage. Add live monitoring and failover. Replace the development HTTP server and shared keys with managed hosting and individual access controls. Add scheduling exceptions, scoped audit trails, retention and deletion jobs, encryption at rest, backups, restore tests and load tests. SQLite stores contact data, utterance excerpts and response XML indefinitely. Review privacy, caller disclosure and consent requirements for the service area. Keep traffic synthetic until these controls and end-to-end telephony tests are complete.

# Google Calendar real invite-sending — one-time setup

Phase 6 ships with the full "Schedule meeting" feature wired into the
Message Center: AI detects an agreed meeting time in a lead conversation,
staff review/edit the date & time, and click **Send Invite**. Until the
three environment variables below are set, every invite attempt runs in
**STUB MODE** — `calendar_client.py` logs exactly what it would have sent
and the UI shows a clear amber "not actually sent yet" banner, but it
never calls Google and never claims success. No code change is needed to
turn on real sending — only these env vars.

## Why this step exists

Use the Google account that PEGTech authorizes to create meeting events.
This setup uses an OAuth 2.0 client and a server-side refresh token, granted
by an account owner in a browser. Avoid putting account addresses or tokens
in source control, logs, or public documentation.

## Steps

1. **Create a Google Cloud project** (free) at
   [console.cloud.google.com](https://console.cloud.google.com/).
2. **Enable the Google Calendar API** for that project: APIs & Services →
   Library → search "Google Calendar API" → Enable.
3. **Configure the OAuth consent screen** (APIs & Services → OAuth
   consent screen): choose the appropriate user type, fill in the app name
   (e.g. "PEGTech Platform"), and add the authorizing account as a test user
   if the app remains in testing mode. Calendar scopes are not covered by
   Google's basic-profile exception: refresh tokens issued to external test
   users expire after seven days. Before relying on ongoing access, publish
   the OAuth app and complete any verification Google requires. See
   [Google's testing-mode guidance](https://support.google.com/cloud/answer/15549945?hl=en).
4. **Create OAuth credentials** (APIs & Services → Credentials → Create
   Credentials → OAuth client ID): Application type "Desktop app" is
   simplest for a one-time manual authorization. Download the Client ID
   and Client Secret.
5. **Get a refresh token** — the one slightly fiddly step. Easiest option:
   use Google's [OAuth 2.0 Playground](https://developers.google.com/oauthplayground/):
   - Click the gear icon (top right) → check "Use your own OAuth
     credentials" → paste your Client ID and Client Secret.
   - In Step 1, request the narrow scope
     `https://www.googleapis.com/auth/calendar.events.owned`, click
     "Authorize APIs", sign in with the Google account that should create
     invites, and approve. This scope permits access to events on calendars
     the account owns; see [Google's Calendar scope reference](https://developers.google.com/workspace/calendar/api/auth).
     Do not use the broader `https://www.googleapis.com/auth/calendar` scope
     for this integration. Previously issued refresh tokens retain the
     permissions granted at authorization; revoke and replace any token
     authorized with broader access.
   - In Step 2, click "Exchange authorization code for tokens" — copy the
     **Refresh token** shown.
6. **Set the three environment variables** on the Railway deployment (or
   wherever this API runs):
   - `GOOGLE_CALENDAR_CLIENT_ID`
   - `GOOGLE_CALENDAR_CLIENT_SECRET`
   - `GOOGLE_CALENDAR_REFRESH_TOKEN`
7. Restart the service so it picks up the new environment variables.
   `calendar_client.calendar_configured()` will then return `True`. A
   successful **Send Invite** action creates a Google Calendar event and
   requests attendee updates with `sendUpdates=all`; the API response does
   not prove that an invitation reached the attendee's inbox.

## Verifying it worked

Send a test invite to an address you control from a test lead in the
Leads page. Confirm that the event appears in the connected Google
Calendar and inspect Google's attendee notification behavior. The Message
Center should show that an event was created and provide a **View event**
link. Email delivery remains subject to Google and recipient mail settings.

## Swapping to a different account later

To use a different Google account, repeat steps 4–6 with that account
signed in at step 5 and store the resulting credentials securely. No code
change is needed.

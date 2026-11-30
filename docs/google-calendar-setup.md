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

The connected Google account for this project (`ellaniswell@gmail.com`,
or whichever account you choose) is a **personal Gmail account**, not a
Google Workspace account. Personal accounts can't use a service account
with domain-wide delegation, so the app needs its own OAuth 2.0 client
and a stored refresh token — a one-time authorization, done once by a
human in a browser.

## Steps

1. **Create a Google Cloud project** (free) at
   [console.cloud.google.com](https://console.cloud.google.com/).
2. **Enable the Google Calendar API** for that project: APIs & Services →
   Library → search "Google Calendar API" → Enable.
3. **Configure the OAuth consent screen** (APIs & Services → OAuth
   consent screen): choose "External", fill in the app name (e.g.
   "PEGTech Platform"), and add your own Google account as a test user
   (this keeps it in testing mode, which is fine — testing-mode tokens
   work indefinitely for test users and don't need Google's app review).
4. **Create OAuth credentials** (APIs & Services → Credentials → Create
   Credentials → OAuth client ID): Application type "Desktop app" is
   simplest for a one-time manual authorization. Download the Client ID
   and Client Secret.
5. **Get a refresh token** — the one slightly fiddly step. Easiest option:
   use Google's [OAuth 2.0 Playground](https://developers.google.com/oauthplayground/):
   - Click the gear icon (top right) → check "Use your own OAuth
     credentials" → paste your Client ID and Client Secret.
   - In Step 1, scope `https://www.googleapis.com/auth/calendar`, click
     "Authorize APIs", sign in with the Google account that should send
     invites, and approve.
   - In Step 2, click "Exchange authorization code for tokens" — copy the
     **Refresh token** shown.
6. **Set the three environment variables** on the Railway deployment (or
   wherever this API runs):
   - `GOOGLE_CALENDAR_CLIENT_ID`
   - `GOOGLE_CALENDAR_CLIENT_SECRET`
   - `GOOGLE_CALENDAR_REFRESH_TOKEN`
7. Redeploy (or just restart the service so it picks up the new env
   vars). `calendar_client.calendar_configured()` will now return `True`,
   and the next "Send Invite" click will create a real event — Google
   emails the lead a proper `.ics` invite automatically because every
   send uses `sendUpdates=all`.

## Verifying it worked

Send a test invite to your own email address from a test lead in the
Leads page. You should receive a real Google Calendar invite email
within a minute, and the Message Center's result banner should switch
from the amber "not actually sent" stub message to a green "Invite sent"
confirmation with a "View event" link.

## Swapping to a different account later

If PEGTech later sets up a dedicated `@pegtech.co` Google Workspace
account, just repeat steps 4–6 with that account signed in at step 5 —
nothing else in the code needs to change.

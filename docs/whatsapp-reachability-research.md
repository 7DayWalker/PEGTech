# Research checklist: only add leads with WhatsApp evidence

Since PEGTech's cold outreach right now runs over WhatsApp with no paid Meta
Ads behind it, every research hour is wasted if it goes into a business that
was never reachable on WhatsApp in the first place. Meta's Cloud API gives no
way to check that before sending — so the check has to happen during
research, before a lead ever gets added to the import sheet.

## While researching a lead, look for one of these (in order of strength)

1. **Confirm it yourself (strongest — "Verified"):**
   Open `https://wa.me/<countrycode><number>` (digits only, no `+`, spaces,
   or leading `0`) in a browser.
   - A chat screen opens → the number is on WhatsApp. Mark **Verified**.
   - WhatsApp says the number isn't registered / the link is invalid →
     don't add this lead on WhatsApp evidence alone; try email instead, or
     skip it for this channel.
   - This is free, instant, one number at a time, and doesn't message
     anyone or add them to your contacts.

2. **Found evidence, not personally confirmed ("Claimed"):**
   - Their Google Business Profile has a **"Message"** button, or lists a
     WhatsApp contact method.
   - Their website has a WhatsApp floating button, footer icon, or
     "Chat with us on WhatsApp" link.
   - A directory listing (Yelp, Yellow Pages, a local business group)
     explicitly shows a WhatsApp number.
   - Mark **Claimed** and note where you saw it — still useful, just a
     softer signal than a personal wa.me confirmation.

3. **Nothing found ("None"):**
   - No WhatsApp mentioned anywhere, only a bare phone/landline number.
   - Still add the lead if you have a phone or email for them (don't throw
     away otherwise-good research), but mark it **None** so it's flagged
     on import — try email first, or hold off on WhatsApp cold outreach
     until it's actually checked.

## Add it to your research sheet

Add two columns to whatever sheet you're already using before uploading via
**Import → Download a starter template** on the Leads page:

| Column name | What goes in it |
|---|---|
| `WhatsApp Confidence` | `Verified`, `Claimed`, or leave blank/`None` |
| `WhatsApp Evidence` | Short note: `Confirmed via wa.me link`, `GBP Message button`, `Website WhatsApp icon`, etc. |

The import matches header spellings loosely — `WhatsApp Verified`, `On
WhatsApp`, `WA Status` etc. all map to the same field.

## What happens on import

- Rows with a phone number but no WhatsApp evidence still get imported
  (so you don't lose otherwise-good research) — but the import result shows
  a warning per row, and the Leads board/list shows a small grey "?" icon
  next to the phone number so staff know to double-check before a WhatsApp
  send.
- `Verified` leads show a green check icon; `Claimed` leads show an amber
  "?" icon.
- Once an actual WhatsApp send happens, the system's own post-send tracking
  takes over — a real "Message Undeliverable" response flags the lead with
  a red "Not on WhatsApp?" badge regardless of what the research said,
  since a live send attempt is always the stronger signal.
- The AI lead-scoring pass also now factors this in: a lead with no
  WhatsApp evidence scores lower than an otherwise-identical lead with a
  verified number, since the primary contact channel may simply not work.

## Why not just reject unverified rows outright

A phone-only or email-only lead without WhatsApp evidence can still convert
over another channel, and research time already spent on it has value.
Flagging keeps it visible without throwing away otherwise-usable data —
tell us if you'd rather the import hard-reject rows instead.

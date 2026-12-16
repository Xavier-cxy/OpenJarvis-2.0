# Text and call — free options and setup

## What is implemented

**Messages (iMessage)** — free for iMessage. Jarvis uses an AppleScript `on run argv` handler so the number and text are passed as arguments, not interpolated into source. The recipient must already be a Messages buddy. SMS through Messages Relay may use your carrier plan; that cost is not controlled by Jarvis, so treat SMS as possibly billable.

Setup:
1. Sign in to Messages on this Mac.
2. Add the number to Contacts and confirm it appears in Messages.
3. First time: allow **Automation → Messages** for the app or terminal running `start-ui-v2.sh` (System Settings → Privacy & Security → Automation).
4. In Settings → Text and call: add the number, mark "This is my number" if true, then click **Verify**. Every outbound text asks for approval unless you enable a standing rule **only** for your own verified number.

**FaceTime audio** — free. Jarvis opens `facetime:<number>`; you still confirm the call in FaceTime. No caller-ID spoofing: the call comes from your own FaceTime account. Same approval rule as texts. FaceTime must be signed in.

## What is reported but not implemented

| Option | Cost | Limits | Credentials needed |
|---|---|---|---|
| Twilio trial | 30-day free trial: 100 SMS, 75 voice minutes, 3,000 emails | Only verified recipients (max 5); custom message bodies not allowed in trial; 50 SMS/day; messages prefixed "Sent from a Twilio Trial account"; expires in 30 days then paid | Twilio account + verified numbers |
| Telegram bot | Free Bot API | Recipient must start the bot first; free broadcast up to 30 messages/second | Bot token from @BotFather + chat ID |
| Slack bot (`phone/slack.py`) | Free tier | Owner-only DM; this is chat, not phone/SMS | `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`, `JARVIS_SLACK_OWNER` |

Twilio, Telegram and Slack are **not wired in**: they need accounts or tokens you have not supplied, and Twilio stops being free after the trial. Nothing was purchased.

## Safety rules enforced in code

- Only numbers you add and personally mark verified can be contacted.
- No third party is contacted by default: `approved` must be true, except a standing rule that is only permitted on your own verified number.
- Messages to anyone other than your own number start with "This is Jarvis, an AI assistant."
- Every attempt, approval, denial, failure and standing-rule change is logged to `ui_v2/data/comms.log`.
- No caller-ID spoofing or number masking is implemented.

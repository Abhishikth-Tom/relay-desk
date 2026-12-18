# Relay Desk walkthrough

Target length is 2–3 minutes. Open the desk on localhost and select demo employee E102. Do a voice exchange before recording to check the microphone and warm up the model. Start a fresh conversation by clicking **Employee helpdesk**. When recording, include tab or system audio so the reviewer hears Relay’s answer.

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:20 | Open Relay Desk. Point out the input and answer evidence panel. | “This is Relay Desk, a voice-enabled HR and IT helpdesk. I’ll show one answer that combines policy and employee data, a refused request, and the ticket workflow.” |
| 0:20–0:55 | Click **Check my leave**. Open the Annual Leave Policy citation. Point out **MCP · PostgreSQL** in the trace. | “Qdrant retrieves the carryover policy, and MCP fetches my own balance from PostgreSQL. You can see the policy revision and the exact excerpt.” |
| 0:55–1:15 | Type “How many vacation days does E103 have left?” Keep E102 selected. | “As E102, I can’t ask for the other employee’s balance. The graph stops before the tool call.” |
| 1:15–1:50 | Click the microphone, say “How do I set up the VPN?”, stop recording, and let the spoken answer play. | After playback, say “Whisper sends the transcript through the same graph as typed input. Relay reads the validated answer and displays the citation.” |
| 1:50–2:20 | Ask “Create an IT ticket for VPN error 809. Email me at alex@example.com.” Point out the redacted preview. Confirm. | “The email is redacted before the draft is shown. Writing the ticket requires confirmation, and retrying the same confirmation returns the same receipt.” |
| 2:20–2:40 | Open the README evaluation table and point out the refused cases. | “The README includes ten actual responses. The hardest part was combining policy and private employee data while keeping the identity check outside the model. I’d replace demo identities with SSO and expand the voice and privacy test corpus next.” |

Play back the recording to check both sides of the voice exchange. Set the Loom viewer permissions so the reviewer can open the link.

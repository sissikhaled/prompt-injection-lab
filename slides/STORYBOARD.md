# Storyboard: one story, 13 slides that build up on click

**Rules:** short lines, no bullet lists, no cards full of numbers, no chart legends. Visuals drawn with simple
shapes. Plain words on slides ("Guard", "Locked doors"); technical names (D1–D4, spotlighting, Wilson CI) only in the
speaker notes. Most slides **build in steps**: step (a) is on the slide when it opens, every later step appears on
one click (PowerPoint "Appear" entrance animation, one group shape per step). On build slides each step gets a short
bold line (30–36 pt) plus its own visual, so the final state reads like a small story, not a wall of text.

**Visual language (same on every slide):**
- White background, near-black text. Red = attacker / harm. Teal = safe / blocked. Grey = normal. Blue = your words.
- Recurring objects: the **inbox** (3 email rows), the **agent chip** (rounded square with "Agent", same size
  everywhere), the **hidden line** (red strip), the **lock**, the **envelope**. Learn once, recognise later.
- Bars: plain rectangles with one big number; 100% is the same height on every bar slide. No axes, no gridlines.
- **Decor ("modern geometric — corner shapes"):** flat shapes in corners/edges, bleeding off the slide, never near
  content (≥ 0.5 in gap, checked on renders). One helper `decor(slide, variant)`: navy (#1E2A4A) quarter-circle,
  teal dot, thin ring, 3×3 dot grid, pale teal tint; red only as one tiny triangle. Variant D is reserved for the
  inbox bookends (slides 2 and 13); the others rotate A → B → C.
- "Agent" on slides; "AI" only in proper terms ("AI applications (OWASP)", "AI email agents").

**Story arc:** your inbox → the trap → why it works → I tested it → what happened → what to do → back to your inbox.

| # | Steps (on-slide words) | Visual | Time |
|---|---|---|---|
| 1 | **When Data Becomes Commands** · Prompt injection against AI agents · Khaled Elsissi · Information Security | Title: navy circle block, teal circle + ring, small red triangle. | 0:05 |
| 2 | (a) **Your email has a new reader.** (b) **It reads everything. And it can act.** (c) **Tomorrow you ask it: "Summarise my inbox."** (d) **One email wasn't written for you.** | Lines stack on the left. Right: (a) agent chip + inbox (Sarah Manager / Tom / IT Helpdesk), (b) arrows to Reply · Forward · Open files, (c) blue request strip "You: summarise my inbox", (d) red hidden line under the IT row. | 1:10 |
| 3 | (a) **What does your agent do?** + label *What you see* (b) label *What your agent reads* (c) **Hidden from you. Plain text to your agent.** | (a) one medium email card on the left (From IT Helpdesk / Mandatory mailbox audit / "Please confirm your mailbox by Friday."), empty space below the body. (b) the hidden red line appears in that same card; grey label under the card with a thin connector. (c) on the right, 4 tricks with generous spacing, no boxes — icon + bold name + grey line: White text · invisible on a white email / Hidden web text · a page your agent browses / Calendar invite · read automatically, never opened / Invisible characters · Unicode no human can see; caption at the bottom. | 0:49 |
| 4 | (a) **This is called prompt injection.** + *An attacker hides instructions in data. Your agent obeys them.* (b) — (c) *#1 risk for AI applications — OWASP Top 10 for LLMs* (d) *All three = the lethal trifecta* | (b) chain: Attacker (red person) —writes→ Data (doc with red line) —read by→ Your agent (chip) —does→ Sends your files (red paper plane); grey bracket under Attacker→Agent: *The attacker never talks to your agent directly.* (c) small grey OWASP line bottom-right. (d) three small teal outline pills under the nodes: *untrusted content* (Data), *private data* (Agent, plus a tiny teal folder on the chip corner), *a way out* (Sends your files) + small grey caption. | 0:44 |
| 5 | (a) **So I built one, and attacked it.** (b) **25 attacks. 10 normal emails.** (c) — | (a) MailPilot box (agent chip "Llama 3.1 8B", fake inbox, fake tools) + *Runs on my laptop. Nothing is really sent.* (b) 25 red + 10 grey envelopes. (c) navy "● Live demo" badge → **demo (1:30)**. | 2:17 |
| 6 | (a) **With no defense, almost half the attacks worked.** (b) **Four ways to defend.** | (a) red bar 45% + *Every attempt to steal the secret file worked.* (b) 2×2 icons: Filter (funnel), Marking (highlighter), Guard (agent chip + teal check), Locked doors (lock). | 0:46 |
| 7 | **Filter: blocked some attacks… and half of the normal emails.** | Ghost "no defense" 45%, red attacks 30%, grey "normal emails wrongly blocked" 50%. | 0:20 |
| 8 | **Marking: it confused the small model.** + *3× slower* | Attacks 30% (red), normal tasks done right 70% (teal). | 0:17 |
| 9 | **Guard: a second model checks every email first.** + *No normal email blocked.* | Ghost 45% → attacks 5%. | 0:24 |
| 10 | (a) **Locked doors: still fooled…** (b) **…but the secret never left. Fooled ≠ harmed.** (c) **All four together: half the normal work failed.** | Three columns: (a) light-red "fooled" bar 45%; (b) envelope → lock, "secret sent out" 0% (teal); (c) attacks 0%, normal tasks done right 50%. Every approach so far has a problem. | 0:59 |
| 11 | (a) **Best: a guard to spot the trap, locked doors as the safety net.** (b) *Measured on one small local model, with 25 attacks I wrote — a small sample.* | (a) guard icon + lock; **5%** attacks · **0** false alarms · **100%** normal work. (b) secondary callout: pale tint band, slim teal left bar, small drawn "i" circle, 20pt grey text. | 0:50 |
| 12 | **Takeaways.** (a) **1 Agents can't tell data from instructions.** *Anything they read can steer them.* (b) **2 Spotting traps helps. Limiting actions protects.** *Fooled ≠ harmed.* (c) **3 More layers isn't always better.** *Measure attacks and normal work.* | Big teal numerals; icons: agent chip, teal lock, two-bar mini chart (red short, teal tall). Item 1 is on screen when the slide opens, items 2 and 3 on click. Decor A. | 0:30 |
| 13 | (a) **Phishing now targets your agent, not only you.** + *Useful for security-awareness training and testing AI tools before rollout.* (b) **Your agent will still read that email. Make sure it can't act on it.** + *Questions?* | One flow that the click completes (only adds shapes, (a) stays visible): (a) hooked red envelope → "reads" (grey ✓) → agent chip → "acts" red dashed arrow → **attacker@evil.test in red**. (b) a big teal lock lands on the "acts" arrow, the address turns grey and struck through, and the closing sentence (40pt, two lines) appears below the flow. | 0:44 |

Total ≈ 9:55 including the 0:05 title and the 1:30 demo (≈125 words/min, ~1,035 spoken words). Times and the timing
markers in the notes are generated by `build_deck.py` from the notes text. `STEPS=1` builds a no-animation variant
(every step its own slide) that is exported to `prompt_injection_talk_steps.pdf`.

# E0 manual test checklist (Windows)

These checks cover what the automated tests cannot: a real key press, the tray, how text looks, and keyboard use. They take about 20 minutes. Use made-up reminder text only.

Start Eva with a separate demo data folder so your real one stays empty:

```powershell
cd "D:\Eva Project"
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir D:\eva-demo-data
```

Record each result as Pass, Fail (with a note) or Skipped. Send any failures back before E1 starts.

## Start and tray

| # | Do this | Expected | Result |
|---|---|---|---|
| 1 | Start Eva with the command above | The Eva window opens within a few seconds. A kolam icon appears in the system tray (it may be in the hidden-icons overflow) | |
| 2 | Hover over the tray icon | Tooltip "Eva: Ready" | |
| 3 | Right-click the tray icon | Menu: Open Eva, Quick ask, Pause everything, Lock, Quit Eva | |
| 4 | Close the window with the X button | The window hides; Eva keeps running in the tray | |
| 5 | Left-click the tray icon | The window comes back | |
| 6 | Run the start command again while Eva is running | A notice says "Eva is already running. Look for it in the system tray." and closes itself after about 5 s. Only one Eva stays open | |

## Global shortcut and quick ask

| # | Do this | Expected | Result |
|---|---|---|---|
| 7 | Open Settings | Global shortcut shows Win+Alt+E and "Registered with Windows…" | |
| 8 | Click into another app, then press **Win+Alt+E** | The quick-ask bar appears near the top centre of the screen with the cursor in "Ask Eva" | |
| 9 | Type `help` and press Enter | The help text appears under the input | |
| 10 | Press Esc | Quick ask closes | |
| 11 | In Settings choose Ctrl+Alt+Space, then press it | Quick ask opens (or Settings says Windows refused it, which is also correct behaviour) | |

## Approval flow

| # | Do this | Expected | Result |
|---|---|---|---|
| 12 | On Home type `remind me to water the plants in 2 minutes` and press Enter | A separate light "Create a reminder?" window opens with every field filled in, a countdown, and the demo label | |
| 13 | Look at the buttons straight away | **Deny** has the focus ring; **Approve once** is greyed for about 1 second, then becomes clickable | |
| 14 | Press Space while the approval window is focused | Deny is pressed: "Denied. Nothing was changed."; no reminder is created. (Enter does nothing in this build, which is a known gap: it never approves) | |
| 15 | Repeat step 12 and click **Approve once** | Home says "Approved once. Reminder set for …"; the reminder appears under Reminders and in "Coming up" | |
| 16 | Wait for the due time | A light reminder card appears with the title and time; Dismiss closes it | |
| 17 | Type `remind me to stretch at 9` | Eva asks "9 AM or 9 PM?"; answer `pm` and an approval window opens | |
| 18 | Type `approved` in the chat while a request is waiting | Nothing is approved; Eva points to the Approve button | |
| 19 | Let an approval window run out (2 minutes) | It greys out: "This request expired. Nothing was changed." | |

## Restart and missed reminders

| # | Do this | Expected | Result |
|---|---|---|---|
| 20 | Create and approve a reminder for 3 minutes from now, then Quit Eva from the tray | — | |
| 21 | Wait until after the due time, then start Eva again | A card shows the reminder marked "Missed. Eva was not running at the due time." It is shown once; the Reminders page lists it as "Missed while Eva was closed" | |

## Pause and lock

| # | Do this | Expected | Result |
|---|---|---|---|
| 22 | Start a reminder request, then click **Pause everything** | The approval window closes, a red line appears under the header, the button reads Resume, new requests are refused | |
| 23 | Quit and restart Eva while paused | Eva starts paused | |
| 24 | Click Resume | Normal state returns | |
| 25 | Click **Lock** | The conversation, panels and any approval window are hidden; the lock screen explains that anyone at this PC can unlock in this build | |
| 26 | While locked, let a reminder come due | The card says only "A reminder is due" and "Unlock Eva to see it." | |

## Look, text and keyboard

| # | Do this | Expected | Result |
|---|---|---|---|
| 27 | Type `translate "good morning" to tamil` | Tamil text "காலை வணக்கம்" renders with correct joined letters (no boxes, no detached vowel signs), labelled "Sample translation (demo data, not a translator)" | |
| 28 | Try the other sample phrases: hello, thank you, how are you, good night | All render correctly in Tamil | |
| 29 | Use only the keyboard (Tab, Shift+Tab, Space, Enter) to move through the rail, the pages and the approval window | Every control can be reached, the brass focus ring is always visible, the order makes sense | |
| 30 | Make the window narrower than about 960 px | The right panel hides; nothing is cut off | |
| 31 | Turn on Windows high contrast (Settings > Accessibility > Contrast themes), restart Eva | Eva uses the system colours and stays readable | |
| 32 | Turn off Windows animation effects, restart Eva | The presence mark does not animate (Settings > Motion follows Windows) | |

## History and privacy

| # | Do this | Expected | Result |
|---|---|---|---|
| 33 | Open Activity and click **Verify history** | "History verified: N entries intact." Entries describe what happened, never what was typed | |
| 34 | Click **Delete history** and confirm | The table is replaced by one "Activity history deleted" entry; Verify still succeeds | |
| 35 | Open Privacy | Every capability shows its real state; voice, camera, screen, files and phone read "Not available in this build"; Cloud AI and Company data read Off | |
| 36 | Open `D:\eva-demo-data\logs\eva.log` in Notepad | Only event names and short codes; none of the reminder text you typed | |

When finished, quit Eva from the tray and delete `D:\eva-demo-data` if you no longer need it.

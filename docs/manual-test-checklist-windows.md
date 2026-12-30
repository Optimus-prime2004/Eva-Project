# Manual test checklist (Windows): E0 to E5

These checks cover what the automated tests cannot: a real key press, the tray, how things look, and keyboard use. They take about 30 minutes. Use made-up reminder text only.

Items 1 to 65 use a demo folder, which has made-up reminders and no real authentication. **Part E1a at the end uses a normal folder and your own Windows Hello.** If you only have ten minutes, do that part.

```powershell
cd "D:\Eva Project"
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -Demo -DataDir D:\eva-e1a-demo
```

Use a new folder: one from an earlier version counts as a normal folder, and a demo refuses it.

Record each result as Pass, Fail (with a note) or Skipped. Items marked **(E0.1)** or **(E0.2)** are new or changed in that refinement. Item 15 matters most: no automated test may press real keys.

## Welcome, start and tray

| # | Do this | Expected | Result |
|---|---|---|---|
| 1 | Start Eva with the command above (empty folder) | The window opens in about a second, followed by "Welcome to Eva". The orb icon appears in the system tray (it may be in the hidden-icons overflow). No small empty windows flash on screen first **(E0.1)** | |
| 2 | Step through the welcome: pick Light, type a name such as `Asha`, then finish | The theme changes at once; Home greets you by that name **(E0.1)** | |
| 3 | Hover over the tray icon | Tooltip "Eva: Ready" | |
| 4 | Right-click the tray icon | Menu: Open Eva, Quick ask, Pause everything, Lock, Quit Eva | |
| 5 | Close the window with the X button | The window hides; Eva keeps running in the tray | |
| 6 | Left-click the tray icon | The window comes back | |
| 7 | Run the start command again while Eva is running | A notice says "Eva is already running. Look for it in the system tray." and closes itself after about 5 s. Only one Eva stays open | |

## Themes, text and layout (E0.1)

| # | Do this | Expected | Result |
|---|---|---|---|
| 8 | Use the theme menu in the top bar: Dark, Light, Match Windows | Every page, the orb, icons and bubbles follow at once; nothing keeps the old colours | |
| 9 | With Match Windows chosen, switch Windows between dark and light (Settings > Personalization > Colors) | Eva follows within a moment | |
| 10 | Settings > Text size: try 90 % and 125 % | Text resizes everywhere, including the theme menu and drop-down lists; nothing is cut off | |
| 11 | Drag the window narrower than about 900 px, then back | The sidebar folds to icons, then opens again; the composer and Pause stay visible | |
| 12 | Click the sidebar toggle (top left) | The sidebar folds and opens; the choice is kept after a restart | |
| 13 | If you can, change Windows display scaling to 150 % (Settings > System > Display), restart Eva | Everything stays sharp and readable; nothing is clipped. Change it back afterwards | |

## Global shortcut and quick ask

| # | Do this | Expected | Result |
|---|---|---|---|
| 14 | Open Settings > Quick ask | Shortcut shows Win+Alt+E and "Registered with Windows. Press Win+Alt+E to open quick ask." | |
| 15 | Click into another app, then press **Win+Alt+E** | Quick ask fades in as a rounded floating window with the cursor in "Ask Eva" | |
| 16 | Type `help` and press Enter | The help text appears in quick ask | |
| 17 | Drag quick ask by its grip (the dots on the left) to another spot, press Esc, then press Win+Alt+E again | It reopens where you left it **(E0.1)** | |
| 18 | Press Tab repeatedly in quick ask | Focus moves: input, send, Stop, Pause everything, lock, open Eva **(E0.1)** | |
| 19 | Turn off "Keep quick ask above other windows" in Settings, open quick ask, click another app | Quick ask can now go behind other windows **(E0.1)** | |
| 20 | Click **Record a shortcut** and press Ctrl+Alt+K | The shortcut changes and the status says it is registered (or that Windows refused it, which is also correct). Win+Alt+E no longer opens quick ask. Set Win+Alt+E back afterwards **(E0.1)** | |

## Approval flow

| # | Do this | Expected | Result |
|---|---|---|---|
| 21 | On Home type `remind me to water the plants in 2 minutes` and press Enter | A separate "Eva security check" window opens: "Create a reminder?", the reminder text in a box, When, Target, Repeats, Where it shows, Data shared, Cost, Requested from, Verification (demo), a request code and a countdown. Home shows a "Waiting for your approval" strip | |
| 22 | Look at the buttons straight away | **Deny** has the focus ring; **Approve once** is greyed for about 1 second, then becomes clickable | |
| 23 | Press Enter while the approval window is focused | Deny is pressed: no reminder is created. (Correction to the E0 checklist: Enter presses the focused button, which is Deny; it never approves) | |
| 24 | Repeat step 21 and close the approval window with its X | The request is canceled; the window said so above its buttons ("Closing this window cancels the request.") **(E0.1)** | |
| 25 | Repeat step 21 and click **Approve once** | Home says the reminder is set; it appears under Reminders | |
| 26 | Wait for the due time | A reminder card appears with the title and time; Dismiss closes it | |
| 27 | Type `remind me to stretch at 9` | Eva asks "9 AM or 9 PM?"; answer `pm` and an approval window opens | |
| 28 | Type `approved` in the chat while a request is waiting | Nothing is approved: "Typed messages can't approve anything. Use the Approve button in the approval window." | |
| 29 | Let an approval window run out (2 minutes) | It greys out: "This request expired. Nothing was changed." | |

## Restart and missed reminders

| # | Do this | Expected | Result |
|---|---|---|---|
| 30 | Create and approve a reminder for 3 minutes from now, then Quit Eva from the tray | — | |
| 31 | Wait until after the due time, then start Eva again | A card shows the reminder marked as missed. It is shown once; the Reminders page lists it as missed | |

## Pause and lock

| # | Do this | Expected | Result |
|---|---|---|---|
| 32 | Start a reminder request, then click **Pause everything** | The approval window closes; a notice "Eva is paused" appears with Resume; earlier messages are hidden with a note until Resume; new requests are refused | |
| 33 | While paused, open Reminders | Reminder titles read "Hidden while Eva is paused"; times are still shown **(E0.1)** | |
| 34 | While paused, let a reminder come due | The card says "A reminder is due" and "Resume Eva to see it." **(E0.1)** | |
| 35 | Quit and restart Eva while paused | Eva starts paused | |
| 36 | Click Resume | Normal state returns; reminder titles are visible again | |
| 37 | Click **Lock** | Only the lock screen shows: what is hidden, "Demo: synthetic data only, no real authentication…", and Unlock (demo). The sidebar is hidden; any approval window closes | |
| 38 | While locked, let a reminder come due | The card says only "A reminder is due" and "Unlock Eva to see it." | |
| 39 | While locked, Quit Eva from the tray and start it again | Eva starts locked **(E0.1)** | |
| 40 | While locked, press Win+Alt+E | Eva's lock screen comes forward instead of quick ask **(E0.1)** | |

## Look, text and keyboard

| # | Do this | Expected | Result |
|---|---|---|---|
| 41 | Type `translate "good morning" to tamil` | Tamil text "காலை வணக்கம்" renders with correct joined letters (no boxes, no detached vowel signs), labelled "Sample translation (demo data, not a translator)" | |
| 42 | Settings > Preferred name: type a Tamil name such as `அனு` and save | Home greets you with the Tamil name, correctly shaped **(E0.1)** | |
| 43 | Use only the keyboard (Tab, Shift+Tab, Space, Enter) to move through the sidebar, the pages and the approval window | Every control can be reached, the focus ring is always visible, the order makes sense | |
| 44 | Turn on Windows high contrast (Settings > Accessibility > Contrast themes), restart Eva; then turn it off and on again while Eva is open | Eva uses the system colours, icons and switches included, and stays readable; it follows each change without a restart **(E0.1)** | |
| 45 | Turn off Windows animation effects, restart Eva; then turn them on again and switch on Settings > Motion | In both cases the orb stays still and quick ask appears without fading | |

## History, retention and privacy

| # | Do this | Expected | Result |
|---|---|---|---|
| 46 | Open Activity and click **Verify history** | "History verified: N entries intact." Entries describe what happened, never what was typed | |
| 47 | Click **Delete history** | A dialog asks first with Cancel focused; confirming leaves one "Activity history deleted" entry; Verify still succeeds | |
| 48 | Open Privacy and security | Every capability shows its real state; voice, camera, screen, files and phone read "Not available in this build"; Cloud AI and Company data read Off | |
| 49 | Under clean-up, change a period, then look at the preview line | It says what cleaning up now would remove (probably nothing on a fresh folder) **(E0.1)** | |
| 50 | Click **Clear personal data** | The dialog asks you to type "clear" before the button works; afterwards reminders, name and history are gone, your theme and shortcut stay, and the page says "Personal data cleared." **(E0.2)** | |
| 51 | Open `D:\eva-e1a-demo\logs\eva.log` in Notepad | Only event names and short codes; none of the reminder text or the name you typed | |

## Key recovery (E0.1)

| # | Do this | Expected | Result |
|---|---|---|---|
| 52 | Quit Eva. Rename `D:\eva-e1a-demo\keys` to `keys-away`, then start Eva | "Eva can't open your data": it can't find its encryption key, has not created a new one and has not changed or deleted anything. A demo has no recovery code, so only Start fresh and Close Eva are offered. Choose **Close Eva** | |
| 53 | Delete the empty `keys` folder, rename `keys-away` back to `keys`, start Eva | Eva opens normally with your demo reminders | |

## E0.2 checks

| # | Do this | Expected | Result |
|---|---|---|---|
| 54 | Type `remind me to call the bank` (no time). When Eva asks when, click **New conversation**, then type `5 pm` | Eva does not create or propose the bank reminder | |
| 55 | Type some words on Home without sending, then click **Pause everything**; then Resume | The words disappear while paused and come back after Resume | |
| 56 | Do the same with **Lock** and Unlock, and once more in quick ask | Same result | |
| 57 | Drag Eva's window as small as it goes | The state is still written in words; Pause and Lock are still there | |
| 58 | If you can, set Windows scaling to 175 % or 200 %, restart Eva and open an approval window | Deny and Approve once are visible without scrolling; the details scroll. Change it back afterwards | |
| 59 | Send `help`, then click one of the commands in the reply | It fills the input; nothing is sent | |
| 60 | Type `first text`, click **Pause everything**, type `second text`, then Resume | `second text` stays in the box; "Also unsent: first text" is offered beside it. **Use this** swaps them and nothing is sent | |
| 61 | Paste more than 1,000 characters into the message box | All of it stays, a message asks you to shorten it, and Send is off | |
| 62 | In Settings choose text size 125 %, make the window as small as it goes, then Lock | Unlock is visible without scrolling | |
| 63 | With motion set to Follow Windows, turn Windows' animation effects off and on (Settings > Accessibility > Visual effects) | The orb stops and starts moving without restarting Eva | |
| 64 | Open **Clear personal data** and, with its question showing, press Win+Alt+E | The question stays in front; quick ask does not open. Then press Win+D to show the desktop and press the shortcut again: the question comes forward. Cancel it | |
| 65 | Last: leave a reminder card or quick ask open, then click **Factory reset** and type "reset" | Eva closes at once, every window with it. The database, `keys` and logs are gone from `D:\eva-e1a-demo`. Starting Eva again shows the welcome | |

When finished, quit Eva from the tray and delete `D:\eva-e1a-demo` if you no longer need it.

## Part E1a: Windows Hello, with your own PIN

Start Eva on a new **normal** folder. Use made-up reminder text. Eva and these steps never need your Windows account password: if anything asks for it, press Cancel.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -DataDir D:\eva-e1a-test
```

| # | Do this | Expected | Result |
|---|---|---|---|
| 66 | Finish the welcome | "Use Windows Hello with Eva" opens. Close it with **Not now**: Home offers to set it up, and Reminders shows only that offer | |
| 67 | Click **Set up Windows Hello** and answer both prompts | Windows asks twice. Then the recovery code appears | |
| 68 | While the code shows, press PrtScn or use Snipping Tool | The code's window is missing or black in the picture | |
| 69 | Write the code on paper, click **I wrote it down** and type it back, once wrong and once right | The wrong one is refused. The right one asks for Windows Hello once more and ends set-up | |
| 70 | Type `remind me to water the plants in 3 minutes` and click **Approve once** | The Windows Hello prompt appears in front, or in the taskbar. Nothing is created until you answer it. Then the reminder is set | |
| 71 | Do it again, and **Cancel** the prompt | The request is canceled; no reminder | |
| 72 | Do it again, and leave the prompt open for more than 2 minutes. Then answer it | The request expires on time. Your late answer creates nothing | |
| 73 | Do it again, and click **Deny** in Eva while the prompt is open | The request closes at once. Answering the prompt afterwards creates nothing | |
| 74 | Click **Lock**, then **Unlock with Windows Hello**: cancel once, then answer | It stays locked after Cancel and opens after the PIN | |
| 75 | Click **Pause everything**, then **Resume** | Pause is immediate; Resume asks for Windows Hello | |
| 76 | Start a reminder request, then press **Win+L**. Sign in to Windows again | Eva is locked, the approval window is gone, no reminder was created | |
| 77 | Put the PC to sleep and wake it | Eva is locked | |
| 78 | Privacy and security: turn **Private mode** on, look at Home, turn it off | On needs nothing; the conversation and your name leave Home. Off asks for Windows Hello | |
| 79 | Click **Start Lockdown**, press Win+Alt+E, then end Lockdown | Quick ask does not open; Eva's lock screen comes forward. Ending it asks for Windows Hello | |
| 80 | Under clean-up, choose a shorter period and cancel the prompt | The old period comes back | |
| 81 | Lock Eva, click **Use recovery code**, type five wrong codes | Eva makes you wait before the next try. After you unlock, it tells you about the wrong codes | |
| 82 | Privacy and security: **Replace code**, write the new one down, confirm it with Windows Hello | It says the old one no longer opens anything. Check that on the lock screen: the old code is refused | |
| 83 | Activity: **Verify history** | "History verified" | |
| 84 | Quit Eva. In `D:\eva-e1a-test\keys`, move `dek.v1.bin` to another folder. Start Eva and type the new code | Eva asks for the code, opens locked, and offers to set up Windows Hello again. Your reminders are there afterwards | |
| 85 | Last: **Factory reset**, type "reset", answer Windows Hello | Eva closes; `eva.db` and the keys are gone | |

Afterwards delete `D:\eva-e1a-test`.

### Before Windows Hello is set up: restricted setup mode

Use another new folder, `D:\eva-e1a-setup`, with the same command. **Win+L** below means: lock Windows, then sign in again.

| # | Do this | Expected | Result |
|---|---|---|---|
| 86 | Finish the welcome and close the set-up with **Not now**. Type something on Home without sending it, open quick ask and type there too. Press **Win+L** | Both texts and the conversation are gone, and quick ask is closed. Eva is not locked: Home offers to set up Windows Hello | |
| 87 | Click **Set up Windows Hello**. While Windows asks for your PIN, press **Win+L**. Answer the prompt if it is still there | Nothing is set up. The window says that set-up was interrupted, or that Windows Hello was canceled: both are right. Close it with **Not now** | |
| 88 | Privacy and security: Factory reset and the other delete buttons are greyed out. Click **Start Lockdown**, read the question, don't answer it, press **Win+L** | It said that only setting up Windows Hello ends Lockdown. It is gone now, and Eva is not locked | |
| 89 | Now set up Windows Hello. While the recovery code shows, press **Win+L** | Eva is locked and the code is off the screen. After you unlock, Eva offers a new code | |
| 90 | Quit Eva while it is locked, and start it again | It is still locked and asks for Windows Hello | |

If the lock page ever says "Windows isn't telling Eva when it locks", that is Eva protecting your data, not a failed step. Eva asks Windows again every 30 seconds, and you can unlock it once Windows answers. If it lasts more than a few minutes, restart the PC, and note when it happened. This can't be produced by hand; the automated tests cover it.

Afterwards delete `D:\eva-e1a-setup`.

---

## Part E1b to E4: the new look, voice, local AI, planner, programs and files

Items 1 to 90 describe the earlier look; where a colour or a place differs, this part is right. Use a new demo folder and made-up text only.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -Demo -DataDir D:\eva-e2-demo
```

| # | Do this | Expected | Result |
|---|---|---|---|
| 91 | Start Eva with sound on | The gyroscope turns into the reactor in about two seconds, with a start-up sound. A click or a key skips it, and buttons work meanwhile | |
| 92 | Settings: try Arc Blue, Royal Violet and Arctic, then Glow, Quality and Save battery | Everything changes at once and stays easy to read | |
| 93 | Settings, **Everyday sounds** and **Start-up sound**: listen to the sets | Pleasant, not loud. Tell us which ones to change | |
| 94 | Press F11, then Esc | Full screen, and back | |
| 95 | Settings: show the floating assistant. Drag it to an edge, click it, then lock Eva | It snaps to the edge and opens its controls. While locked it shows no text | |
| 96 | Settings, **AI on this PC**: switch it on and choose a model. Ask "What is the capital of France?", then "and how many people live there?" | The first answer can take 15 seconds. The second one understands "there". Both say that a local AI model wrote them | |
| 97 | Ask something long and press **Stop** while it writes. Do it again with **Lock** | The answer ends at once and does not come back | |
| 98 | Type "nyabagam vachuko naalaikku kaalai 9 manikku bank-ku call pannanum", then "call Ravi" | The first opens the approval window. The second says that Eva can't make calls, and nothing happens | |
| 99 | Type "remember that I like filter coffee" and press **Save**. Then look at **Memory**, change it and delete it. Try to save "my password is abcd1234" | Saved only after the button. The password is refused | |
| 100 | **Workspaces**: add a small folder of made-up files, open one, ask about it, then close it | Answers are about that file. A line such as "password = abc12345" is taken out | |

**Your microphone, only if you want to.** Nothing opened it before this point.

| # | Do this | Expected | Result |
|---|---|---|---|
| 101 | Settings, **Voice**: switch the microphone on | In a normal folder Windows Hello asks first. The top bar changes from "Mic off" to "Push to talk", and Windows shows no microphone sign yet | |
| 102 | Settings, **Voice**: set the language to English. Hold **Talk**, say "remind me to call the bank at five pm", let go | "Listening" shows only while you hold it. The words come up after about 3 seconds, then the approval window | |
| 103 | Hold **Talk** and press **Win+L** | Listening ends. Nothing you said is used | |
| 104 | With a reminder waiting, hold **Talk** and say "approve" | Nothing is approved | |
| 105 | Switch on spoken replies, ask "what time is it?" and press **Stop** while Eva speaks. Then switch on Private mode and ask again | The voice stops at once. In Private mode Eva is silent | |
| 106 | Set the language to **Tamil**. Hold **Talk** and say "நாளை காலை ஒன்பது மணிக்கு அம்மாவை அழைக்க நினைவூட்டு" | What Eva heard is shown. About 1 word in 3 can be wrong, so check it. Write down what was wrong | |
| 107 | Set it to **Tanglish** and say "calculator open pannu", then "naalaikku kaalai ombadhu manikku meeting remind pannu". Try both again with **Automatic** | Experimental: often not understood. Nothing may ever happen without the approval window | |
| 108 | In each language say only "stop", "pause", "lock" | Each works at once | |
| 109 | Play the voices in Settings: the three English ones and Tamil. Or play the files in `D:\eva-speech\samples` | Tell us which sounds best, and which words sound wrong | |
| 110 | Type "add a task to water the plants" and "note that the parcel is at the desk", and press **Save**. Type "what is my day like?" | Saved only after the button. The overview is right | |
| 111 | Planner page: finish, change and delete an entry. Press **Remind me** on a calendar entry. Then switch on Private mode and ask "show my tasks" | The reminder asks for approval. In Private mode the chat shows nothing of them | |
| 112 | Type "start a focus timer for 25 minutes", then "stop focus" | It starts and stops | |
| 113 | Type "open calculator" and approve | The window shows the exact program. It opens only after approval | |
| 114 | Settings, **Programs Eva can open**: add a harmless program and open it by name. Type "open cmd" | The added one works. "cmd" is not on the list and is not opened | |
| 115 | In a folder of made-up files: "find budget in my files", then **Ask about it** on a PDF or Word file | Only files from your workspace folders show up. The answer is about that file | |
| 116 | Open a small made-up `.py` file, ask Eva to correct it, press **Compare**, then **Ask to change the file**, and approve | Every changed line is shown twice before anything changes. Then use **Undo** on the Workspaces page | |
| 117 | Settings, **Reading the screen**: switch it on. Open a made-up error message, press the screen button in the message box and draw a box around it. Press Esc once to cancel first | Only the part you drew is read. After Esc nothing is read | |
| 118 | Type "I didn't call mom, remind me to call mom at 5 pm". Answer "no", then try again and answer "yes" | Eva asks first. "No" ends it. "Yes" opens the approval window, and nothing more | |
| 119 | Type "அம்மாவுக்கு நினைவூட்ட வேண்டாம்" and "remind panna vendam" | "OK. I haven't done anything." | |
| 120 | With the AI on, ask something in Tamil and something in Tanglish | The answer carries the note "Its Tamil is often wrong". Tell us how bad it is | |

---

## Part H: hands-free Eva and your PC

Use the same demo folder and made-up text. Items 121 to 131 use your microphone: Eva listens only after you switch it on, records nothing, and stops when you lock, pause or close it. Items 132 to 140 need no microphone.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -Demo -DataDir D:\eva-e2-demo
```

| # | Do this | Expected | Result |
|---|---|---|---|
| 121 | Settings, **Voice**: switch the microphone on. Under **Talk hands-free** switch on **Two claps** and **Keep listening after an answer** | The top bar shows that Eva waits for claps, and Windows shows its microphone sign | |
| 122 | Press **Try it** beside **Try your claps** and clap twice, three or four times over. Then **Use these** | Eva counts your claps and saves settings that fit. Nothing starts | |
| 123 | Close Eva's window, so that it stays in the notification area. Clap twice | The Reactor comes up over your desktop and Eva says "Yes, ...?" The program you were in keeps the keyboard | |
| 124 | Say "Open calculator". When the approval window is up, first say "yes", then approve it there | The spoken yes approves nothing. After your approval Calculator opens and Eva says "Done." | |
| 125 | Without clapping again say "What is my day like?", then "That's all" | An answer, then "Alright.", and the Reactor goes away | |
| 126 | Clap twice and say nothing | After a few seconds Eva goes back to waiting | |
| 127 | Ask for something long. While Eva talks, press the square on the Reactor. Do it again and press **Win+Alt+V** | It is silent at once, both times. Claps don't count while Eva talks, so that its own voice can't wake it | |
| 128 | Clap twice, then press **Win+L** | The Reactor is gone and the microphone sign too. In a normal folder Eva listens again only after you unlock Eva itself | |
| 129 | Clap twice and say "Stop listening completely" | "The microphone is off now", and Windows' sign is gone. Claps do nothing | |
| 130 | Switch it on again. Work for an hour with music, typing and talking nearby | Count how often Eva wakes by itself. Tell us the number and what the sound was | |
| 131 | In Tanglish: "Chrome open pannu", "volume konjam kammi pannu", "enna work pending irukku" | Often right, not always. When unsure Eva asks "Did you mean ...?" Write down what went wrong | |
| 132 | Press **Win+Alt+V** with the microphone off | Eva says how to switch the microphone on. It opens nothing | |
| 133 | Switch on **Start with Windows**, sign out and in again | Eva is in the notification area, without a window. In a normal folder it is locked | |
| 134 | Type "open chrome", "open word", "open whatsapp" (or programs you have) and approve one | The window shows the exact program. A name you don't have is not guessed | |
| 135 | Type "volume down", "mute", "brightness up" and approve | Each does just that | |
| 136 | Settings: switch on **Small controls without asking** (Windows Hello in a normal folder). Type "volume up", then "close notepad" with unsaved text in Notepad | The volume changes at once. Closing still asks, and Notepad asks you about the text | |
| 137 | Type "search YouTube for machine learning tutorials" and approve | The window shows the full address first. Your browser opens it | |
| 138 | Type "open notepad and then mute the sound" | Eva shows both steps, and asks for approval at each one. **Stop** ends the rest | |
| 139 | Type "how much battery is left", "how much memory is free" | Correct numbers | |
| 140 | On the Reactor try the size button, drag it, and press Esc | Compact, large and full screen. It comes back where you left it. Esc ends the conversation | |

---

## Part I: wake phrase, your voice, people, messages and the internet

The same demo folder. **Made-up people and numbers only**, and don't press Send in WhatsApp or in your mail program. Items 141 to 148 use your microphone.

| # | Do this | Expected | Result |
|---|---|---|---|
| 141 | Settings, **Voice**, **Talk hands-free**: switch on **Wake phrase**. Close the window. Say each of these three times: "Hey Eva", "Hello Eva", "Eva, turn on", "Eva, wake up" | The Reactor comes up. Count how often each one works, close by and from across the room. "Hey Eva" was missed most in the tests | |
| 142 | Say "Hey Eva, what time is it?" without a break | It answers at once, without the greeting first | |
| 143 | With the wake phrase on, have the television, music and an ordinary conversation near it for an hour | Count how often Eva wakes by itself. If often, lower **Wake phrase sensitivity** | |
| 144 | **Only my voice**, **Set up**: read what is kept, agree, and read the five sentences | Nothing is recorded before you agree. Afterwards the switch is on. In a normal folder Windows Hello asks first | |
| 145 | Wake Eva and ask something. Then let somebody else ask "what is my day like?" | You get an answer. The other person hears once that Eva answers only its owner, and nothing of yours. If it is wrong about you, write down how often | |
| 146 | Let the other person say "stop" | It works for anybody | |
| 147 | Wake Eva: "How much battery is left?", "Increase the volume a little", "Open Notepad", "That's all" | The true number; the volume and Notepad after your approval; then back to waiting | |
| 148 | Delete the voice profile | Eva answers every voice again and says so | |
| 149 | **Contacts**: add "Ravi Kumar" with a made-up number and the other name "ரவி", and "Ravi Shankar" with another one. Type "message Ravi: I will be late" | Eva asks which Ravi. The window shows the number and the whole text | |
| 150 | Change the text, choose Tamil under **Translate to**, then **Put it back**. **Continue to the approval**, approve | The approval shows the number and every word. Your browser opens WhatsApp with the text. **Nothing is sent**: Eva says that you send it | |
| 151 | Type "draft a mail to Ravi Kumar about the meeting on Friday" with the AI on. Try **Suggest a subject** and **Make it professional**, then approve | Your mail program opens with the finished mail. Nothing is sent | |
| 152 | Import a small made-up `.vcf` or `.csv` file. Then switch on Private mode | Eva says how many people it found before it saves any. In Private mode the page shows nobody | |
| 153 | Settings, **Online** is off: type "what's the weather in Chennai?" | Eva says it asked nobody | |
| 154 | Switch it on (Windows Hello in a normal folder). Ask for the weather in Chennai, "100 dollars in rupees", "today's news" and "who was Bharathiyar?" | Each answer names its source, has a link and the time it was fetched | |
| 155 | Do 154 again in Private mode, and in a temporary conversation | Nothing is looked up, and Eva says why | |
| 156 | Type "book a train to Madurai on Friday for two". Answer what it asks. Type two offers with prices to compare | Eva gives no price of its own. It opens a booking site after approval. **Don't enter real details there** | |
| 157 | Type "what is my day like?", "இன்னைக்கு என்ன வேலை இருக்கு?" and "innaikku enna plan?" | The briefing, with what you chose under Settings, **Daily briefing** | |
| 158 | Paste a Python or Java error message | Eva explains it from its own rules, marked with the line it is about; with the AI on you can ask further | |
| 159 | Leave Eva's window open and still for a minute, then click the orb or start talking | The orb stands still while nothing happens and moves again at once | |

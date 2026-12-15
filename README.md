# DriveAssist – Google Drive for NVDA

Author: Peera Pilarit
Version 1.0.4

DriveAssist makes Google Drive fast to use from the keyboard through **Drive Commander**, a plain file list that reads cleanly with NVDA.

## Requirements

- NVDA 2026.1 or later
- Google Drive for desktop, signed in with a Gmail or Google Workspace account (usually drive G:)
- No Google sign-in inside the add-on and no extra permissions are needed in this mode

## Getting started

After installing, open the setup wizard (about 3 minutes) from NVDA menu > Tools > DriveAssist > Setup wizard. The same menu has Google accounts, quick reference, notifications, the user guide and Copy diagnostics (for problem reports; contains no tokens, e-mails or file names).

## Multiple accounts

Google Drive for desktop can be signed in to several accounts at once, each with its own drive such as G: and H:. DriveAssist detects every account by itself, in stream (virtual drive) and mirror mode, and tries to find each account's e-mail address.

- Give accounts friendly names such as "Work" in NVDA > Preferences > Settings > DriveAssist > Name account
- If an account is not detected, use Add folder and choose that account's drive or folder
- DriveAssist remembers the account used last; M, S and R open in it
- Copying and moving between accounts works; moving makes the destination account the owner

## Google account management

Open it with `NVDA+Shift+G` then `Shift+A`, NVDA menu > Tools > DriveAssist: Google accounts, the button in DriveAssist settings, or the Drive Commander commands menu.

**Accounts signed in through DriveAssist** (online accounts)

- Add account (sign in): opens Google's sign-in page in your browser; choose the account and allow access
- Sign in again: when access has expired
- Test connection: reports the name and storage used
- Remove account: removes it from DriveAssist and revokes access at Google; files in Drive are not affected
- You set up your own Client ID once; see the Client ID guide button, then import the JSON file downloaded from Google Cloud
- Sign-in data is encrypted with Windows DPAPI and readable only by the same Windows user on the same computer

**Accounts in Google Drive for desktop**: list of accounts found, step-by-step guides to add and disconnect accounts, a button to start Drive for desktop and Detect again.

## Online accounts in Drive Commander

Accounts signed in through DriveAssist appear in Commander's account list with "(online)" after the name; switch with Ctrl+Tab. Online accounts work over the internet directly, without Drive for desktop, and can do more:

- Every section: My Drive (`Alt+1`), Shared with me (`Alt+2`), Recent (`Alt+3`), Starred (`Alt+4`), Shared drives (`Alt+5`), Trash (`Alt+6`)
- `Ctrl+F` searches names and file contents
- `Ctrl+Shift+S` opens the sharing dialog: see who has access, add people with a role (viewer / commenter / editor) and an e-mail notification, change or remove access, set general access (restricted or anyone with the link)
- `Ctrl+T` star, `Ctrl+L` copy the link of any file
- `Ctrl+E` export Google Docs/Sheets/Slides as Word, Excel, PowerPoint, PDF, text, EPUB and more
- `Ctrl+R` read Google Docs, Slides, Sheets (as CSV) or text files in NVDA's reading window
- `Ctrl+D` download (Google files are exported to Office formats automatically), `Ctrl+U` upload
- In Trash: `Ctrl+Shift+R` restore, `Delete` delete forever
- Copy (`Ctrl+C`) from an online account and paste (`Ctrl+V`) in a Drive for desktop folder to download, and the other way round to upload

## Reading, OCR, comments and braille

- `Ctrl+R` reads content in NVDA's reading window: Google Docs keep headings, lists, tables and links (`H` for headings, `T` for tables); Sheets and CSV files become tables
- `Ctrl+Shift+O` reads a scanned PDF or image with Google's OCR (needs at least one online account). The commands menu also offers "OCR and save as Google Doc" (online accounts) or saving a Word file next to the original (Drive for desktop)
- From File Explorer: select the file, then press `NVDA+Shift+G` followed by `Shift+O`
- Set the main OCR language (Thai, English or let Google decide) in settings. Very large or long files may not be recognised completely
- `Ctrl+M` comments window: read threads, reply, resolve or reopen, add comments (online accounts)
- `Ctrl+H` version history: who changed what and when, and download old versions (online accounts)
- `Ctrl+B` braille: with Thai Braille Studio installed, DriveAssist runs tbs.exe and creates a .brf file right away (Docs as Word, Sheets as PDF, Slides as text). Files go to Documents > DriveAssist Braille and File Explorer selects the result. Choose grade 0/1/2 in settings. Without Thai Braille Studio the file opens in the chosen or default program

## Notifications

When someone shares a file with an online account, NVDA says who shared what, with an earcon.

- Press `NVDA+Shift+G` then `Shift+N` for the list; open a file in the browser, jump to Shared with me in Commander, or check now
- Set how often to check (off, 1, 3, 5, 15 or 30 minutes) in DriveAssist settings
- The first check does not announce files shared earlier

## Working faster

- **Quick search in all accounts:** press `NVDA+Shift+G` then `F` and type; results from every account appear as you type. Press Down Arrow to reach them, Enter to open, or Go to containing folder
- **Favourite folders:** in Commander `Ctrl+K` adds or removes the folder, `Ctrl+J` lists favourites; from anywhere press `NVDA+Shift+G` then `Shift+F`
- **Back / forward:** `Alt+Left` and `Alt+Right`, like a browser, across accounts
- **Undo:** `Ctrl+Z` reverses rename, move and new folder; in online accounts also delete, star and new files (files deleted in Drive for desktop can be restored from the trash on the web)
- **Filter by type:** `Alt+T` shows only folders, documents, spreadsheets, presentations, PDF, images, audio, video or braille
- **List detail:** in settings choose full, short (name and type) or name only
- **New Google file:** `Ctrl+N` creates a Doc, Sheet, Slides or Form: in the current folder for online accounts, at the top of My Drive for Drive for desktop accounts, and opens it in the browser

## Layer keys

Press `NVDA+Shift+G` (a short earcon plays), then:

- `D` open Drive Commander at the last folder
- `M` My Drive
- `S` Shared drives
- `R` recently modified files
- `A` choose a Google Drive account, `Shift+A` manage Google accounts, `Shift+N` notifications
- `F` search
- `U` upload the files selected in File Explorer to the last folder
- `P` transfer progress
- `Shift+P` turn automatic progress announcements on or off
- `Q` storage of every account
- `L` copy the last link again
- `H` list all keys
- `W` Shared with me and `T` Starred (open in an online account)

Change `NVDA+Shift+G`, or give any command its own key (such as Open Drive Commander, Search or OCR), in NVDA menu > Preferences > Input gestures, DriveAssist category.

## Web Helper (drive.google.com)

On the Google Drive website in Chrome, Edge or Firefox, press `NVDA+Shift+G`, then:

- `1` navigation panel, `2` items list, `3` details pane, `4` top bar, `5` upload status, `6` download status
- `K` search box
- `E` share the selection, `C` copy links of the selection, `V` move, `B` star
- `N` New menu, `O` more actions menu, `G` sort menu
- `I` show or hide details, `J` grid or list view, `X` preview, `Y` read the last message

The Web Helper uses Google Drive's own shortcuts and switches to focus mode when needed. It works with Thai and English keyboard layouts.

From Drive Commander, `Ctrl+Shift+S` (share) or `Ctrl+L` on an ordinary file opens it on the website with the right account and tells you which key to press next.

## Drive Commander keys

- `Enter` open folder or file (Google Docs/Sheets/Slides open in the browser)
- `Backspace` up one level
- `Alt+1` My Drive, `Alt+3` Recent, `Alt+5` Shared drives
- `Ctrl+F` search names, `Ctrl+Shift+F` search all accounts
- `Ctrl+Tab` / `Ctrl+Shift+Tab` next / previous account, `Ctrl+Shift+A` choose account from a list, `Ctrl+Shift+I` report current account
- `F2` rename, `Delete` delete (goes to Google Drive trash)
- `Ctrl+Shift+N` new folder
- `Ctrl+C`, `Ctrl+X`, `Ctrl+V` copy, cut, paste; `Ctrl+A` select all
- `Ctrl+U` upload, `Ctrl+D` download to Downloads, `Ctrl+Shift+D` download to a folder of your choice
- `Ctrl+C` then `Ctrl+V` in File Explorer or on the desktop puts the files on your computer (large files, folders and online files are copied by DriveAssist in the background, with progress); copy files in File Explorer and press `Ctrl+V` in Commander to upload
- `Ctrl+L` copy link (Google files directly, other files via the website), `Ctrl+Shift+S` share on the web
- `Ctrl+I` details, `Ctrl+P` location
- `Ctrl+O` open in browser
- `Ctrl+G` go to containing folder (from search results or Recent)
- `Ctrl+Shift+C` transfer progress
- `F5` refresh, `F1` help, `Escape` close
- `Applications` or `Shift+F10` menu with every command, including sorting and cancelling transfers

## Settings

NVDA menu > Preferences > Settings > DriveAssist: speech language (independent of NVDA), feedback mode, background transfer progress (on or off; every 1, 5, 10, 20, 25, 30, 40 or 50 percent, or every 10 seconds, 30 seconds, 1 minute or 2 minutes; in percent mode a reminder is spoken if a transfer has made no new progress for a minute; start and finish are always spoken), Google Drive accounts (auto-detect on/off, list of accounts found, name accounts, add or remove folders), confirm delete, Buddhist Era years, number of recent files.

## Limitations of Drive for desktop accounts

- Shared with me, Starred and Trash are available only for online accounts
- Google Docs/Sheets/Slides can be downloaded or exported only in online accounts

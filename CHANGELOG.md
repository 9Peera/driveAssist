# Changelog / บันทึกการเปลี่ยนแปลง

## 1.0.5
- When a copy, download or upload starts, NVDA says it is running in the background and you can keep using your computer; the size is included
- เมื่อเริ่มคัดลอก ดาวน์โหลด หรืออัปโหลด NVDA จะบอกขนาดไฟล์ และบอกว่างานทำอยู่เบื้องหลัง ใช้เครื่องต่อได้เลย
- Progress announcements can be turned on or off and set to every 1, 5, 10, 20, 25, 30, 40 or 50 percent, or every 10 seconds, 30 seconds, 1 minute or 2 minutes (Settings > DriveAssist). In percent mode, if a transfer has made no new progress for a minute, NVDA says it is still running
- เปิดหรือปิดการอ่านความคืบหน้าได้ และเลือกความถี่ได้ ทุก 1, 5, 10, 20, 25, 30, 40, 50 เปอร์เซ็นต์ หรือทุก 10 วินาที 30 วินาที 1 นาที 2 นาที (การตั้งค่า > DriveAssist) แบบเปอร์เซ็นต์ หากงานไม่ขยับนานเกิน 1 นาที จะบอกว่ายังไม่เสร็จ ทำงานอยู่เบื้องหลัง
- NVDA+Shift+G then Shift+P turns progress announcements on or off quickly; P now also says how much has been transferred
- กด NVDA+Shift+G แล้ว Shift+P เพื่อเปิดหรือปิดการอ่านความคืบหน้าอย่างรวดเร็ว และ P บอกด้วยว่าถ่ายโอนไปแล้วเท่าไรจากทั้งหมด
- Copy and paste with File Explorer: Ctrl+C in Drive Commander, then Ctrl+V in a File Explorer folder or on the desktop puts the files on your computer
- คัดลอกและวางกับ File Explorer: กด Ctrl+C ใน Drive Commander แล้วกด Ctrl+V ในโฟลเดอร์ของ File Explorer หรือบนเดสก์ท็อป เพื่อเอาไฟล์ลงเครื่อง
- Large files (over 10 MB), folders and online files are pasted by DriveAssist in the background, straight from Google Drive into that folder, with spoken progress and no temporary copies, so File Explorer, NVDA and Windows do not freeze. Small files and pasting text work as usual
- ไฟล์ใหญ่กว่า 10 MB โฟลเดอร์ และไฟล์ในบัญชีออนไลน์ DriveAssist จะวางให้เบื้องหลัง คัดลอกจาก Google Drive ตรงไปยังโฟลเดอร์นั้น พร้อมบอกความคืบหน้า และไม่สร้างสำเนาชั่วคราว File Explorer, NVDA และ Windows จึงไม่ค้าง ไฟล์เล็กและการวางข้อความยังทำงานตามปกติ
- Ctrl+V in Drive Commander uploads files copied in File Explorer
- คัดลอกไฟล์ใน File Explorer แล้วกด Ctrl+V ใน Drive Commander เพื่ออัปโหลด
- Ctrl+C on online files also puts their links on the clipboard
- Ctrl+C ที่ไฟล์ในบัญชีออนไลน์จะคัดลอกลิงก์ไว้ในคลิปบอร์ดด้วย วางในอีเมลหรือแชตได้
- Ctrl+Shift+D downloads to a folder of your choice (the last folder is remembered)
- Ctrl+Shift+D ดาวน์โหลดไปที่โฟลเดอร์ที่เลือกเอง (จำโฟลเดอร์ล่าสุดไว้)
- The Windows clipboard is used directly and only from background threads, so NVDA never waits on it

## 1.0.0
- First stable release / รุ่นเสถียรแรก
- Quick search in all accounts with results as you type (NVDA+Shift+G then F)
- ค้นหาด่วนทุกบัญชี ผลขึ้นระหว่างพิมพ์ (NVDA+Shift+G แล้ว F)
- Favourite folders (Ctrl+K add/remove, Ctrl+J list, NVDA+Shift+G then Shift+F)
- โฟลเดอร์โปรด (Ctrl+K เพิ่ม/เอาออก, Ctrl+J รายการ, NVDA+Shift+G แล้ว Shift+F)
- Back and forward in Drive Commander (Alt+Left, Alt+Right)
- ย้อนกลับและไปข้างหน้า (Alt+ซ้าย, Alt+ขวา)
- Undo (Ctrl+Z): rename, move, new folder; in online accounts also delete, star and new files
- เลิกทำ (Ctrl+Z): เปลี่ยนชื่อ ย้าย สร้างโฟลเดอร์ และในบัญชีออนไลน์ ลบ ติดดาว สร้างไฟล์
- Filter by type (Alt+T): folders, documents, spreadsheets, presentations, PDF, images, audio, video, braille
- กรองตามประเภท (Alt+T)
- List detail setting: full, short (name and type) or name only
- ตั้งระดับการอ่านรายการ: ละเอียด, สั้น หรือชื่ออย่างเดียว
- New Google Doc, Sheet, Slides or Form (Ctrl+N)
- สร้าง Google เอกสาร ชีต สไลด์ หรือฟอร์มใหม่ (Ctrl+N)

## 0.12.0
- Checked against NVDA 2026.3: replaced the deprecated gui.messageBox with gui.message.MessageDialog; reading windows get Copy and Close buttons; the add-on store shows this changelog (manifest changelog key)
- ตรวจความเข้ากันได้กับ NVDA 2026.3: เลิกใช้ gui.messageBox ที่ถูกยกเลิก, หน้าต่างอ่านมีปุ่มคัดลอกและปิด, แสดงบันทึกการเปลี่ยนแปลงใน Add-on Store
- Every DriveAssist command is listed in NVDA's Input Gestures dialog (DriveAssist category) and can get its own key
- ทุกคำสั่งของ DriveAssist อยู่ในหน้าต่างคำสั่งป้อนข้อมูลของ NVDA และกำหนดคีย์ลัดเองได้
- Remembered state (last account, notification bookmarks) is no longer written into the active configuration profile
- สิ่งที่ DriveAssist จำเอง (บัญชีล่าสุด, ตำแหน่งการแจ้งเตือน) ไม่ถูกเขียนลงโปรไฟล์การตั้งค่าที่กำลังใช้อีกต่อไป
- Account e-mail detection runs in the background, so commands respond instantly on large drives; errors are also written to the NVDA log

## 0.11.0
- Ctrl+B translates straight to a BRF file with Thai Braille Studio's tbs.exe (found automatically; grade 0/1/2 in settings). Docs go as Word, Sheets as PDF, Slides as text
- Ctrl+B แปลเป็นไฟล์ .brf ด้วย tbs.exe ของ Thai Braille Studio ได้ทันที (ค้นหา tbs.exe เอง เลือกเกรด 0/1/2 ในหน้าตั้งค่า)

## 0.10.0
- Structured reading (Ctrl+R): Google Docs keep headings, lists, tables and links (H, T, L, K in the reading window); Sheets and CSV files become tables
- อ่านเอกสารแบบมีโครงสร้าง: กด H ไปทีละหัวข้อ T ไปที่ตาราง ชีตและไฟล์ CSV แสดงเป็นตาราง
- OCR for scanned PDFs and images (Ctrl+Shift+O in Commander, NVDA+Shift+G then Shift+O from File Explorer), optional saving as Google Doc or Word file
- OCR ไฟล์ PDF สแกนและรูปภาพ ทั้งในบัญชีออนไลน์ บัญชี Drive for desktop และไฟล์ใน File Explorer
- Comments window (Ctrl+M): read threads, reply, resolve/reopen, add comments; version history (Ctrl+H) with download of old versions
- หน้าต่างความคิดเห็น และประวัติเวอร์ชันพร้อมดาวน์โหลดเวอร์ชันเก่า
- Send for braille (Ctrl+B): Google Docs exported as Word and opened in the chosen braille program
- ส่งไปแปลอักษรเบรลล์: ส่งออก Google เอกสารเป็น Word แล้วเปิดด้วยโปรแกรมที่เลือก
- The setup wizard no longer opens by itself; open it from NVDA menu > Tools > DriveAssist
- ตัวช่วยตั้งค่าไม่เปิดเองหลังติดตั้งอีกต่อไป เปิดได้จากเมนูเครื่องมือ

## 0.9.0 (release candidate)
- Setup wizard on first run; NVDA menu > Tools > DriveAssist submenu (accounts, wizard, quick reference, notifications, guide, diagnostics)
- ตัวช่วยตั้งค่าครั้งแรก และเมนูย่อย DriveAssist ในเมนูเครื่องมือของ NVDA
- Client ID check: detects a disabled Drive API or a project left in Testing and opens the exact Google Cloud page
- ตรวจ Client ID: บอกเมื่อยังไม่เปิดใช้ Drive API หรือโปรเจกต์ยังอยู่ในโหมด Testing พร้อมเปิดหน้าที่ต้องแก้ให้
- Support for a built-in Client ID (client_default.json) after Google verification; in-product privacy notice
- Automatic retries with backoff; uploads resume after a dropped connection
- ลองใหม่อัตโนมัติเมื่อ Google ตอบช้า และอัปโหลดต่อจากจุดเดิมเมื่อเน็ตหลุด
- Copy diagnostics (no tokens, e-mails or file names); quick reference card
- Test suite with a fake Google server and a GitHub Actions workflow that builds the add-on and its SHA-256

## 0.6.0
- Notifications when files are shared with online accounts (NVDA+Shift+G then Shift+N for the list; interval in settings)
- แจ้งเตือนเมื่อมีคนแชร์ไฟล์ให้บัญชีออนไลน์ (NVDA+Shift+G แล้ว Shift+N เพื่อดูรายการ ตั้งความถี่ในหน้าตั้งค่า)
- Release files: COPYING.txt (GPL 2), CHANGELOG, .gitignore

## 0.5.1
- Layer no longer swallows Ctrl/Alt shortcuts; clearer messages for Web Helper keys used outside drive.google.com
- layer ไม่กินคีย์ Ctrl/Alt อีกต่อไป และอธิบายชัดขึ้นเมื่อกดคีย์ Web Helper นอกหน้าเว็บ Drive

## 0.5.0
- Online accounts (Drive API) in Drive Commander: Shared with me, Starred, Trash, Shared drives, full-text search
- Accessible sharing dialog, export (Word/Excel/PowerPoint/PDF/EPUB...), read document content, star, restore
- บัญชีออนไลน์ใน Commander พร้อมหน้าต่างแชร์ Export อ่านเนื้อหา ติดดาว และกู้คืน

## 0.4.x
- Google account management: sign in through DriveAssist (OAuth, own Client ID, DPAPI-encrypted tokens), remove with revoke
- Guides for adding/disconnecting Drive for desktop accounts
- 0.4.1: fixed Shift+A in the layer

## 0.3.0
- Web Helper for drive.google.com using Google's own shortcuts; works with Thai keyboard layout
- Share / copy link hand-off from Commander to the website with the right account

## 0.2.0
- Multiple Drive for desktop accounts: detection, names, switching (Ctrl+Tab), search across accounts

## 0.1.0
- First version: Drive Commander for Google Drive for desktop, layer NVDA+Shift+G, bilingual speech and earcons

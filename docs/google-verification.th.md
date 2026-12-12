# คู่มือยื่น Google OAuth verification สำหรับ DriveAssist (ผู้พัฒนาแบบบุคคล: Peera Pilarit)

เมื่อผ่าน verification แล้ว ให้นำไฟล์ Client ID ไปใส่ใน add-on เป็น `client_default.json` ผู้ใช้จะกด Login ได้ทันทีโดยไม่ต้องสร้าง Client ID เอง
หมายเหตุ: ข้อกำหนดของ Google เปลี่ยนได้ ตรวจกับหน้า Verification requirements ของ Google ก่อนยื่นทุกครั้ง

## 1. เตรียมโปรเจกต์ Google Cloud สำหรับเผยแพร่
- สร้างโปรเจกต์ใหม่แยกจากโปรเจกต์ทดสอบ เช่น `driveassist-prod` ด้วยบัญชี Google ส่วนตัวของคุณ
- เปิดใช้ Google Drive API
- สร้าง Client ชนิด **Desktop app** ชื่อ DriveAssist

## 2. เว็บไซต์และโดเมน (ต้องมีก่อนยื่น)
Google กำหนดว่าหน้าแรกของแอปต้องอยู่บนโดเมนที่คุณเป็นเจ้าของและยืนยันแล้ว และนโยบายความเป็นส่วนตัวต้องอยู่บนโดเมนเดียวกัน
- แนะนำให้ซื้อโดเมนส่วนตัว (เช่น ชื่อของคุณ .com) แล้วชี้ไปที่ GitHub Pages ของ repo `9Peera/driveAssist` ผมไม่แน่ใจว่า Google ยอมรับโดเมน github.io ว่าเป็น "โดเมนที่คุณเป็นเจ้าของ" หรือไม่ จึงแนะนำโดเมนส่วนตัวเพื่อความปลอดภัย
- ยืนยันความเป็นเจ้าของโดเมนใน Google Search Console ด้วยบัญชีเดียวกับที่เป็น Owner ของโปรเจกต์
- หน้าแรกต้องอธิบายว่า DriveAssist ทำอะไร (ไม่ใช่หน้า Login อย่างเดียว) และมีลิงก์ไปนโยบายความเป็นส่วนตัว
- นำไฟล์ `docs/privacy-policy.md` และ `docs/terms.md` ขึ้นเว็บ (เติมวันที่และอีเมลติดต่อก่อน)
- ใส่ลิงก์นโยบายในหน้า OAuth consent screen ให้ตรงกับลิงก์บนหน้าแรก

## 3. ตั้งค่า OAuth consent screen (Google Auth Platform)
- App name: DriveAssist
- User support email / Developer contact: อีเมลส่วนตัวของคุณ
- App home page, Privacy policy, Terms of service: ลิงก์บนโดเมนของคุณ
- Authorized domains: โดเมนของคุณ
- โลโก้: ไม่ใส่ก็ได้ (ใส่โลโก้จะต้องผ่านการตรวจแบรนด์เพิ่ม)
- Data access (Scopes): `openid`, `email`, `https://www.googleapis.com/auth/drive`
- Audience: External แล้วกด Publish app

## 4. คำอธิบายเหตุผลการขอสิทธิ์ (คัดลอกไปใส่ได้)

**English (submit this text):**
DriveAssist is a free, open-source add-on for the NVDA screen reader that lets blind and low-vision people manage their own Google Drive entirely from the keyboard. It needs the full Drive scope because its core feature is an accessible file manager over the user's whole Drive: browsing My Drive, Shared with me, Starred, Trash and shared drives; searching names and contents; opening, downloading, exporting and reading documents aloud; uploading; renaming, moving, starring, trashing and restoring files; and managing sharing permissions through an accessible dialog. All of these act on files the user did not create with DriveAssist, so the narrower drive.file scope cannot provide them, and Google Picker is not usable with a screen reader in a desktop add-on. The app runs only on the user's computer and talks directly to Google APIs; there is no developer server, data is never transmitted to the developer or third parties, and tokens are stored locally encrypted with Windows DPAPI. The email scope is used only to label the signed-in account.

## 5. วิดีโอสาธิต (อัปโหลด YouTube แบบไม่เป็นสาธารณะ)
บทพูดที่แนะนำ (พูดเป็นภาษาอังกฤษหรือมีคำบรรยายภาษาอังกฤษ):
1. แสดงหน้าต่าง NVDA > Tools > DriveAssist > Google accounts แล้วกด Add account
2. แสดงหน้า consent ของ Google ให้เห็น **ชื่อแอป DriveAssist** และแถบที่อยู่ที่มี **Client ID** ของโปรเจกต์ที่ยื่น
3. กดอนุญาต แล้วกลับมาที่ DriveAssist ให้เห็นว่า Login สำเร็จ
4. สาธิตการใช้สิทธิ์ Drive ทีละข้อ: เรียกดูไดรฟ์ของฉัน, แชร์กับฉัน, ค้นหา, อ่านเนื้อหาเอกสาร, Export, อัปโหลด, หน้าต่างแชร์, ลบไปถังขยะและกู้คืน
5. สาธิตการลบบัญชี (ยกเลิกสิทธิ์)
เปิดเสียง NVDA ไว้ในวิดีโอ เพื่อแสดงว่าแอปทำมาเพื่อผู้ใช้โปรแกรมอ่านหน้าจอ

## 6. ยื่นและติดตาม
- ยื่นที่ Verification Center ใน Google Cloud Console
- Restricted scope ต้องผ่านการตรวจเพิ่ม ส่วนการประเมินความปลอดภัยโดยบุคคลที่สาม (CASA) Google กำหนดสำหรับแอปที่เก็บหรือส่งข้อมูลผ่านเซิร์ฟเวอร์ ซึ่ง DriveAssist ไม่มี ให้ระบุเรื่องนี้ชัดเจนในคำอธิบาย
- ตอบอีเมลจาก Google ภายในเวลาที่กำหนด มิฉะนั้นคำขออาจถูกปิด

## 7. หลังผ่าน
- ดาวน์โหลดไฟล์ JSON ของ Client แล้ววางเป็น `addon/globalPlugins/driveAssist/client_default.json`
- สร้าง add-on ใหม่ ผู้ใช้จะเห็นข้อความ "ใช้ Client ID ของ DriveAssist" และกด Login ได้ทันที
- ผู้ใช้ที่ใช้ Client ID ของตัวเองอยู่แล้วยังใช้ต่อได้ หรือกด "กลับไปใช้ค่าเริ่มต้น"

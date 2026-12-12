# นโยบายความเป็นส่วนตัวของ DriveAssist / DriveAssist Privacy Policy

ปรับปรุงล่าสุด / Last updated: [วันที่ / date]

ผู้พัฒนา / Developer: Peera Pilarit (บุคคล / individual developer)
ติดต่อ / Contact: [อีเมลติดต่อ / contact e-mail] · https://github.com/9Peera/driveAssist/issues

---

## ภาษาไทย

DriveAssist เป็นส่วนเสริม (add-on) ของโปรแกรมอ่านหน้าจอ NVDA ที่ช่วยให้ผู้ใช้ เช่น ผู้พิการทางการเห็น ใช้งาน Google Drive ด้วยคีย์บอร์ดได้ง่ายขึ้น

### ข้อมูลที่ DriveAssist เข้าถึง
เมื่อคุณ Login ผ่าน DriveAssist และกดอนุญาต DriveAssist จะเข้าถึงข้อมูลต่อไปนี้ เฉพาะเมื่อคุณสั่งงานเท่านั้น
- อีเมลของบัญชี Google เพื่อแสดงชื่อบัญชีในโปรแกรม
- รายชื่อไฟล์และโฟลเดอร์ รายละเอียดไฟล์ เนื้อหาไฟล์ และการตั้งค่าการแชร์ใน Google Drive เพื่อเรียกดู ค้นหา อ่าน ดาวน์โหลด อัปโหลด แชร์ ย้าย เปลี่ยนชื่อ ติดดาว และลบไฟล์ตามคำสั่งของคุณ
- รายการไฟล์ที่มีคนแชร์ให้คุณ เพื่อแจ้งเตือนเมื่อมีไฟล์ใหม่ (ปิดได้ในหน้าตั้งค่า)

### วิธีใช้และจัดเก็บข้อมูล
- DriveAssist ทำงานบนคอมพิวเตอร์ของคุณทั้งหมด ติดต่อกับ Google โดยตรง **ไม่มีเซิร์ฟเวอร์ของผู้พัฒนา** และไม่ส่งข้อมูลของคุณให้ผู้พัฒนาหรือบุคคลอื่น
- รหัสเข้าถึง (token) เก็บในคอมพิวเตอร์ของคุณ โดยเข้ารหัสด้วย Windows DPAPI อ่านได้เฉพาะผู้ใช้ Windows คนเดียวกันบนเครื่องเดียวกัน
- ไม่มีการเก็บสถิติการใช้งาน ไม่มีโฆษณา และไม่นำข้อมูลไปใช้ฝึกโมเดล AI
- ไฟล์ที่ดาวน์โหลดจะถูกบันทึกในโฟลเดอร์ที่คุณเลือกหรือโฟลเดอร์ดาวน์โหลดของคุณ

### การยกเลิกและลบข้อมูล
- กด "ลบบัญชี" ในหน้าต่างจัดการบัญชีของ DriveAssist ระบบจะลบ token ออกจากเครื่องและยกเลิกสิทธิ์ที่ Google ให้ทันที
- ยกเลิกสิทธิ์เองได้ที่ https://myaccount.google.com/connections
- การถอนการติดตั้ง add-on จะลบไฟล์ของ add-on ส่วนข้อมูลบัญชีที่เข้ารหัสจะอยู่ในโฟลเดอร์การตั้งค่า NVDA (driveAssist\accounts.dat) ซึ่งลบเองได้

### การปฏิบัติตามนโยบายของ Google
การใช้และการส่งต่อข้อมูลที่ DriveAssist ได้รับจาก Google APIs เป็นไปตาม Google API Services User Data Policy รวมถึงข้อกำหนด Limited Use

---

## English

DriveAssist is an add-on for the NVDA screen reader that helps users, such as blind and low-vision people, use Google Drive from the keyboard.

### Data DriveAssist accesses
When you sign in through DriveAssist and allow access, DriveAssist accesses the following, only when you ask it to:
- Your Google account e-mail address, to show which account is in use
- File and folder lists, file details, file contents and sharing settings in Google Drive, to browse, search, read, download, upload, share, move, rename, star and delete files at your command
- Files shared with you, to notify you about new shares (can be turned off in settings)

### How data is used and stored
- DriveAssist runs entirely on your computer and talks to Google directly. **There is no developer server**, and your data is never sent to the developer or any third party
- Access tokens are stored on your computer, encrypted with Windows DPAPI, readable only by the same Windows user on the same computer
- No analytics, no advertising, and no use of your data to train AI models
- Downloaded files are saved where you choose or in your Downloads folder

### Revoking access and deleting data
- Press "Remove account" in DriveAssist's account window: the token is deleted from your computer and access is revoked at Google
- You can also revoke access at https://myaccount.google.com/connections
- Uninstalling the add-on removes its files; the encrypted account file stays in the NVDA configuration folder (driveAssist\accounts.dat) and can be deleted by you

### Compliance
DriveAssist's use and transfer to any other app of information received from Google APIs will adhere to the Google API Services User Data Policy, including the Limited Use requirements.

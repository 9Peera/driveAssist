# DriveAssist - Google account management window
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import glob
import os
import threading

import gui
import wx
from gui import guiHelper

from . import backend_local as backend
from . import compat
from . import feedback
from .auth import AuthError, consoleUrl
from .lang import L


# Replace with the page on your own domain once it is online (must match the OAuth consent screen)
PRIVACY_URL = "https://github.com/9Peera/driveAssist/blob/main/docs/privacy-policy.md"


def errorText(err):
	code = getattr(err, "code", "")
	texts = {
		"no_client": ("ยังไม่ได้ตั้งค่า Client ID", "No Client ID has been set up"),
		"bad_client_id": ("Client ID ไม่ถูกต้อง ต้องลงท้ายด้วย .apps.googleusercontent.com",
			"Invalid Client ID: it must end with .apps.googleusercontent.com"),
		"bad_json": ("ไฟล์ JSON ไม่ใช่ไฟล์ Client ID ของ Google", "This JSON file is not a Google Client ID file"),
		"web_client": ("ไฟล์นี้เป็น Client ชนิด Web application ต้องสร้างใหม่เป็นชนิด Desktop app",
			"This is a Web application client. Create a Desktop app client instead"),
		"invalid_client": ("Client ID หรือ Client secret ไม่ถูกต้อง", "The Client ID or Client secret is wrong"),
		"redirect_uri_mismatch": ("Client ID ต้องเป็นชนิด Desktop app", "The Client ID must be of type Desktop app"),
		"access_denied": ("ไม่ได้กดอนุญาตในหน้าลงชื่อเข้าใช้", "Access was not allowed on the sign-in page"),
		"cancelled": ("ยกเลิกการลงชื่อเข้าใช้แล้ว", "Sign-in cancelled"),
		"timeout": ("หมดเวลารอการลงชื่อเข้าใช้ (5 นาที)", "Sign-in timed out (5 minutes)"),
		"invalid_grant": (
			"สิทธิ์หมดอายุหรือถูกยกเลิก ต้อง Login ใหม่ ถ้าโปรเจกต์ Google Cloud ยังอยู่ในโหมด Testing สิทธิ์จะหมดอายุทุก 7 วัน",
			"Access expired or was revoked. Sign in again. Projects left in Testing mode expire every 7 days"),
		"network": ("เชื่อมต่ออินเทอร์เน็ตไม่ได้", "Cannot connect to the internet"),
		"no_refresh_token": ("Google ไม่ได้ส่งสิทธิ์ระยะยาวมา ลองลบบัญชีแล้ว Login ใหม่",
			"Google did not return long-term access. Remove the account and sign in again"),
		"no_email": ("ไม่ได้รับอีเมลของบัญชี", "No account e-mail was returned"),
		"bad_state": ("คำตอบจาก Google ไม่ถูกต้อง ลองใหม่อีกครั้ง", "Unexpected answer from Google, please try again"),
		"403": ("Google ปฏิเสธคำขอ ตรวจว่าเปิดใช้ Google Drive API ในโปรเจกต์แล้ว",
			"Google refused the request. Check that the Google Drive API is enabled in your project"),
		"insufficientFilePermissions": ("คุณไม่มีสิทธิ์ทำสิ่งนี้กับไฟล์นี้", "You don't have permission to do this with this file"),
		"insufficientPermissions": ("คุณไม่มีสิทธิ์ทำสิ่งนี้", "You don't have permission to do this"),
		"notFound": ("ไม่พบไฟล์ อาจถูกลบหรือย้ายไปแล้ว", "File not found; it may have been deleted or moved"),
		"storageQuotaExceeded": ("พื้นที่ Google Drive เต็ม", "Google Drive storage is full"),
		"cannotCopyFile": ("ไฟล์นี้ถูกตั้งค่าไม่ให้คัดลอก", "This file cannot be copied"),
		"not_readable": ("อ่านเนื้อหาไฟล์ประเภทนี้ไม่ได้", "This type of file cannot be read"),
		"too_large": ("ไฟล์ใหญ่เกินกว่าจะอ่านในหน้าต่างนี้ ให้ดาวน์โหลดแทน", "The file is too large to read here; download it instead"),
		"exportSizeLimitExceeded": ("เอกสารใหญ่เกินกว่าที่ Google จะ Export ให้ได้", "The document is too large for Google to export"),
		"upload_failed": ("เริ่มการอัปโหลดไม่สำเร็จ", "Could not start the upload"),
		"invalidSharingRequest": ("แชร์ไม่สำเร็จ ตรวจอีเมลอีกครั้ง", "Sharing failed; check the e-mail address"),
		"unknown_account": ("ไม่พบบัญชีนี้ใน DriveAssist แล้ว", "This account is no longer in DriveAssist"),
		"accessNotConfigured": ("ยังไม่ได้เปิดใช้ Google Drive API ในโปรเจกต์ Google Cloud ของคุณ", "The Google Drive API is not enabled in your Google Cloud project"),
		"PERMISSION_DENIED": ("Google ปฏิเสธคำขอ ตรวจว่าเปิดใช้ Google Drive API ในโปรเจกต์แล้ว",
			"Google refused the request. Check that the Google Drive API is enabled in your project"),
	}
	if code in texts:
		return L(*texts[code])
	detail = getattr(err, "message", "") or str(err)
	return L("เกิดข้อผิดพลาด: ", "Error: ") + detail


def clientGuideText():
	return L(
		"หากใช้ Client ID ของ DriveAssist (ค่าเริ่มต้น) อยู่แล้ว ไม่ต้องทำตามคู่มือนี้ กด เพิ่มบัญชี ได้เลย\n\n",
		"If DriveAssist's built-in Client ID is in use, you don't need this guide: just press Add account\n\n",
	) + L(
		"คู่มือสร้าง Client ID สำหรับ DriveAssist (ทำครั้งเดียว ใช้ได้กับทุกบัญชีของคุณ)\n\n"
		"1. เปิด https://console.cloud.google.com แล้วลงชื่อเข้าใช้ด้วยบัญชี Google ของคุณ\n"
		"2. สร้างโปรเจกต์ใหม่ ตั้งชื่อเช่น DriveAssist ของฉัน\n"
		"3. ไปที่ APIs & Services แล้ว Library ค้นหา Google Drive API แล้วกด Enable\n"
		"4. ไปที่ Google Auth Platform (หรือ OAuth consent screen) แล้วกด Get started "
		"ใส่ชื่อแอปและอีเมลของคุณ ส่วน Audience ให้เลือก External\n"
		"5. ที่หน้า Audience กด Publish app เพื่อเปลี่ยนสถานะเป็น In production "
		"ถ้าปล่อยไว้ที่ Testing สิทธิ์จะหมดอายุทุก 7 วันและต้อง Login ใหม่\n"
		"6. ไปที่ Clients แล้วกด Create client เลือก Application type เป็น Desktop app ตั้งชื่อแล้วกด Create\n"
		"7. กด Download JSON เพื่อบันทึกไฟล์ client_secret\n"
		"8. กลับมาที่ DriveAssist กดปุ่ม นำเข้าไฟล์ JSON แล้วเลือกไฟล์ที่ดาวน์โหลดมา\n\n"
		"ตอน Login ครั้งแรก Google จะแสดงคำเตือนว่า Google ยังไม่ได้ยืนยันแอปนี้ "
		"เพราะเป็นแอปของคุณเองที่ใช้ส่วนตัว ให้กด Advanced (ขั้นสูง) แล้วกด Go to ชื่อแอป (unsafe) "
		"จากนั้นกดอนุญาตให้เข้าถึง Google Drive\n\n"
		"หมายเหตุ: หน้าเว็บ Google Cloud อาจเปลี่ยนชื่อเมนูได้ ถ้าหาเมนูไม่พบ ให้ค้นหาด้วยช่องค้นหาด้านบนของหน้า",
		"How to create a Client ID for DriveAssist (once; it works for all your accounts)\n\n"
		"1. Open https://console.cloud.google.com and sign in with your Google account\n"
		"2. Create a new project, for example My DriveAssist\n"
		"3. Go to APIs & Services, Library, search for Google Drive API and press Enable\n"
		"4. Go to Google Auth Platform (or OAuth consent screen) and press Get started. "
		"Enter an app name and your e-mail. For Audience choose External\n"
		"5. On the Audience page press Publish app so the status becomes In production. "
		"In Testing status access expires every 7 days and you must sign in again\n"
		"6. Go to Clients, press Create client, choose Application type Desktop app, give it a name and press Create\n"
		"7. Press Download JSON to save the client_secret file\n"
		"8. Back in DriveAssist press Import JSON file and choose the downloaded file\n\n"
		"On first sign-in Google warns that it hasn't verified this app, because it is your own app for personal use. "
		"Press Advanced, then Go to (app name) (unsafe), then allow access to Google Drive\n\n"
		"Note: Google Cloud menus may be renamed. If you cannot find one, use the search box at the top of the page",
	)


def desktopAddGuide():
	return L(
		"เพิ่มบัญชีใน Google Drive for desktop\n\n"
		"1. กด Windows+B เพื่อไปที่พื้นที่แจ้งเตือน ใช้ลูกศรหาไอคอน Google Drive แล้วกด Enter เพื่อเปิดเมนู\n"
		"2. ที่มุมขวาบนของเมนู เลือกรูปโปรไฟล์ แล้วเลือก Add another account (เพิ่มบัญชีอื่น)\n"
		"3. ลงชื่อเข้าใช้ในเบราว์เซอร์ที่เปิดขึ้นมา\n"
		"4. ปิดแล้วเปิด Drive for desktop ใหม่\n"
		"5. กลับมาที่หน้าต่างนี้ แล้วกดปุ่ม ตรวจหาใหม่\n\n"
		"Drive for desktop ใช้ได้สูงสุด 4 บัญชีพร้อมกัน แต่ละบัญชีจะได้ไดรฟ์ของตัวเอง เช่น G: และ H:",
		"Add an account in Google Drive for desktop\n\n"
		"1. Press Windows+B to reach the notification area, arrow to the Google Drive icon and press Enter to open its menu\n"
		"2. In the top-right corner choose your profile picture, then Add another account\n"
		"3. Sign in in the browser that opens\n"
		"4. Quit and restart Drive for desktop\n"
		"5. Come back to this window and press Detect again\n\n"
		"Drive for desktop supports up to 4 accounts at once; each gets its own drive such as G: and H:",
	)


def desktopRemoveGuide():
	return L(
		"ยกเลิกการเชื่อมต่อบัญชีใน Google Drive for desktop\n\n"
		"1. กด Windows+B ใช้ลูกศรหาไอคอน Google Drive แล้วกด Enter\n"
		"2. เลือก Settings (การตั้งค่า) แล้ว Preferences (ค่ากำหนด)\n"
		"3. เลือก Advanced settings (ไอคอนรูปเฟือง)\n"
		"4. เลื่อนไปที่บัญชีที่ต้องการ แล้วเลือก Disconnect account (ยกเลิกการเชื่อมต่อบัญชี) แล้วกด OK\n"
		"5. กลับมาที่หน้าต่างนี้ แล้วกดปุ่ม ตรวจหาใหม่\n\n"
		"ไฟล์ใน Google Drive บนคลาวด์ไม่ถูกลบ แต่ไฟล์ที่ยังไม่ได้อัปโหลดเสร็จอาจหายไป ให้รอให้ซิงค์เสร็จก่อน",
		"Disconnect an account in Google Drive for desktop\n\n"
		"1. Press Windows+B, arrow to the Google Drive icon and press Enter\n"
		"2. Choose Settings, then Preferences\n"
		"3. Choose Advanced settings (the gear icon)\n"
		"4. Go to the account, choose Disconnect account and press OK\n"
		"5. Come back to this window and press Detect again\n\n"
		"Files in Google Drive in the cloud are not deleted, but files not yet uploaded may be lost, so wait for syncing to finish first",
	)


def launchDriveForDesktop():
	"""Start Google Drive for desktop (or bring it up if it is already running)."""
	base = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Google", "Drive File Stream")
	candidates = [os.path.join(base, "launch.bat")]
	candidates += sorted(glob.glob(os.path.join(base, "*", "GoogleDriveFS.exe")), reverse=True)
	for path in candidates:
		if os.path.isfile(path):
			try:
				os.startfile(path)
				return True
			except OSError:
				continue
	return False


class ClientIdDialog(wx.Dialog):
	def __init__(self, parent, manager):
		super().__init__(parent, title=L("ตั้งค่า Client ID ของ Google", "Google Client ID setup"))
		self.manager = manager
		main = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		helper.addItem(wx.StaticText(self, label=L(
			"วิธีที่ง่ายที่สุด: กด นำเข้าไฟล์ JSON แล้วเลือกไฟล์ client_secret ที่ดาวน์โหลดจาก Google Cloud",
			"Easiest: press Import JSON file and choose the client_secret file downloaded from Google Cloud")))
		if manager.usingDefault():
			status = L("ตอนนี้ใช้ Client ID ของ DriveAssist (ค่าเริ่มต้น) ไม่ต้องตั้งค่าอะไรเพิ่ม",
				"DriveAssist's built-in Client ID is in use; nothing else is needed")
		elif manager.ownClient():
			status = L("ตอนนี้ใช้ Client ID ของคุณเอง", "Your own Client ID is in use")
		else:
			status = L("ยังไม่มี Client ID", "No Client ID yet")
		helper.addItem(wx.StaticText(self, label=status))
		self.idEdit = helper.addLabeledControl("Client ID:", wx.TextCtrl, size=(480, -1))
		self.idEdit.SetValue(manager.clientId())
		self.secretEdit = helper.addLabeledControl("Client secret:", wx.TextCtrl, style=wx.TE_PASSWORD)
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		importBtn = buttons.addButton(self, label=L("นำเข้าไฟล์ &JSON...", "Import &JSON file..."))
		importBtn.Bind(wx.EVT_BUTTON, self.onImport)
		guideBtn = buttons.addButton(self, label=L("&คู่มือสร้าง Client ID", "Client ID &guide"))
		guideBtn.Bind(wx.EVT_BUTTON, lambda e: compat.browseable(clientGuideText(), "DriveAssist"))
		consoleBtn = buttons.addButton(self, label=L("เปิด Google &Cloud Console", "Open Google &Cloud Console"))
		consoleBtn.Bind(wx.EVT_BUTTON, lambda e: os.startfile(consoleUrl("home", manager.projectId())))
		if manager.defaultClient() and manager.ownClient():
			defaultBtn = buttons.addButton(self, label=L("กลับไปใช้ค่า&เริ่มต้น", "Use &built-in Client ID"))
			defaultBtn.Bind(wx.EVT_BUTTON, self.onUseDefault)
		helper.addItem(buttons)
		helper.addDialogDismissButtons(wx.OK | wx.CANCEL)
		self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)
		main.Add(helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizer(main)
		main.Fit(self)
		self.CentreOnScreen()

	def onImport(self, evt):
		with wx.FileDialog(self, L("เลือกไฟล์ client_secret (.json)", "Choose the client_secret file (.json)"),
				wildcard="JSON (*.json)|*.json", style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			path = d.GetPath()
		try:
			self.manager.importClientJson(path)
		except AuthError as e:
			compat.alert(errorText(e), "DriveAssist", self)
			return
		feedback.notify(L("นำเข้า Client ID แล้ว", "Client ID imported"), "success")
		self.EndModal(wx.ID_OK)

	def onUseDefault(self, evt):
		self.manager.clearClient()
		feedback.notify(L("ใช้ Client ID ของ DriveAssist แล้ว บัญชีที่ Login ไว้ยังใช้ได้ตามเดิม",
			"Using the built-in Client ID. Accounts already signed in keep working"), "success")
		self.EndModal(wx.ID_OK)

	def onOk(self, evt):
		clientId = self.idEdit.GetValue().strip()
		secret = self.secretEdit.GetValue().strip()
		if (clientId == self.manager.clientId() and not secret) or (not clientId and self.manager.usingDefault()):
			self.EndModal(wx.ID_OK)
			return
		try:
			self.manager.setClient(clientId, secret)
		except AuthError as e:
			compat.alert(errorText(e), "DriveAssist", self)
			return
		self.EndModal(wx.ID_OK)


class AccountsDialog(wx.Dialog):
	instance = None

	@classmethod
	def show(cls, plugin):
		if cls.instance:
			cls.instance.Raise()
			return
		gui.mainFrame.prePopup()
		cls.instance = cls(gui.mainFrame, plugin)
		cls.instance.Show()
		gui.mainFrame.postPopup()

	def __init__(self, parent, plugin):
		super().__init__(parent, title=L("DriveAssist - จัดการบัญชี Google", "DriveAssist - Google accounts"))
		self.plugin = plugin
		self.manager = plugin.authManager
		self._cancelLogin = None
		self._desktop = []

		main = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)

		# --- accounts signed in through DriveAssist
		self.apiList = helper.addLabeledControl(
			L("บัญชีที่ Login ผ่าน DriveAssist:", "Accounts signed in through DriveAssist:"),
			wx.ListBox, size=(520, 110))
		apiButtons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		self.addBtn = apiButtons.addButton(self, label=L("&เพิ่มบัญชี (Login)...", "&Add account (sign in)..."))
		self.addBtn.Bind(wx.EVT_BUTTON, self.onAdd)
		self.reloginBtn = apiButtons.addButton(self, label=L("Login &ใหม่", "Sign in a&gain"))
		self.reloginBtn.Bind(wx.EVT_BUTTON, self.onRelogin)
		self.testBtn = apiButtons.addButton(self, label=L("&ตรวจความพร้อม", "&Check setup"))
		self.testBtn.Bind(wx.EVT_BUTTON, self.onTest)
		self.removeBtn = apiButtons.addButton(self, label=L("&ลบบัญชี", "&Remove account"))
		self.removeBtn.Bind(wx.EVT_BUTTON, self.onRemove)
		helper.addItem(apiButtons)

		clientButtons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		b = clientButtons.addButton(self, label=L("ตั้งค่า &Client ID...", "&Client ID setup..."))
		b.Bind(wx.EVT_BUTTON, self.onClient)
		b = clientButtons.addButton(self, label=L("คู่มือสร้าง Client &ID", "Client &ID guide"))
		b.Bind(wx.EVT_BUTTON, lambda e: compat.browseable(clientGuideText(), "DriveAssist"))
		helper.addItem(clientButtons)

		self.statusText = helper.addItem(wx.StaticText(self, label=""))
		helper.addItem(wx.StaticText(self, label=L(
			"ความเป็นส่วนตัว: DriveAssist ทำงานในเครื่องนี้และติดต่อ Google โดยตรง ไม่มีเซิร์ฟเวอร์ของผู้พัฒนา "
			"ไม่ส่งข้อมูลของคุณให้ใคร และเก็บรหัสเข้าถึงแบบเข้ารหัส",
			"Privacy: DriveAssist runs on this computer and talks to Google directly. There is no developer server, "
			"your data is never shared, and access tokens are stored encrypted")))
		privacyBtn = helper.addItem(wx.Button(self, label=L("อ่านนโยบาย&ความเป็นส่วนตัว", "Read the &privacy policy")))
		privacyBtn.Bind(wx.EVT_BUTTON, lambda e: os.startfile(PRIVACY_URL))

		# --- Google Drive for desktop accounts
		self.desktopList = helper.addLabeledControl(
			L("บัญชีใน Google Drive for desktop:", "Accounts in Google Drive for desktop:"),
			wx.ListBox, size=(520, 90))
		desktopButtons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		for label, handler in (
			(L("เพิ่มบัญชีใน Drive for &desktop...", "Add account in Drive for &desktop..."), self.onDesktopAdd),
			(L("ยกเลิกการเชื่อมต่อบัญชี...", "Disconnect account..."), self.onDesktopRemove),
			(L("เปิด Drive for desktop", "Open Drive for desktop"), self.onDesktopLaunch),
			(L("ตรวจหาใ&หม่", "Detect a&gain"), lambda e: self.refreshDesktop(announce=True)),
		):
			btn = desktopButtons.addButton(self, label=label)
			btn.Bind(wx.EVT_BUTTON, handler)
		helper.addItem(desktopButtons)

		closeButtons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		closeBtn = closeButtons.addButton(self, id=wx.ID_CLOSE, label=L("ปิด", "Close"))
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.Close())
		helper.addDialogDismissButtons(closeButtons)
		self.SetEscapeId(wx.ID_CLOSE)
		self.Bind(wx.EVT_CLOSE, self.onClose)

		main.Add(helper.sizer, border=guiHelper.BORDER_FOR_DIALOGS, flag=wx.ALL)
		self.SetSizer(main)
		main.Fit(self)
		self.CentreOnScreen()
		self.refreshApi()
		self.refreshDesktop()
		self.apiList.SetFocus()

	# ------------------------------------------------------------ API accounts

	def refreshApi(self, selectEmail=None):
		self._api = self.manager.accounts()
		labels = []
		for acc in self._api:
			status = L("พร้อมใช้งาน", "ready") if acc.get("status") == "ok" else L("ต้อง Login ใหม่", "needs sign-in")
			labels.append("%s - %s" % (acc["email"], status))
		if labels:
			self.apiList.Set(labels)
			idx = 0
			if selectEmail:
				idx = next((i for i, a in enumerate(self._api) if a["email"] == selectEmail), 0)
			self.apiList.SetSelection(idx)
		else:
			self.apiList.Set([L("ยังไม่มีบัญชี กดปุ่ม เพิ่มบัญชี", "No accounts yet. Press Add account")])
		has = bool(self._api)
		for b in (self.reloginBtn, self.testBtn, self.removeBtn):
			b.Enable(has)
		if self.manager.usingDefault() and not self._cancelLogin:
			self.statusText.SetLabel(L("ใช้ Client ID ของ DriveAssist: กด เพิ่มบัญชี ได้เลย",
				"Using DriveAssist's built-in Client ID: just press Add account"))
		elif not self.manager.clientConfigured():
			self.statusText.SetLabel(L(
				"ยังไม่ได้ตั้งค่า Client ID: กด ตั้งค่า Client ID ก่อนเพิ่มบัญชี",
				"No Client ID yet: press Client ID setup before adding an account"))
		elif not self._cancelLogin:
			self.statusText.SetLabel("")

	def _selectedApi(self):
		idx = self.apiList.GetSelection()
		if 0 <= idx < len(self._api):
			return self._api[idx]["email"]
		return None

	def onClient(self, evt=None):
		with ClientIdDialog(self, self.manager) as d:
			result = d.ShowModal()
		self.refreshApi()
		return result == wx.ID_OK and self.manager.clientConfigured()

	def onAdd(self, evt):
		self._startLogin(None)

	def onRelogin(self, evt):
		email = self._selectedApi()
		if email:
			self._startLogin(email)

	def _startLogin(self, hint):
		if self._cancelLogin:
			# The add button doubles as "cancel" while waiting
			self._cancelLogin.set()
			return
		if not self.manager.clientConfigured():
			if not compat.ask(L(
					"ต้องตั้งค่า Client ID ก่อน Login ครั้งแรก ตั้งค่าตอนนี้เลยไหม?",
					"A Client ID is needed before the first sign-in. Set it up now?"),
					"DriveAssist", self):
				return
			if not self.onClient():
				return
		self._cancelLogin = threading.Event()
		self.addBtn.SetLabel(L("&ยกเลิกการ Login", "C&ancel sign-in"))
		msg = L(
			"เปิดหน้าลงชื่อเข้าใช้ในเบราว์เซอร์แล้ว เลือกบัญชีและกดอนุญาต แล้วกลับมาที่นี่",
			"The sign-in page has opened in your browser. Choose the account, allow access, then come back here")
		self.statusText.SetLabel(msg)
		feedback.notify(msg, "start")
		self.manager.login(lambda email, err: wx.CallAfter(self._loginDone, email, err),
			self._cancelLogin, loginHint=hint)

	def _loginDone(self, email, err):
		self._cancelLogin = None
		if not self:  # window was closed
			return
		self.addBtn.SetLabel(L("&เพิ่มบัญชี (Login)...", "&Add account (sign in)..."))
		if err:
			text = errorText(err)
			self.statusText.SetLabel(text)
			feedback.error(text)
		else:
			text = L("Login สำเร็จ: ", "Signed in: ") + email
			self.statusText.SetLabel(text)
			feedback.notify(text, "success")
			wx.CallLater(1500, self.checkReadiness, email)
		self.refreshApi(selectEmail=email)
		self.Raise()
		self.apiList.SetFocus()

	def onTest(self, evt):
		email = self._selectedApi()
		if email:
			self.checkReadiness(email)

	def checkReadiness(self, email):
		"""Check the Drive API is enabled and the project is published; offer the exact console page."""
		if not self:
			return
		feedback.notify(L("กำลังตรวจความพร้อมของ ", "Checking ") + email, "start")

		def work():
			try:
				info = self.manager.about(email)
			except AuthError as e:
				wx.CallAfter(self._testDone, email, None, e)
				return
			wx.CallAfter(self._testDone, email, info, None)

		threading.Thread(target=work, daemon=True).start()

	def _testDone(self, email, info, err):
		if not self:
			return
		acc = self.manager.account(email) or {}
		client = acc.get("client") or {}
		project = client.get("project_id", "")
		ownProject = not client.get("default")
		if err:
			code = getattr(err, "code", "")
			if code in ("accessNotConfigured", "SERVICE_DISABLED", "PERMISSION_DENIED", "403") and ownProject:
				if compat.ask(L(
						"ยังไม่ได้เปิดใช้ Google Drive API ในโปรเจกต์ Google Cloud ของคุณ\n"
						"เปิดหน้าเปิดใช้งานในเบราว์เซอร์ตอนนี้ไหม? (กดปุ่ม Enable แล้วกลับมากด ตรวจความพร้อม อีกครั้ง)",
						"The Google Drive API is not enabled in your Google Cloud project.\n"
						"Open the page to enable it now? (Press Enable, then come back and press Check setup again)"),
						"DriveAssist", self):
					os.startfile(consoleUrl("driveApi", project))
			else:
				feedback.error(errorText(err))
		else:
			quota = info.get("storageQuota", {})
			used = int(quota.get("usage", 0))
			limit = int(quota.get("limit", 0) or 0)
			name = info.get("user", {}).get("displayName", "")
			if limit:
				space = L("ใช้ไป %s จาก %s", "used %s of %s") % (backend.formatSize(used), backend.formatSize(limit))
			else:
				space = L("ใช้ไป %s (ไม่จำกัดพื้นที่)", "used %s (unlimited)") % backend.formatSize(used)
			feedback.notify(L("เชื่อมต่อสำเร็จ: %s, %s", "Connected: %s, %s") % (name or email, space), "success")
			if acc.get("testing") and ownProject:
				if compat.ask(L(
						"โปรเจกต์ Google Cloud ของคุณยังอยู่ในโหมด Testing สิทธิ์ของบัญชีนี้จะหมดอายุใน 7 วัน\n"
						"เปิดหน้า Audience เพื่อกด Publish app ตอนนี้ไหม? หลัง Publish แล้วให้กด Login ใหม่ หนึ่งครั้ง",
						"Your Google Cloud project is still in Testing; this account's access expires in 7 days.\n"
						"Open the Audience page to press Publish app now? After publishing, press Sign in again once"),
						"DriveAssist", self):
					os.startfile(consoleUrl("audience", project))
			elif not acc.get("testing"):
				wx.CallLater(1500, feedback.say, L("ตั้งค่าครบแล้ว พร้อมใช้งาน", "Setup complete and ready"))
		self.refreshApi(selectEmail=email)

	def onRemove(self, evt):
		email = self._selectedApi()
		if not email:
			return
		if not compat.ask(L(
				"ลบบัญชี %s ออกจาก DriveAssist และยกเลิกสิทธิ์ที่ให้ไว้กับ Google?\nไฟล์ใน Google Drive ไม่ได้รับผลกระทบ",
				"Remove %s from DriveAssist and revoke the access given to it?\nFiles in Google Drive are not affected") % email,
				L("ยืนยันการลบบัญชี", "Confirm removal"), self):
			return

		def work():
			revoked = self.manager.remove(email)
			wx.CallAfter(self._removeDone, email, revoked)

		threading.Thread(target=work, daemon=True).start()

	def _removeDone(self, email, revoked):
		if revoked:
			feedback.notify(L("ลบบัญชี %s แล้ว", "Removed %s") % email, "success")
		else:
			feedback.notify(L(
				"ลบบัญชี %s จาก DriveAssist แล้ว แต่ยกเลิกสิทธิ์ที่ Google ไม่สำเร็จ ยกเลิกเองได้ที่ myaccount.google.com/connections",
				"Removed %s from DriveAssist, but revoking at Google failed. You can revoke it at myaccount.google.com/connections",
			) % email, "error")
		if self:
			self.refreshApi()
			self.apiList.SetFocus()

	# ------------------------------------------------------------ Drive for desktop

	def refreshDesktop(self, announce=False):
		accounts = backend.detectAccounts()
		self._desktop = list(accounts)
		if self._desktop:
			self.desktopList.Set([lay.describe() for lay in self._desktop])
			self.desktopList.SetSelection(0)
		else:
			self.desktopList.Set([L("ไม่พบบัญชี", "No accounts found")])
		if announce:
			feedback.say(L("พบ %d บัญชีใน Drive for desktop", "Found %d accounts in Drive for desktop") % len(self._desktop))

	def onDesktopAdd(self, evt):
		compat.browseable(desktopAddGuide(), L("เพิ่มบัญชีใน Drive for desktop", "Add account in Drive for desktop"))

	def onDesktopRemove(self, evt):
		compat.browseable(desktopRemoveGuide(), L("ยกเลิกการเชื่อมต่อบัญชี", "Disconnect account"))

	def onDesktopLaunch(self, evt):
		if launchDriveForDesktop():
			feedback.notify(L(
				"เปิด Drive for desktop แล้ว กด Windows+B เพื่อหาไอคอนในพื้นที่แจ้งเตือน",
				"Drive for desktop started. Press Windows+B to find its icon in the notification area"), "open")
		else:
			feedback.error(L(
				"ไม่พบโปรแกรม Google Drive for desktop ในเครื่องนี้ ดาวน์โหลดได้ที่ google.com/drive/download",
				"Google Drive for desktop is not installed. Download it from google.com/drive/download"))

	def onClose(self, evt):
		if self._cancelLogin:
			self._cancelLogin.set()
		AccountsDialog.instance = None
		self.Destroy()

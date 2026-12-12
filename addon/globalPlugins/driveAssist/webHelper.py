# DriveAssist - Web Helper for drive.google.com
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Drives Google Drive on the web through its own keyboard shortcuts.

Using the published shortcuts (instead of reading the page structure) keeps the
helper working when Google changes the page layout. If Google changes a shortcut,
only the WEB_COMMANDS table below needs updating."""

import ctypes

import api
import browseMode
import core

from . import feedback
from .lang import L

BROWSERS = ("chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "thorium", "waterfox")

# layer key -> (key sequence sent to Drive, switch to focus mode?, Thai message, English message)
WEB_COMMANDS = {
	"1": (["alt+g", "n"], True, "ไปที่แถบนำทาง (โฟลเดอร์)", "Navigation panel (folders)"),
	"2": (["alt+g", "i"], True, "ไปที่รายการไฟล์", "Items list"),
	"3": (["alt+g", "d"], True, "ไปที่แผงรายละเอียด", "Details pane"),
	"4": (["alt+g", "t"], False, "ไปที่แถบด้านบน", "Top bar"),
	"5": (["alt+g", "u"], True, "สถานะการอัปโหลด", "Upload status"),
	"6": (["alt+g", "a"], True, "สถานะการดาวน์โหลด", "Download status"),
	"k": (["/"], True, "ช่องค้นหา", "Search box"),
	"e": (["control+alt+a"], True, "เปิดหน้าต่างแชร์", "Share dialog"),
	"c": (["control+alt+l"], False, None, None),  # handled specially: reads the clipboard
	"v": (["control+alt+m"], True, "ย้ายไปยังโฟลเดอร์", "Move to folder"),
	"b": (["control+alt+s"], False, "ติดดาวหรือเอาดาวออกแล้ว", "Star toggled"),
	"n": (["alt+n"], True, "เมนูสร้างใหม่", "New menu"),
	"o": (["alt+a"], True, "เมนูการทำงานเพิ่มเติม", "More actions menu"),
	"g": (["alt+r"], True, "เมนูเรียงลำดับ", "Sort menu"),
	"i": (["alt+v", "d"], False, "แสดงหรือซ่อนแผงรายละเอียด", "Details pane shown or hidden"),
	"j": (["alt+v", "l"], False, "สลับมุมมองตารางและรายการ", "Switched grid or list view"),
	"y": (["alt+g", "k"], False, None, None),  # Drive speaks its last message itself
	"x": (["control+alt+p"], True, "ตัวอย่างไฟล์", "Preview"),
}

WEB_LAYER_GESTURES = {"kb:" + k: "webCommand" for k in WEB_COMMANDS}


def _documentUrl(obj):
	ti = getattr(obj, "treeInterceptor", None)
	root = getattr(ti, "rootNVDAObject", None)
	candidates = [root] if root else []
	# Walk up a few levels as a fallback (dialogs without a tree interceptor)
	parent = obj
	for _i in range(30):
		if parent is None:
			break
		candidates.append(parent)
		parent = parent.parent
	for o in candidates:
		try:
			value = o.value or ""
		except Exception:
			continue
		if value.startswith("http"):
			return value
	return ""


def onDrivePage():
	obj = api.getFocusObject()
	if obj is None:
		return False
	try:
		if obj.appModule.appName not in BROWSERS:
			return False
	except Exception:
		return False
	if "drive.google.com" in _documentUrl(obj):
		return True
	fg = api.getForegroundObject()
	title = ((fg.name if fg else "") or "").lower()
	return "google drive" in title or "google ไดรฟ์" in title


def _ensureFocusMode():
	obj = api.getFocusObject()
	ti = getattr(obj, "treeInterceptor", None)
	if isinstance(ti, browseMode.BrowseModeDocumentTreeInterceptor) and not ti.passThrough:
		ti.passThrough = True
		browseMode.reportPassThrough(ti)


MODIFIER_VK = {"control": 0x11, "alt": 0x12, "shift": 0x10}
SPECIAL_VK = {"/": 0xBF}
KEYEVENTF_KEYUP = 0x0002


def _press(name):
	"""Send one key combination by virtual-key code.

	Virtual-key codes are used instead of characters so the shortcuts also work
	while the Thai keyboard layout is active."""
	parts = name.split("+")
	main = parts[-1]
	mods = [MODIFIER_VK[m] for m in parts[:-1]]
	vk = SPECIAL_VK.get(main) or ord(main.upper())
	user32 = ctypes.windll.user32
	for m in mods:
		user32.keybd_event(m, 0, 0, 0)
	user32.keybd_event(vk, 0, 0, 0)
	user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
	for m in reversed(mods):
		user32.keybd_event(m, 0, KEYEVENTF_KEYUP, 0)


def _sendSequence(keys, then=None, delay=90):
	if not keys:
		if then:
			core.callLater(250, then)
		return
	_press(keys[0])
	core.callLater(delay, _sendSequence, keys[1:], then, delay)


def run(letter, plugin):
	if not onDrivePage():
		feedback.error(L(
			"คำสั่งนี้ใช้ได้บนหน้าเว็บ Google Drive เท่านั้น เปิด drive.google.com ในเบราว์เซอร์ก่อน",
			"This command works only on the Google Drive website. Open drive.google.com in your browser first",
		))
		return
	entry = WEB_COMMANDS.get(letter)
	if not entry:
		return
	keys, focusMode, th, en = entry
	if focusMode:
		_ensureFocusMode()
	if letter == "c":
		_copyLinks(plugin)
		return
	feedback.play("open")

	def announce():
		if th:
			feedback.notify(L(th, en), "success")

	core.callLater(60, _sendSequence, keys, announce if th else None)


def _copyLinks(plugin):
	try:
		before = api.getClipData() or ""
	except Exception:
		before = ""

	def check():
		try:
			text = api.getClipData() or ""
		except Exception:
			text = ""
		links = [line.strip() for line in text.splitlines() if line.strip().startswith("http")]
		if links and text != before:
			plugin.lastLink = "\n".join(links)
			if len(links) == 1:
				feedback.notify(L("คัดลอกลิงก์แล้ว", "Link copied"), "success")
			else:
				feedback.notify(L("คัดลอกลิงก์ %d รายการ", "Copied %d links") % len(links), "success")
		else:
			feedback.error(L(
				"ยังไม่ได้คัดลอกลิงก์ ให้เลือกไฟล์ในรายการก่อน (NVDA+Shift+G ตามด้วย 2 เพื่อไปที่รายการไฟล์)",
				"No link copied. Select a file in the list first (NVDA+Shift+G then 2 goes to the items list)",
			))

	core.callLater(60, _sendSequence, ["control+alt+l"], lambda: core.callLater(400, check))


def helpText():
	return L(
		"\n\nคีย์ Web Helper (ใช้ได้เมื่ออยู่บนหน้าเว็บ Google Drive)\n"
		"กด NVDA+Shift+G แล้วตามด้วย:\n\n"
		"1: แถบนำทาง (โฟลเดอร์)\n"
		"2: รายการไฟล์\n"
		"3: แผงรายละเอียด\n"
		"4: แถบด้านบน\n"
		"5: สถานะการอัปโหลด\n"
		"6: สถานะการดาวน์โหลด\n"
		"K: ช่องค้นหา\n"
		"E: แชร์ไฟล์ที่เลือก\n"
		"C: คัดลอกลิงก์ของไฟล์ที่เลือก\n"
		"V: ย้ายไฟล์ที่เลือกไปโฟลเดอร์อื่น\n"
		"B: ติดดาวหรือเอาดาวออก\n"
		"N: เมนูสร้างใหม่ (เอกสาร ชีต โฟลเดอร์ อัปโหลด)\n"
		"O: เมนูการทำงานเพิ่มเติมของไฟล์ที่เลือก\n"
		"G: เมนูเรียงลำดับ\n"
		"I: แสดงหรือซ่อนแผงรายละเอียด\n"
		"J: สลับมุมมองตารางและรายการ\n"
		"X: ดูตัวอย่างไฟล์\n"
		"Y: อ่านข้อความแจ้งเตือนล่าสุดของ Drive\n\n"
		"คำสั่งที่ไปยังรายการหรือหน้าต่างจะสลับเป็นโหมดโฟกัสให้เอง",
		"\n\nWeb Helper keys (on the Google Drive website)\n"
		"Press NVDA+Shift+G, then:\n\n"
		"1: navigation panel (folders)\n"
		"2: items list\n"
		"3: details pane\n"
		"4: top bar\n"
		"5: upload status\n"
		"6: download status\n"
		"K: search box\n"
		"E: share the selected items\n"
		"C: copy links of the selected items\n"
		"V: move the selected items to another folder\n"
		"B: star or unstar\n"
		"N: New menu (document, sheet, folder, upload)\n"
		"O: more actions menu for the selected items\n"
		"G: sort menu\n"
		"I: show or hide the details pane\n"
		"J: switch grid and list view\n"
		"X: preview\n"
		"Y: read Drive's last message\n\n"
		"Commands that move into a list or dialog switch to focus mode for you",
	)

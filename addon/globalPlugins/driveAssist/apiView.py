# DriveAssist - Drive Commander behaviour for online (API) accounts
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Commander delegates every command to this class while an online account is shown.
All network calls run in background threads; results come back with wx.CallAfter."""

import copy
import os
import threading

import api
import ui
import wx

from . import backend_local as local
from . import compat
from . import feedback
from .accountsDialog import errorText
from .lang import L, conf


def ocrLanguage():
	try:
		value = conf()["ocrLanguage"]
	except Exception:
		value = "th"
	return None if value == "auto" else value
from .transfers import Job


class ApiView:
	def __init__(self, dlg, account):
		self.dlg = dlg
		self.account = account
		self.client = account.client
		self.stack = []  # entries: {"kind": "section"|"folder"|"search", ...}
		self.items = []

	# ------------------------------------------------------------ helpers

	@property
	def plugin(self):
		return self.dlg.plugin

	def _top(self):
		return self.stack[-1] if self.stack else None

	def _currentFolder(self):
		top = self._top()
		if top and top["kind"] == "folder":
			return top
		return None

	def _sectionKey(self):
		for entry in self.stack:
			if entry["kind"] == "section":
				return entry["key"]
		return None

	def _crumbs(self):
		parts = []
		if self.account.showName:
			parts.append(self.account.name)
		for entry in self.stack:
			parts.append(entry.get("label") or entry.get("name", ""))
		return " > ".join(p for p in parts if p)

	def _run(self, startMsg, work, onResult, quiet=False):
		self.dlg._generation += 1
		gen = self.dlg._generation
		if startMsg and not quiet:
			feedback.notify(startMsg, "start")
		elif not quiet:
			feedback.play("start")

		def worker():
			try:
				result, error = work(), None
			except Exception as e:  # AuthError or unexpected
				result, error = None, e
			wx.CallAfter(self._deliver, gen, onResult, result, error)

		threading.Thread(target=worker, daemon=True).start()

	def _deliver(self, gen, onResult, result, error):
		if not self.dlg or gen != self.dlg._generation or self.dlg.apiView is not self:
			return
		if error is not None:
			feedback.error(errorText(error))
			return
		onResult(result)

	def _show(self, items, announceName=None, selectId=None, sort=True, focusList=True):
		if sort:
			items = local.sortItems(items, self.dlg.sortKey, self.dlg.sortReverse)
		self.items = items
		self.dlg.items = items
		self.dlg.mode = "api"
		self.dlg.locationText.SetValue(self._crumbs() + self.dlg._filterSuffix())
		top = self._top()
		withLocation = bool(top and top["kind"] in ("section", "search") and top.get("key") != "shared")
		self.dlg._populate(items, withLocation=withLocation, selectPath=("api:" + selectId) if selectId else None)
		self.dlg.recordLocation({"account": self.account.key, "stack": copy.deepcopy(self.stack)})
		shown = self.dlg.items
		key = self._sectionKey()
		if key:
			self.dlg._selectChoice(key)
		if focusList:
			self.dlg.list.SetFocus()
		name = announceName or (top.get("label") or top.get("name", "")) if top else ""
		if shown:
			msg = L("%s, %d รายการ", "%s, %d items") % (name, len(shown))
		elif items:
			msg = L("%s, ไม่มีรายการตรงกับตัวกรอง", "%s, nothing matches the filter") % name
		else:
			msg = L("%s, ว่าง", "%s, empty") % name
		if self.account.showName and self.dlg._announcedAccount != self.account.key:
			msg = L("บัญชี ", "Account ") + self.account.name + ", " + msg
		self.dlg._announcedAccount = self.account.key
		wx.CallLater(200, ui.message, msg)

	def _focused(self):
		return self.dlg.focusedItem()

	def _selected(self):
		return self.dlg.selectedItems()

	def _require(self):
		item = self._focused()
		if not item:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
		return item

	def _requireFolder(self):
		folder = self._currentFolder()
		if not folder:
			feedback.say(L(
				"ทำได้เฉพาะเมื่ออยู่ในโฟลเดอร์ ให้เข้าโฟลเดอร์ก่อน หรือไปที่ไดรฟ์ของฉันด้วย Alt+1",
				"Only available inside a folder. Open a folder first, or go to My Drive with Alt+1"))
		return folder

	def _what(self, items):
		return items[0].displayName() if len(items) == 1 else (L("%d รายการ", "%d items") % len(items))

	def _withAccount(self, url):
		return local.withAccount(url, self.account.email)

	# ------------------------------------------------------------ navigation

	def openSection(self, key, focusList=True):
		section = self.account.section(key)
		if section is None:
			return
		if key == "my":
			self.stack = [{"kind": "section", "key": "my", "label": section.label},
				{"kind": "folder", "id": "root", "name": "", "driveId": None}]
			self._loadFolder(focusList=focusList, announceName=section.label)
			return
		self.stack = [{"kind": "section", "key": key, "label": section.label}]
		self._loadSection(key, focusList)

	def _loadSection(self, key, focusList=True, selectId=None):
		count = conf()["recentCount"]
		work = {
			"sharedWithMe": self.client.sharedWithMe,
			"starred": self.client.starred,
			"trash": self.client.trash,
			"recent": lambda: self.client.recent(count),
			"shared": self.client.drives,
		}[key]
		label = self.account.section(key).label
		sort = key in ("starred", "shared")
		self._run(L("กำลังโหลด ", "Loading ") + label, work,
			lambda items: self._show(items, selectId=selectId, sort=sort, focusList=focusList), quiet=True)

	def _loadFolder(self, selectId=None, focusList=True, announceName=None):
		folder = self._currentFolder()
		self._run(None, lambda: self.client.listFolder(folder["id"], folder.get("driveId")),
			lambda items: self._show(items, announceName=announceName, selectId=selectId, focusList=focusList),
			quiet=True)

	def refresh(self):
		top = self._top()
		focused = self._focused()
		selectId = focused.id if focused else None
		if not top:
			return
		if top["kind"] == "folder":
			self._loadFolder(selectId=selectId)
		elif top["kind"] == "section":
			self._loadSection(top["key"], selectId=selectId)
		elif top["kind"] == "search":
			self._search(top["query"])

	def showRecent(self, focusList=True):
		self.openSection("recent", focusList)

	def openSelected(self):
		item = self._require()
		if not item:
			return
		if item.isDir:
			self.stack.append({"kind": "folder", "id": item.targetId, "name": item.name, "driveId": item.driveId})
			self._loadFolder()
			return
		link = item.link or "https://drive.google.com/open?id=" + item.targetId
		os.startfile(self._withAccount(link))
		feedback.notify(L("กำลังเปิด ", "Opening ") + item.name + L(" ในเบราว์เซอร์", " in the browser"), "open")

	def goUp(self):
		if len(self.stack) <= 1 or (len(self.stack) == 2 and self.stack[0].get("key") == "my"):
			feedback.play("empty")
			feedback.say(L("อยู่ระดับบนสุดแล้ว", "Already at the top"))
			return
		left = self.stack.pop()
		top = self._top()
		selectId = left.get("id")
		if top["kind"] == "folder":
			self._loadFolder(selectId=selectId)
		elif top["kind"] == "section":
			self._loadSection(top["key"], selectId=selectId)
		elif top["kind"] == "search":
			self._search(top["query"], selectId=selectId)

	def goToContainingFolder(self):
		item = self._require()
		if not item:
			return
		if not item.parents:
			feedback.say(L("ไม่ทราบโฟลเดอร์ที่เก็บไฟล์นี้", "The containing folder is not known"))
			return

		def work():
			return self.client.get(item.parents[0])

		def done(parent):
			label = self.account.section("my").label
			self.stack = [{"kind": "section", "key": "my", "label": label},
				{"kind": "folder", "id": parent.id, "name": parent.name, "driveId": parent.driveId}]
			self._loadFolder(selectId=item.id)

		self._run(None, work, done, quiet=True)

	def reportLocation(self):
		feedback.say(self._crumbs())

	def searchDialog(self, allAccounts=False):
		with wx.TextEntryDialog(self.dlg, L(
				"ค้นหาในชื่อและเนื้อหาไฟล์ของ %s:", "Search names and contents in %s:") % self.account.email,
				L("ค้นหา", "Search")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			query = d.GetValue().strip()
		if query:
			self._search(query, push=True)

	def _search(self, query, push=False, selectId=None):
		def done(items):
			if push:
				self.stack.append({"kind": "search", "query": query, "label": L("ผลการค้นหา: ", "Search: ") + query})
			self._show(items, selectId=selectId, sort=False)
			if not items:
				feedback.play("empty")

		self._run(L("กำลังค้นหา ", "Searching for ") + query, lambda: self.client.search(query), done)

	def setSort(self, key):
		dlg = self.dlg
		if dlg.sortKey == key:
			dlg.sortReverse = not dlg.sortReverse
		else:
			dlg.sortKey = key
			dlg.sortReverse = key in ("date", "size")
		focused = self._focused()
		items = local.sortItems(getattr(dlg, "allItems", self.items), dlg.sortKey, dlg.sortReverse)
		self.items = items
		dlg.items = items
		top = self._top()
		dlg._populate(items, withLocation=bool(top and top["kind"] != "folder"),
			selectPath=focused.path if focused else None)
		feedback.say(L("เรียงใหม่แล้ว", "Sorted"))

	# ------------------------------------------------------------ file commands

	def info(self):
		item = self._require()
		if not item:
			return
		parts = [item.name, item.kind()]
		if not item.isDir and not item.isGoogleNative:
			parts.append(L("ขนาด ", "size ") + local.formatSize(item.size))
		if item.owner():
			parts.append(L("เจ้าของ ", "owner ") + item.owner())
		modifier = (item.data.get("lastModifyingUser") or {}).get("displayName")
		parts.append(L("แก้ไขล่าสุด ", "modified ") + local.formatDate(item.mtime) +
			((L(" โดย ", " by ") + modifier) if modifier else ""))
		if item.ctime:
			parts.append(L("สร้างเมื่อ ", "created ") + local.formatDate(item.ctime))
		if item.data.get("shared"):
			parts.append(L("แชร์อยู่", "shared"))
		if item.trashed:
			parts.append(L("อยู่ในถังขยะ", "in trash"))
		feedback.say(", ".join(parts))

	def copyLink(self):
		item = self._require()
		if not item:
			return
		link = item.link or "https://drive.google.com/open?id=" + item.targetId
		api.copyToClip(link)
		self.plugin.lastLink = link
		feedback.notify(L("คัดลอกลิงก์ของ ", "Copied link to ") + item.name, "success")

	def openInBrowser(self):
		item = self._require()
		if item:
			link = item.link or "https://drive.google.com/open?id=" + item.targetId
			os.startfile(self._withAccount(link))
			feedback.notify(L("เปิด ", "Opening ") + item.name, "open")

	def rename(self):
		item = self._require()
		if not item:
			return
		if item.isDrive or item.caps.get("canRename") is False:
			feedback.error(L("คุณไม่มีสิทธิ์เปลี่ยนชื่อรายการนี้", "You cannot rename this item"))
			return
		with wx.TextEntryDialog(self.dlg, L("ชื่อใหม่:", "New name:"), L("เปลี่ยนชื่อ", "Rename"), value=item.name) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			name = d.GetValue().strip()
		if not name or name == item.name:
			return
		oldName, client = item.name, self.client

		def done(new):
			self.plugin.undoStack.push(L("เปลี่ยนชื่อเป็น ", "rename to ") + name,
				lambda: client.rename(item.id, oldName), background=True)
			feedback.notify(L("เปลี่ยนชื่อเป็น ", "Renamed to ") + name, "success")
			self._reload(new.id)

		self._run(None, lambda: client.rename(item.id, name), done, quiet=True)

	def _reload(self, selectId=None):
		top = self._top()
		if top and top["kind"] == "folder":
			self._loadFolder(selectId=selectId)
		elif top and top["kind"] == "section":
			self._loadSection(top["key"], selectId=selectId)
		elif top and top["kind"] == "search":
			self._search(top["query"], selectId=selectId)

	def newFolder(self):
		folder = self._requireFolder()
		if not folder:
			return
		with wx.TextEntryDialog(self.dlg, L("ชื่อโฟลเดอร์ใหม่:", "New folder name:"), L("โฟลเดอร์ใหม่", "New folder"),
				value=L("โฟลเดอร์ใหม่", "New folder")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			name = d.GetValue().strip()
		if not name:
			return
		client = self.client

		def done(new):
			self.plugin.undoStack.push(L("สร้างโฟลเดอร์ ", "create folder ") + name,
				lambda: client.setTrashed(new.id, True), background=True)
			feedback.notify(L("สร้างโฟลเดอร์ ", "Created folder ") + name, "success")
			self._reload(new.id)

		self._run(None, lambda: client.createFolder(folder["id"], name), done, quiet=True)

	def delete(self):
		items = self._selected()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		what = self._what(items)
		inTrash = self._sectionKey() == "trash"
		if inTrash:
			msg = L("ลบ %s ถาวร?\nลบแล้วกู้คืนไม่ได้", "Delete %s forever?\nThis cannot be undone") % what
		else:
			msg = L("ย้าย %s ไปถังขยะ?\nกู้คืนได้ภายใน 30 วัน", "Move %s to the trash?\nIt can be restored within 30 days") % what
		if (inTrash or conf()["confirmDelete"]) and not compat.ask(msg, L("ยืนยันการลบ", "Confirm delete"), self.dlg):
			return

		def work():
			for it in items:
				if inTrash:
					self.client.deleteForever(it.id)
				else:
					self.client.setTrashed(it.id, True)

		def done(_r):
			if not inTrash:
				client, ids = self.client, [it.id for it in items]

				def restore():
					for fileId in ids:
						client.setTrashed(fileId, False)

				self.plugin.undoStack.push(L("ลบ ", "delete ") + what, restore, background=True)
			feedback.notify((L("ลบถาวรแล้ว: ", "Deleted forever: ") if inTrash else L("ย้ายไปถังขยะแล้ว: ", "Moved to trash: ")) + what, "success")
			self._reload()

		self._run(None, work, done, quiet=True)

	def restore(self):
		if self._sectionKey() != "trash":
			feedback.say(L("กู้คืนได้จากถังขยะ กด Alt+6 เพื่อไปที่ถังขยะ", "Restore works in the Trash. Press Alt+6 to open it"))
			return
		items = self._selected()
		if not items:
			return
		what = self._what(items)

		def work():
			for it in items:
				self.client.setTrashed(it.id, False)

		self._run(None, work, lambda _r: (feedback.notify(L("กู้คืนแล้ว: ", "Restored: ") + what, "success"), self._reload()), quiet=True)

	def toggleStar(self):
		items = self._selected()
		if not items:
			return
		newState = not items[0].starred

		def work():
			for it in items:
				self.client.setStarred(it.id, newState)

		def done(_r):
			what = self._what(items)
			client, ids = self.client, [it.id for it in items]

			def revert():
				for fileId in ids:
					client.setStarred(fileId, not newState)

			self.plugin.undoStack.push((L("ติดดาว ", "star ") if newState else L("เอาดาวออก ", "unstar ")) + what, revert, background=True)
			feedback.notify((L("ติดดาว ", "Starred ") if newState else L("เอาดาวออก ", "Unstarred ")) + what, "success")
			self._reload(items[0].id)

		self._run(None, work, done, quiet=True)

	# ------------------------------------------------------------ clipboard

	def copyOrCut(self, cut):
		items = self._selected()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		self.plugin.apiClipboard = (self.account.key, items, cut, self.client)
		self.plugin.clipboardKind = "api"
		from . import winclip
		self.plugin.clipSeq = winclip.sequence()
		what = self._what(items)
		feedback.notify((L("ตัด ", "Cut ") if cut else L("คัดลอก ", "Copied ")) + what, "success")
		if not cut:
			self._prepareForExplorer(items, what)

	def _prepareForExplorer(self, items, what):
		"""Download a copy in the background and put it on the Windows clipboard,
		so Ctrl+V also works in File Explorer, on the desktop or in an e-mail."""
		import tempfile
		import time
		skipped = [it for it in items if it.isGoogleNative and not it.exportFormats()]
		items = [it for it in items if it not in skipped]
		if not items:
			return
		target = os.path.join(tempfile.gettempdir(), "DriveAssist", "clipboard", time.strftime("%Y%m%d-%H%M%S"))
		os.makedirs(target, exist_ok=True)
		plugin = self.plugin
		clipKey = plugin.apiClipboard

		def done(job):
			if job.cancelled or plugin.apiClipboard is not clipKey:
				return  # something else was copied meanwhile
			from . import winclip
			paths = [os.path.join(target, name) for name in sorted(os.listdir(target))]

			def ready(seq):
				if seq is None:
					return
				plugin.clipSeq = seq
				feedback.notify(L(
					"%s พร้อมวางใน File Explorer แล้ว กด Ctrl+V ในโฟลเดอร์ที่ต้องการ",
					"%s is ready to paste in File Explorer: press Ctrl+V in any folder") % what, "success")

			winclip.setFilesAsync(paths, False, ready)

		enqueueDownload(plugin, self.client, items, target, onDone=done,
			label=L("เตรียมวาง ", "Preparing to paste ") + what)

	def paste(self):
		folder = self._requireFolder()
		if not folder:
			return
		from . import winclip
		winclip.externalFilesAsync(self.plugin, lambda result: self._pasteWith(folder, result))

	def _pasteWith(self, folder, result):
		if not self.dlg or self.dlg.apiView is not self:
			return
		external, _externalCut = result
		if external:
			# Files copied in File Explorer (or elsewhere): upload them here
			self.uploadPaths([p for p in external if os.path.exists(p)])
			return
		if getattr(self.plugin, "clipboardKind", None) == "local" and self.plugin.clipboard:
			paths, _cut = self.plugin.clipboard
			self.uploadPaths([p for p in paths if os.path.exists(p)])
			return
		clip = getattr(self.plugin, "apiClipboard", None)
		if not clip:
			feedback.say(L("ยังไม่ได้คัดลอกหรือตัดรายการใด", "Nothing has been copied or cut"))
			return
		accountKey, items, cut, _client = clip
		if accountKey != self.account.key:
			feedback.error(L(
				"คัดลอกข้ามบัญชีออนไลน์โดยตรงยังไม่ได้ ให้ดาวน์โหลดก่อนแล้วอัปโหลดไปบัญชีปลายทาง",
				"Copying directly between online accounts is not supported yet. Download first, then upload"))
			return
		folders = [it for it in items if it.isDir and not cut]
		items = [it for it in items if cut or not it.isDir]
		if folders:
			feedback.say(L("Google Drive ไม่รองรับการคัดลอกโฟลเดอร์ ข้าม %d โฟลเดอร์", "Google Drive cannot copy folders; skipped %d") % len(folders))
		if not items:
			return
		what = self._what(items)

		def work():
			for it in items:
				if cut:
					self.client.move(it.id, folder["id"], it.parents)
				else:
					self.client.copy(it.id, folder["id"])

		def done(_r):
			feedback.notify((L("ย้ายแล้ว: ", "Moved: ") if cut else L("คัดลอกแล้ว: ", "Copied: ")) + what, "success")
			if cut:
				client, target = self.client, folder["id"]
				moved = [(it.id, list(it.parents)) for it in items]

				def moveBack():
					for fileId, parents in moved:
						client.move(fileId, parents[0] if parents else "root", [target])

				self.plugin.undoStack.push(L("ย้าย ", "move ") + what, moveBack, background=True)
				self.plugin.apiClipboard = None
			self._reload()

		self._run(None, work, done, quiet=True)

	# ------------------------------------------------------------ transfers

	def uploadDialog(self):
		if not self._requireFolder():
			return
		with wx.FileDialog(self.dlg, L("เลือกไฟล์ที่จะอัปโหลด", "Choose files to upload"),
				style=wx.FD_OPEN | wx.FD_MULTIPLE | wx.FD_FILE_MUST_EXIST) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			paths = d.GetPaths()
		self.uploadPaths(paths)

	def uploadFolderDialog(self):
		if not self._requireFolder():
			return
		with wx.DirDialog(self.dlg, L("เลือกโฟลเดอร์ที่จะอัปโหลด", "Choose a folder to upload")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			path = d.GetPath()
		self.uploadPaths([path])

	def uploadPaths(self, paths, folderId=None):
		folder = self._currentFolder()
		if folderId is None:
			if not folder:
				self._requireFolder()
				return
			folderId = folder["id"]
		if not paths:
			return
		client = self.client
		total = 0
		for p in paths:
			if os.path.isdir(p):
				for dirpath, _d, files in os.walk(p):
					total += sum(os.path.getsize(os.path.join(dirpath, f)) for f in files)
			else:
				total += os.path.getsize(p)

		def upOne(job, path, parentId):
			if job.cancelled:
				return
			if os.path.isdir(path):
				newFolder = client.createFolder(parentId, os.path.basename(path.rstrip("\\/")))
				for entry in sorted(os.listdir(path)):
					upOne(job, os.path.join(path, entry), newFolder.id)
			else:
				job.currentName = os.path.basename(path)
				try:
					client.upload(path, parentId, job)
				except Exception as e:
					job.errors.append("%s: %s" % (job.currentName, getattr(e, "message", "") or e))

		def work(job):
			for p in paths:
				upOne(job, p, folderId)

		what = os.path.basename(paths[0].rstrip("\\/")) if len(paths) == 1 else (L("%d รายการ", "%d items") % len(paths))
		self.plugin.transfers.enqueue(Job("custom", label=L("อัปโหลด ", "Upload ") + what, work=work,
			totalBytes=total, onDone=lambda job: self._afterJob()))

	def download(self, destDir=None):
		items = self._selected()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		skipped = [it for it in items if it.isGoogleNative and not it.exportFormats()]
		items = [it for it in items if it not in skipped]
		if skipped:
			feedback.say(L("ข้าม %d รายการที่ดาวน์โหลดไม่ได้ (เช่น Google ฟอร์ม)", "Skipped %d items that cannot be downloaded (such as Google Forms)") % len(skipped))
		if not items:
			return
		enqueueDownload(self.plugin, self.client, items, destDir or local.downloadsFolder())

	def downloadTo(self):
		items = self._selected()
		if not items:
			feedback.say(L("ไม่มีรายการที่เลือก", "Nothing selected"))
			return
		dest = self.dlg.chooseDownloadFolder()
		if dest:
			self.download(destDir=dest)

	def exportDialog(self):
		item = self._require()
		if not item:
			return
		formats = item.exportFormats()
		if not formats:
			if item.isGoogleNative:
				feedback.say(L("ไฟล์ประเภทนี้ Export ไม่ได้", "This type of file cannot be exported"))
			else:
				feedback.say(L("Export ใช้กับไฟล์ Google เอกสาร ชีต และสไลด์ ไฟล์นี้ใช้ Ctrl+D เพื่อดาวน์โหลด",
					"Export is for Google Docs, Sheets and Slides. Use Ctrl+D to download this file"))
			return
		with wx.SingleChoiceDialog(self.dlg, L("Export %s เป็น:", "Export %s as:") % item.name, "Export",
				[f[2] for f in formats]) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			ext, mime, label = formats[d.GetSelection()]
		dest = local.uniquePath(local.downloadsFolder(), item.name + "." + ext)
		client = self.client

		def work(job):
			job.currentName = os.path.basename(dest)
			client.export(item, mime, dest, job)

		self.plugin.transfers.enqueue(Job("custom", label="Export " + os.path.basename(dest), work=work))

	def readContent(self):
		item = self._require()
		if not item:
			return
		from . import reader
		from .backend_api import DOC, SHEET, SLIDES, TEXT_EXTS, OCR_EXTS
		client = self.client
		if item.mimeType == DOC:
			work = lambda: reader.sanitizeHtml(reader.decode(client.exportBytes(item, "text/html")))
		elif item.mimeType == SHEET:
			work = lambda: reader.csvToHtml(reader.decode(client.exportBytes(item, "text/csv")),
				L("แผ่นงานแรก", "First sheet"))
		elif item.mimeType == SLIDES:
			work = lambda: reader.textToHtml(reader.decode(client.exportBytes(item, "text/plain")))
		elif not item.isDir and item.ext in TEXT_EXTS:
			if item.size > 2 * 1024 * 1024:
				feedback.error(L("ไฟล์ใหญ่เกินกว่าจะอ่านในหน้าต่างนี้ ให้ดาวน์โหลดแทน", "The file is too large to read here; download it instead"))
				return
			work = lambda: reader.forFile(item.name, client.mediaBytes(item))
		elif not item.isDir and item.ext in OCR_EXTS:
			feedback.say(L("ไฟล์นี้เป็นภาพหรือ PDF กด Ctrl+Shift+O เพื่ออ่านด้วย OCR",
				"This is an image or PDF. Press Ctrl+Shift+O to read it with OCR"))
			return
		else:
			feedback.say(L(
				"อ่านเนื้อหาได้กับ Google เอกสาร ชีต สไลด์ และไฟล์ข้อความ ไฟล์นี้ใช้ Enter เพื่อเปิด หรือ Ctrl+D เพื่อดาวน์โหลด",
				"Reading works for Google Docs, Sheets, Slides and text files. Press Enter to open this file or Ctrl+D to download it"))
			return
		self._run(L("กำลังโหลดเนื้อหา ", "Loading the content of ") + item.name, work,
			lambda body: reader.show(item.name, body))

	# ------------------------------------------------------------ OCR, comments, history, braille

	def ocr(self, keep=False):
		item = self._require()
		if not item:
			return
		from .backend_api import OCR_EXTS
		if item.isDir or item.ext not in OCR_EXTS:
			feedback.say(L("OCR ใช้กับไฟล์ PDF และรูปภาพ", "OCR works with PDF and image files"))
			return
		from . import reader
		client = self.client
		lang = ocrLanguage()
		folder = self._currentFolder()

		def work():
			doc = client.ocrCopy(item, lang, parentId=(folder["id"] if (keep and folder) else None))
			try:
				body = reader.sanitizeHtml(reader.decode(client.exportBytes(doc, "text/html")))
			finally:
				if not keep:
					try:
						client.deleteForever(doc.id)
					except Exception:
						pass
			return body, doc

		def done(result):
			body, doc = result
			reader.show(L("OCR: ", "OCR: ") + item.name, body)
			if keep:
				feedback.notify(L("บันทึกเป็น Google เอกสาร: ", "Saved as Google Doc: ") + doc.name, "success")
				self._reload(doc.id)

		self._run(L("กำลังแปลงภาพเป็นข้อความด้วย OCR อาจใช้เวลาสักครู่", "Running OCR, this can take a moment"), work, done)

	def comments(self):
		item = self._require()
		if not item or item.isDir:
			return
		from .commentsDialog import CommentsDialog
		CommentsDialog.run(self.dlg, self.client, item)

	def revisions(self):
		item = self._require()
		if not item or item.isDir:
			return
		from .commentsDialog import RevisionsDialog
		RevisionsDialog.run(self.dlg, self.client, item, self.plugin)

	def sendToBraille(self):
		item = self._require()
		if not item or item.isDir:
			return
		from . import braille
		client = self.client
		target = braille.workFolder()
		if item.isGoogleNative:
			from .backend_api import DOC, SHEET, SLIDES
			# Formats Thai Braille Studio reads best: Word for Docs, PDF for Sheets, text for Slides
			preferred = {DOC: "docx", SHEET: "pdf", SLIDES: "txt"}.get(item.mimeType)
			formats = item.exportFormats()
			choice = next((f for f in formats if f[0] == preferred), formats[0] if formats else None)
			if not choice:
				feedback.say(L("ไฟล์ประเภทนี้ส่งไปแปลอักษรเบรลล์ไม่ได้", "This type of file cannot be sent for braille"))
				return
			ext, mime, _label = choice
			dest = local.uniquePath(target, item.name + "." + ext)
			work = lambda: client.export(item, mime, dest)
		else:
			dest = local.uniquePath(target, item.name)
			work = lambda: client.download(item, dest)
		self._run(L("กำลังเตรียมไฟล์สำหรับแปลอักษรเบรลล์", "Preparing the file for braille"), work,
			lambda _r: braille.translate(dest))

	def newGoogleFile(self):
		folder = self._requireFolder()
		if not folder:
			return
		choice = self.dlg._chooseGoogleKind()
		if not choice:
			return
		mime, _urlPart, label = choice
		with wx.TextEntryDialog(self.dlg, L("ชื่อไฟล์:", "File name:"), label, value=L("ไม่มีชื่อ", "Untitled")) as d:
			if d.ShowModal() != wx.ID_OK:
				return
			name = d.GetValue().strip() or L("ไม่มีชื่อ", "Untitled")
		client = self.client

		def done(new):
			self.plugin.undoStack.push(L("สร้าง ", "create ") + name, lambda: client.setTrashed(new.id, True), background=True)
			feedback.notify(L("สร้าง %s แล้ว กำลังเปิดในเบราว์เซอร์", "Created %s, opening it in the browser") % name, "success")
			if new.link:
				os.startfile(self._withAccount(new.link))
			self._reload(new.id)

		self._run(None, lambda: client.createFile(folder["id"], name, mime), done, quiet=True)

	def share(self):
		item = self._require()
		if not item:
			return
		if item.isDrive:
			feedback.say(L("จัดการสมาชิกไดรฟ์ที่แชร์ได้บนเว็บ", "Manage shared drive members on the website"))
			return
		from .shareDialog import ShareDialog
		ShareDialog.run(self.dlg, self.client, item, self.account)

	def _afterJob(self):
		if self.dlg and self.dlg.apiView is self:
			self._reload()


def enqueueDownload(plugin, client, items, dest, onDone=None, label=None):
	"""Download (or export Google files) into dest through the transfer queue."""
	total = sum(it.size for it in items if not it.isDir)

	def downOne(job, item, targetDir):
		if job.cancelled:
			return
		if item.isDir:
			folderPath = local.uniquePath(targetDir, item.name)
			os.makedirs(folderPath, exist_ok=True)
			children = client.listFolder(item.targetId, item.driveId)
			job.totalBytes += sum(c.size for c in children if not c.isDir)
			for child in children:
				downOne(job, child, folderPath)
			return
		job.currentName = item.name
		try:
			if item.isGoogleNative:
				formats = item.exportFormats()
				if not formats:
					return
				ext, mime, _label = formats[0]
				client.export(item, mime, local.uniquePath(targetDir, item.name + "." + ext), job)
			else:
				client.download(item, local.uniquePath(targetDir, item.name), job)
		except Exception as e:
			job.errors.append("%s: %s" % (item.name, getattr(e, "message", "") or e))

	def work(job):
		for it in items:
			downOne(job, it, dest)

	what = items[0].displayName() if len(items) == 1 else (L("%d รายการ", "%d items") % len(items))
	plugin.transfers.enqueue(Job("custom", label=label or (L("ดาวน์โหลด ", "Download ") + what),
		work=work, totalBytes=total, onDone=onDone))

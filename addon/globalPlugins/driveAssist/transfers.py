# DriveAssist - background copy / move / delete queue with spoken progress
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

import os
import queue
import shutil
import threading

import wx

from . import feedback
from .backend_local import uniquePath
from .lang import L

CHUNK = 1024 * 1024


class Job:
	def __init__(self, op, sources=(), destDir=None, label=None, onDone=None, work=None, totalBytes=0):
		self.op = op  # "copy", "move", "delete", "custom"
		self.work = work  # for "custom": work(job), may raise; sets job.totalBytes/doneBytes
		self._manager = None
		self.sources = list(sources)
		self.destDir = destDir
		self.label = label
		self.onDone = onDone
		self.totalBytes = totalBytes
		self.doneBytes = 0
		self.currentName = ""
		self.errors = []
		self.cancelled = False
		self.lastQuarter = 0
		self.results = []  # (source, destination) of each top-level item, for undo

	def describe(self):
		if self.op == "copy":
			return self.label or L("คัดลอก", "Copying")
		if self.op == "move":
			return self.label or L("ย้าย", "Moving")
		return self.label or L("ลบ", "Deleting")

	def progress(self):
		if self._manager is not None:
			self._manager._progress(self)

	def percent(self):
		if not self.totalBytes:
			return 0
		return int(self.doneBytes * 100 / self.totalBytes)


def _sizeOf(path):
	if os.path.isfile(path):
		try:
			return os.path.getsize(path)
		except OSError:
			return 0
	total = 0
	for dirpath, _dirs, files in os.walk(path):
		for f in files:
			try:
				total += os.path.getsize(os.path.join(dirpath, f))
			except OSError:
				pass
	return total


def _sameVolume(a, b):
	return os.path.splitdrive(os.path.abspath(a))[0].lower() == os.path.splitdrive(os.path.abspath(b))[0].lower()


def _isInside(child, parent):
	c = os.path.normcase(os.path.abspath(child))
	p = os.path.normcase(os.path.abspath(parent)).rstrip("\\/")
	return c == p or c.startswith(p + os.sep)


class TransferManager:
	def __init__(self):
		self._queue = queue.Queue()
		self._current = None
		self._pending = []
		self._lock = threading.Lock()
		self._thread = threading.Thread(target=self._run, name="DriveAssistTransfers", daemon=True)
		self._stop = False
		self._thread.start()

	def terminate(self):
		self._stop = True
		with self._lock:
			if self._current:
				self._current.cancelled = True
		self._queue.put(None)

	def enqueue(self, job):
		with self._lock:
			self._pending.append(job)
		self._queue.put(job)
		busy = self._current is not None or len(self._pending) > 1
		if busy:
			feedback.notify(L("เพิ่มในคิวแล้ว: ", "Queued: ") + job.describe(), "start")

	def cancelCurrent(self):
		with self._lock:
			job = self._current
		if job:
			job.cancelled = True
			return True
		return False

	def status(self):
		with self._lock:
			job = self._current
			waiting = len(self._pending)
		if not job:
			return L("ไม่มีงานถ่ายโอนไฟล์ที่กำลังทำอยู่", "No file transfers in progress")
		text = L("%s %d เปอร์เซ็นต์", "%s %d percent") % (job.describe(), job.percent())
		if job.currentName:
			text += L(", ไฟล์ ", ", file ") + job.currentName
		if waiting:
			text += L(", รอในคิวอีก %d งาน", ", %d more waiting") % waiting
		return text

	# ------------------------------------------------------------ worker

	def _run(self):
		while not self._stop:
			job = self._queue.get()
			if job is None:
				break
			with self._lock:
				if job in self._pending:
					self._pending.remove(job)
				self._current = job
			try:
				self._process(job)
			except Exception as e:  # never let the worker die
				job.errors.append(getattr(e, "message", "") or str(e))
			finally:
				with self._lock:
					self._current = None
			wx.CallAfter(self._finish, job)

	def _finish(self, job):
		if job.cancelled:
			feedback.error(L("ยกเลิกแล้ว: ", "Cancelled: ") + job.describe())
		elif job.errors:
			feedback.error(
				L("%s เสร็จแต่มีข้อผิดพลาด %d รายการ: %s", "%s finished with %d errors: %s")
				% (job.describe(), len(job.errors), job.errors[0])
			)
		else:
			feedback.notify(L("เสร็จแล้ว: ", "Done: ") + job.describe(), "success")
		if job.onDone:
			try:
				job.onDone(job)
			except Exception:
				pass

	def _process(self, job):
		job._manager = self
		if job.op == "custom":
			wx.CallAfter(feedback.notify, L("เริ่ม", "Starting ") + job.describe(), "start")
			job.work(job)
			return
		if job.op == "delete":
			self._delete(job)
			return
		job.totalBytes = sum(_sizeOf(s) for s in job.sources)
		wx.CallAfter(feedback.notify, L("เริ่ม", "Starting ") + job.describe(), "start")
		for src in job.sources:
			if job.cancelled:
				return
			name = os.path.basename(src.rstrip("\\/"))
			if os.path.isdir(src) and _isInside(job.destDir, src):
				job.errors.append(L("วางโฟลเดอร์ไว้ในตัวเองไม่ได้: ", "Cannot put a folder inside itself: ") + name)
				continue
			# Moving inside the same folder does nothing
			if job.op == "move" and os.path.normcase(os.path.dirname(os.path.abspath(src))) == os.path.normcase(os.path.abspath(job.destDir)):
				continue
			dest = uniquePath(job.destDir, name)
			try:
				if job.op == "move" and _sameVolume(src, job.destDir):
					os.rename(src, dest)
					job.results.append((src, dest))
					job.doneBytes += _sizeOf(dest)
					self._progress(job)
				else:
					self._copyAny(job, src, dest)
					if job.op == "move" and not job.cancelled:
						if os.path.isdir(src):
							shutil.rmtree(src)
						else:
							os.remove(src)
			except OSError as e:
				job.errors.append("%s: %s" % (name, e.strerror or e))

	def _copyAny(self, job, src, dest):
		if os.path.isdir(src):
			os.makedirs(dest, exist_ok=True)
			for entry in os.scandir(src):
				if job.cancelled:
					return
				self._copyAny(job, entry.path, os.path.join(dest, entry.name))
			return
		job.currentName = os.path.basename(src)
		with open(src, "rb") as fin, open(dest, "wb") as fout:
			while True:
				if job.cancelled:
					break
				chunk = fin.read(CHUNK)
				if not chunk:
					break
				fout.write(chunk)
				job.doneBytes += len(chunk)
				self._progress(job)
		if job.cancelled:
			try:
				os.remove(dest)
			except OSError:
				pass
			return
		try:
			shutil.copystat(src, dest)
		except OSError:
			pass

	def _progress(self, job):
		quarter = job.percent() // 25
		if 0 < quarter < 4 and quarter > job.lastQuarter:
			job.lastQuarter = quarter
			wx.CallAfter(feedback.notify, "%d%%" % (quarter * 25), "progress")

	def _delete(self, job):
		for src in job.sources:
			if job.cancelled:
				return
			name = os.path.basename(src.rstrip("\\/"))
			job.currentName = name
			try:
				if os.path.isdir(src):
					shutil.rmtree(src)
				else:
					os.remove(src)
			except OSError as e:
				job.errors.append("%s: %s" % (name, e.strerror or e))

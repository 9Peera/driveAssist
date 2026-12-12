# DriveAssist - braille translation through Thai Braille Studio (tbs.exe)
# Copyright (C) 2026 Peera Pilarit
# Released under GPL 2

"""Files are translated with Thai Braille Studio's command line:

    tbs.exe translate -f <file> -o <file>.brf --table th-g1.utb

tbs reads DOCX, PDF (with OCR), HTML, EPUB, DAISY, Markdown and text. When tbs.exe is not
found, or another program is chosen in the settings, the file is opened in that program
(or the Windows default program) instead."""

import os
import subprocess
import threading

import wx

from . import feedback
from .lang import L, conf

TBS_INPUTS = (".docx", ".pdf", ".txt", ".md", ".html", ".htm", ".epub", ".zip", ".rtf",
	".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp")
TIMEOUT = 600
CREATE_NO_WINDOW = 0x08000000


def workFolder():
	base = os.path.join(os.path.expanduser("~"), "Documents", "DriveAssist Braille")
	os.makedirs(base, exist_ok=True)
	return base


def _setting(key, default=""):
	try:
		return conf()[key]
	except Exception:
		return default


def findTbs():
	"""Same search order as the Thai Braille Studio Word add-in, plus the NVDA config folder."""
	chosen = (_setting("brailleProgram") or "").strip()
	if chosen.lower().endswith("tbs.exe") and os.path.isfile(chosen):
		return chosen
	local = os.environ.get("LOCALAPPDATA", "")
	roaming = os.environ.get("APPDATA", "")
	pf = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", r"C:\Program Files")
	candidates = [
		os.path.join(local, "ThaiBrailleStudio", "core", "tbs.exe"),
		os.path.join(pf, "ThaiBrailleStudio", "core", "tbs.exe"),
		os.path.join(roaming, "nvda", "addons", "thaiBrailleStudio", "core", "tbs.exe"),
	]
	try:
		import globalVars
		candidates.append(os.path.join(globalVars.appArgs.configPath, "addons", "thaiBrailleStudio", "core", "tbs.exe"))
	except Exception:
		pass
	for path in candidates:
		if path and os.path.isfile(path):
			return path
	return None


def translateCommand(tbs, source, output):
	return [tbs, "translate", "-f", source, "-o", output, "--table", _setting("brailleTable", "th-g1.utb") or "th-g1.utb"]


def translate(source, onDone=None, outDir=None):
	"""Translate a local file to BRF in the background. onDone(outputPath) runs on success.
	The BRF goes next to the source, or into outDir."""
	tbs = findTbs()
	chosen = (_setting("brailleProgram") or "").strip()
	if not tbs or (chosen and not chosen.lower().endswith("tbs.exe")):
		openInProgram(source)
		return
	if os.path.splitext(source)[1].lower() not in TBS_INPUTS:
		feedback.error(L("Thai Braille Studio แปลไฟล์ประเภทนี้ไม่ได้", "Thai Braille Studio cannot translate this type of file"))
		return
	stem = os.path.join(outDir or os.path.dirname(source), os.path.splitext(os.path.basename(source))[0])
	output = stem + ".brf"
	n = 2
	while os.path.exists(output):
		output = "%s (%d).brf" % (stem, n)
		n += 1
	name = os.path.basename(source)
	feedback.notify(L("กำลังแปลอักษรเบรลล์ด้วย Thai Braille Studio: ", "Translating to braille with Thai Braille Studio: ") + name, "start")

	def worker():
		try:
			proc = subprocess.run(translateCommand(tbs, source, output), capture_output=True, timeout=TIMEOUT,
				creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)
			err = proc.stderr.decode("utf-8", "replace").strip()
			ok = proc.returncode == 0 and os.path.isfile(output)
		except (OSError, subprocess.TimeoutExpired) as e:
			ok, err = False, str(e)
		wx.CallAfter(_done, ok, output, err, onDone)

	threading.Thread(target=worker, name="DriveAssistBraille", daemon=True).start()


def _done(ok, output, err, onDone):
	if not ok:
		lastLine = [line for line in err.splitlines() if line.strip()][-1:] or [""]
		feedback.error(L("แปลอักษรเบรลล์ไม่สำเร็จ: ", "Braille translation failed: ") + lastLine[0])
		return
	feedback.notify(L("ได้ไฟล์อักษรเบรลล์ %s แล้ว อยู่ในโฟลเดอร์เอกสาร > DriveAssist Braille",
		"Created the braille file %s in Documents > DriveAssist Braille") % os.path.basename(output), "success")
	reveal(output)
	if onDone:
		onDone(output)


def reveal(path):
	"""Select the file in File Explorer."""
	try:
		subprocess.Popen(["explorer", "/select,", path])
	except OSError:
		pass


def openInProgram(path):
	program = (_setting("brailleProgram") or "").strip()
	name = os.path.basename(path)
	try:
		if program and os.path.isfile(program):
			subprocess.Popen([program, path])
			feedback.notify(L("เปิด %s ในโปรแกรมอักษรเบรลล์แล้ว", "Opened %s in the braille program") % name, "open")
		else:
			os.startfile(path)
			feedback.notify(L(
				"ไม่พบ Thai Braille Studio จึงเปิด %s ด้วยโปรแกรมเริ่มต้น (ไฟล์อยู่ในโฟลเดอร์เอกสาร > DriveAssist Braille)",
				"Thai Braille Studio was not found, so %s was opened with the default program (in Documents > DriveAssist Braille)") % name, "open")
	except OSError as e:
		feedback.error(L("เปิดไฟล์ไม่ได้: ", "Cannot open the file: ") + str(e))

"""Build DriveAssist: generate earcons, write readme.html files and package the .nvda-addon.

Usage:  python build.py
"""

import configparser
import html
import math
import os
import re
import struct
import wave
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(ROOT, "addon")
RATE = 44100


def tone(freqs, ms, volume=0.35, fade=0.15):
	"""Return samples for a sequence of (frequency, duration-share) notes."""
	samples = []
	total = int(RATE * ms / 1000)
	per = total // len(freqs)
	for f in freqs:
		for n in range(per):
			t = n / RATE
			env = 1.0
			fadeN = int(per * fade)
			if n < fadeN:
				env = n / fadeN
			elif n > per - fadeN:
				env = (per - n) / fadeN
			v = math.sin(2 * math.pi * f * t) + 0.25 * math.sin(4 * math.pi * f * t)
			samples.append(volume * env * v / 1.25)
	return samples


EARCONS = {
	"layer": ([880, 1320], 120),
	"open": ([523, 659, 784], 210),
	"success": ([784, 1047], 160),
	"error": ([330, 220], 260),
	"progress": ([988], 60),
	"start": ([659, 659], 120),
	"empty": ([440], 90),
	"notify": ([1047, 784, 1319], 330),
}


def makeSounds():
	outDir = os.path.join(ADDON, "sounds")
	os.makedirs(outDir, exist_ok=True)
	for name, (freqs, ms) in EARCONS.items():
		data = tone(freqs, ms)
		with wave.open(os.path.join(outDir, name + ".wav"), "wb") as w:
			w.setnchannels(1)
			w.setsampwidth(2)
			w.setframerate(RATE)
			w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32767)) for s in data))


def mdToHtml(md, lang, title):
	"""Tiny markdown converter (headings, lists, paragraphs, inline code) for the add-on help."""
	out = []
	inList = False
	for line in md.splitlines():
		esc = html.escape(line)
		esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
		esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
		m = re.match(r"^(#{1,3}) (.*)", esc)
		if m:
			if inList:
				out.append("</ul>")
				inList = False
			level = len(m.group(1))
			out.append("<h%d>%s</h%d>" % (level, m.group(2), level))
		elif re.match(r"^[-*] ", esc):
			if not inList:
				out.append("<ul>")
				inList = True
			out.append("<li>%s</li>" % esc[2:])
		elif esc.strip():
			if inList:
				out.append("</ul>")
				inList = False
			out.append("<p>%s</p>" % esc)
	if inList:
		out.append("</ul>")
	return (
		'<!DOCTYPE html>\n<html lang="%s"><head><meta charset="utf-8"><title>%s</title></head><body>\n%s\n</body></html>\n'
		% (lang, html.escape(title), "\n".join(out))
	)


DOCS = (
	("en", "README.md", "readme.html", "DriveAssist"),
	("th", "readme.th.md", "readme.html", "DriveAssist"),
	("en", "quickref.md", "quickref.html", "DriveAssist quick reference"),
	("th", "quickref.th.md", "quickref.html", "การ์ดคีย์ลัด DriveAssist"),
)


def makeDocs():
	for lang, src, out, title in DOCS:
		path = os.path.join(ROOT, src)
		if not os.path.isfile(path):
			continue
		with open(path, encoding="utf-8") as f:
			md = f.read()
		outDir = os.path.join(ADDON, "doc", lang)
		os.makedirs(outDir, exist_ok=True)
		with open(os.path.join(outDir, out), "w", encoding="utf-8") as f:
			f.write(mdToHtml(md, lang, title))


def package():
	cp = configparser.ConfigParser()
	with open(os.path.join(ADDON, "manifest.ini"), encoding="utf-8") as f:
		cp.read_string("[m]\n" + f.read())
	version = cp["m"]["version"].strip()
	name = "DriveAssist-%s.nvda-addon" % version
	outPath = os.path.join(ROOT, name)
	with zipfile.ZipFile(outPath, "w", zipfile.ZIP_DEFLATED) as z:
		for dirpath, dirs, files in os.walk(ADDON):
			dirs[:] = [d for d in dirs if d != "__pycache__"]
			for fn in files:
				if fn.endswith(".pyc"):
					continue
				full = os.path.join(dirpath, fn)
				rel = os.path.relpath(full, ADDON)
				if rel == "manifest.ini":
					z.writestr(rel, manifestWithChangelog(full, version))
				else:
					z.write(full, rel)
	return outPath


def latestChanges(version):
	"""The CHANGELOG.md section of this version, for the manifest changelog key (NVDA 2026.1+)."""
	path = os.path.join(ROOT, "CHANGELOG.md")
	if not os.path.isfile(path):
		return ""
	with open(path, encoding="utf-8") as f:
		text = f.read()
	m = re.search(r"^## %s\b[^\n]*\n(.*?)(?=^## |\Z)" % re.escape(version), text, re.M | re.S)
	if not m:
		return ""
	return m.group(1).strip().replace('"' * 3, "'" * 3)


def manifestWithChangelog(path, version):
	with open(path, encoding="utf-8") as f:
		text = f.read()
	changes = latestChanges(version)
	if changes and "changelog" not in text:
		quote = '"' * 3
		text = text.rstrip("\n") + "\nchangelog = " + quote + changes + quote + "\n"
	return text


def copyLicense():
	import shutil
	src = os.path.join(ROOT, "COPYING.txt")
	if os.path.isfile(src):
		shutil.copy(src, os.path.join(ADDON, "COPYING.txt"))


if __name__ == "__main__":
	copyLicense()
	makeSounds()
	makeDocs()
	print("Built", package())

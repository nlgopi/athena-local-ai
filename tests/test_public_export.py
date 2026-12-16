"""Fail closed on private artifacts and identifying text. Never echo matches."""
import json
import ipaddress
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAD_PATH = re.compile(
    r"(^|/)(?:run|results|logs|backups?|\.ssh|\.env(?:\..*)?|athena\.conf|credentials\.json|"
    r"auth\.json|cookies|id_rsa|id_ed25519|\.DS_Store)(?:/|$)|"
    r"\.(?:bak.*|backup.*|log|env|db|sqlite.*|pem|p12|key|wav|mp3|aif{1,2}|m4a|ogg|flac|"
    r"mp4|mov|webm|png|jpe?g|zip|tgz|gz|tar|bundle|patch|jsonl|pdf|kdbx)$", re.I)
EXAMPLES = {"10.0.0.0", "172.16.0.0", "192.168.0.0", "192.168.246.0",
            "192.168.246.1", "192.168.246.2", "255.255.255.0", "0.0.0.0"}
RULES = {
    "home path": r"(?i)(?:/(?:users|home)/|[A-Z]:[\\/]users[\\/])(?!YOUR_USERNAME\b)[\w.-]+",
    "email": r"(?i)[\w.+-]+@(?!users\.noreply\.github\.com\b|noreply\.github\.com\b)[\w.-]+\.[a-z]{2,}",
    "device address": r"(?i)\b(?:[a-f0-9]{2}:){5}[a-f0-9]{2}\b",
    "phone": r"(?<!\d)(?:\+1[ .-]?)?\(?[2-9]\d{2}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)",
    "credential URL": r"(?i)\b(?:https?|ssh)://[^/\s]+:[^/\s]+@",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "host": r"(?i)\b[\w-]+\.(?:lan|local|home\.arpa)\b",
}


def finding(text):
    clean = re.sub(r"(?<![\w.+-])noreply@github[.]com\b", "", text).replace("stt.local.model", "").replace("mac-mini.local", "").replace("gx10.local", "")
    for label, pattern in RULES.items():
        if re.search(pattern, clean):
            return label
    for value in re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", text):
        try:
            addr = ipaddress.IPv4Address(value)
        except ValueError:
            continue
        if value not in EXAMPLES and not addr.is_loopback:
            return "network address"
    for word in os.environ.get("ATHENA_PRIVATE_TERMS", "").splitlines():
        if word.strip() and word.strip().casefold() in text.casefold():
            return "local denylist"
    return None


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL)


def audit(ref=None):
    entries = git("ls-tree", "-rz", ref) if ref else git("ls-files", "-sz")
    if not entries:
        raise ValueError("empty tree")
    for i, entry in enumerate(entries.rstrip(b"\0").split(b"\0"), 1):
        info, name = entry.split(b"\t", 1)
        mode, source, stage = info.split()
        oid = stage if ref else source
        path = name.decode()
        if mode not in (b"100644", b"100755") or BAD_PATH.search(path) or finding(path):
            raise ValueError(f"unsafe path or mode at entry {i}")
        data = git("cat-file", "blob", oid.decode())
        if b"\0" in data or len(data) > 512000:
            raise ValueError(f"binary or oversized file at entry {i}")
        reason = finding(data.decode())
        if reason:
            raise ValueError(f"{reason} at entry {i}")


class PublicExport(unittest.TestCase):
    def test_public_tree(self):
        try:
            audit()
        except Exception as error:
            self.fail(str(error) if type(error) is ValueError else "Cannot validate tracked data")

    def test_submission(self):
        event = os.environ.get("GITHUB_EVENT_PATH")
        if not event:
            return
        payload = json.loads(Path(event).read_text())
        pr = payload.get("pull_request", {})
        fields = [pr.get("title"), pr.get("body"), os.environ.get("GITHUB_HEAD_REF")]
        fields += [c.get("message") for c in payload.get("commits", [])]
        for field in fields:
            if field and finding(field):
                self.fail("Review submission metadata. Matched content withheld.")

    def test_red_flags(self):
        for text in ["/Us" + "ers/" + "sample", "qa" + "@example.org", "10." + "2.3.4",
                     "host." + "lan", "212-" + "555-0123", "01:23:" + "45:67:89:ab",
                     "https://" + "u:p" + "@host/"]:
            self.assertIsNotNone(finding(text))
        for path in ("a/.env", "sub/results/item", "voice.WAV", "file.bak1", "athena.conf"):
            self.assertTrue(BAD_PATH.search(path))
        self.assertIsNone(finding("http://127.0.0.1 192.168.246.2"))


if __name__ == "__main__":
    try:
        audit()
        for ref in sys.argv[1:]:
            if not re.fullmatch("[a-f0-9]{40,64}", ref):
                raise ValueError("invalid revision")
            audit(ref)
            if finding(git("show", "-s", "--format=%ae%n%ce%n%B", ref).decode()):
                raise ValueError("private commit metadata")
    except Exception as err:
        sys.exit(str(err) if type(err) is ValueError else "Public export check failed")

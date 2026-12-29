# -*- coding: utf-8 -*-
"""কণ্ঠস্বর: Windows-এর নিজস্ব স্পিচ ইঞ্জিন দিয়ে বলে (বাংলা ভয়েস থাকলে বাংলা, না থাকলে ইংরেজি বাক্য)"""
import base64
import os
import subprocess
import sys

_PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.Rate = 0
$bn = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'bn*' } | Select-Object -First 1
if ($bn) { $s.SelectVoice($bn.VoiceInfo.Name); $s.Speak($env:NA_BN) } else { $s.Speak($env:NA_EN) }
"""
_ENC = base64.b64encode(_PS.encode('utf-16-le')).decode()
_proc = None


def speak(bn, en=None, enabled=True):
    """অ্যাসিঙ্ক্রোনাসভাবে বলে; আগেরটা চললে থামিয়ে নতুনটা বলে"""
    global _proc
    if not enabled or not sys.platform.startswith('win'):
        return
    try:
        if _proc is not None and _proc.poll() is None:
            _proc.kill()
    except Exception:
        pass
    try:
        env = dict(os.environ)
        env['NA_BN'] = bn
        env['NA_EN'] = en or bn
        flags = 0x08000000   # CREATE_NO_WINDOW
        _proc = subprocess.Popen(['powershell', '-NoProfile', '-NonInteractive', '-EncodedCommand', _ENC],
                                 env=env, creationflags=flags,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        _proc = None

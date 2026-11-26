#!/usr/bin/env python3
"""Khmer dictation: speak Khmer, get Khmer text on the clipboard.

  kd.py toggle          start recording, or stop + transcribe if already recording
  kd.py file <audio>    transcribe an existing audio file (for testing)

Records the Mac microphone with ffmpeg, sends the audio to Gemini with a Khmer
verbatim-transcription prompt, puts the text on the clipboard and prints it.
Hammerspoon (init.lua next to this file) binds ⌥Space to `toggle` and pastes.
Config: ~/.config/gemini/key (API key); KD_MIC env = microphone name (default:
MacBook Air Microphone); glossary.txt next to this file = words to spell right."""
import base64, json, os, signal, subprocess, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = Path("/tmp/khmer-dictate"); STATE.mkdir(exist_ok=True)
PID, WAV, LOG = STATE / "rec.pid", STATE / "rec.wav", HERE / "kd.log"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
RACE = ["gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.7-flash"]      # asked at the same time
LITE = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash-lite"]  # started after LITE_AFTER s; 3.5-lite asked twice (hedge)
LITE_AFTER = 2.5
MIC = os.environ.get("KD_MIC", "MacBook Air Microphone")


def log(msg):
    with open(LOG, "a") as f: f.write(time.strftime("%H:%M:%S ") + msg + "\n")


def mic_index():
    out = subprocess.run([FFMPEG, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                         capture_output=True, text=True).stderr
    audio, idx = False, None
    for line in out.splitlines():
        if "audio devices" in line: audio = True; continue
        if audio and "] [" in line:
            n, name = line.split("] [", 1)[1].split("] ", 1)
            if idx is None: idx = n                      # first mic as fallback
            if MIC.lower() in name.lower(): return n
    return idx or "0"


def start():
    WAV.unlink(missing_ok=True)
    p = subprocess.Popen([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "avfoundation",
                          "-i", f":{mic_index()}", "-ac", "1", "-ar", "16000", "-y", str(WAV)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(LOG, "a"))
    PID.write_text(str(p.pid))
    print("RECORDING")


def stop():
    pid = int(PID.read_text()); PID.unlink()
    try:
        os.kill(pid, signal.SIGINT)
        for _ in range(50):
            os.kill(pid, 0); time.sleep(0.1)
    except ProcessLookupError:
        pass
    return transcribe(WAV)


def ask(model, body, key):
    if "lite" in model:   # lite models reject thinkingBudget: 0 with a 400
        b = json.loads(body); b["generationConfig"].pop("thinkingConfig", None); body = json.dumps(b).encode()
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=45 if "lite" in model else 30) as r:
        d = json.load(r)
    return "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"]).strip()


CHUNK = 12.0   # seconds; long requests get HTTP 500 when Gemini is busy, short ones still go through


def duration(path):
    out = subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    try: return float(out.strip())
    except ValueError: return 0.0


def cut_points(path, total):
    """split points every ~CHUNK s, snapped to the nearest pause (silence) so no word is cut"""
    err = subprocess.run([FFMPEG, "-v", "info", "-i", str(path), "-af", "silencedetect=n=-35dB:d=0.25", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    import re
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    mids = [(a + b) / 2 for a, b in zip(st, en)]
    pts, last = [], 0.0
    while total - last > CHUNK * 1.25:
        want = last + CHUNK
        near = [m for m in mids if last + 4 < m < last + CHUNK + 4]
        cut = min(near, key=lambda m: abs(m - want)) if near else want
        pts.append(cut); last = cut
    return pts


def transcribe(path):
    total = duration(path)
    pts = cut_points(path, total) if total > CHUNK * 1.25 else []
    if not pts:
        return transcribe_one(path)
    from concurrent.futures import ThreadPoolExecutor
    edges = [0.0] + pts + [total + 1]
    parts = []
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        out = STATE / f"part{i}.wav"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{a:.2f}", "-to", f"{b:.2f}", "-i", str(path), str(out)])
        parts.append(out)
    log(f"long recording {total:.1f}s -> {len(parts)} pieces")
    with ThreadPoolExecutor(len(parts)) as ex:
        texts = list(ex.map(transcribe_one, parts))
    if not all(texts):
        log("some pieces failed: " + ", ".join(str(i) for i, t in enumerate(texts) if not t))
    return " ".join(t for t in texts if t)


KIRI_KEY = Path.home() / ".config/kiritts/key"
NOPAY = STATE / "gemini_402"   # set when Gemini answers 402 Payment Required; skip it for 30 min
BUSY = STATE / "gemini_429"    # set when every full model answers 429 (quota); go straight to the lite models for 60 min


def kiri(path):
    """KiriSTT (KiriTTS Pro account) — Khmer speech-to-text, used when Gemini cannot answer."""
    if not KIRI_KEY.exists():
        return ""
    t0 = time.time()
    vocab = (HERE / "glossary.txt").read_text().strip().replace("\n", ", ") if (HERE / "glossary.txt").exists() else ""
    cmd = ["curl", "-s", "--max-time", "60", "https://api.kiritts.com/v1/audio/transcriptions",
           "-H", f"Authorization: Bearer {KIRI_KEY.read_text().strip()}", "-F", f"file=@{path}",
           "-F", "model=kiristt", "-F", "language=km", "-F", "response_format=json"]
    if vocab:
        cmd += ["-F", f"custom_vocabulary={vocab}"]
    try:
        text = json.loads(subprocess.run(cmd, capture_output=True, text=True).stdout).get("text", "").strip()
    except Exception as e:
        log(f"kiristt failed: {e}"); return ""
    import re
    text = re.sub(r"(?<=[\u1780-\u17FF])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[\u1780-\u17FF])", " ", text)  # space around English words
    text = re.sub(r",(?=\S)", ", ", text)
    log(f"kiristt: -> {len(text)} chars in {time.time() - t0:.1f}s")
    return text


def transcribe_one(path, retry=True):
    if NOPAY.exists() and time.time() - NOPAY.stat().st_mtime < 1800:
        return kiri(path)
    t0 = time.time()
    key = (Path.home() / ".config/gemini/key").read_text().strip()
    glossary = (HERE / "glossary.txt").read_text().strip() if (HERE / "glossary.txt").exists() else ""
    audio = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000",
                            "-b:a", "24k", "-f", "mp3", "-"], capture_output=True).stdout
    if len(audio) < 2000:
        return ""
    prompt = ("Transcribe this voice message exactly as spoken. The speaker talks mostly in Khmer and often "
              "mixes in English words. Write the Khmer parts in Khmer script. Write EVERY English word in "
              "English (Latin letters) with its normal English spelling, even when it is pronounced with a "
              "Khmer accent — e.g. paste, copy, export, preset, caption, video, file, folder, font, style, "
              "music, post, TikTok, OK, so. Never transliterate an English word into Khmer script "
              "(write \"paste\", not \"ផាស\"). Do not translate, do not answer or comment, do not add quotes. "
              "Khmer is written WITHOUT spaces between words; put a space only around English words and "
              "where the speaker pauses between phrases. Drop filler sounds (អឺ, អ៊ឹម, uh, um). "
              "Use Khmer punctuation ។ where a Khmer sentence ends, ? for questions. Output only the transcript.")
    if glossary:
        prompt += "\nSpell these names/words exactly like this when they are said:\n" + glossary
    body = json.dumps({"contents": [{"parts": [{"text": prompt},
                                               {"inline_data": {"mime_type": "audio/mp3",
                                                                "data": base64.b64encode(audio).decode()}}]}],
                       "generationConfig": {"temperature": 0, "thinkingConfig": {"thinkingBudget": 0}}}).encode()
    # Race the full models; if none has answered after LITE_AFTER seconds (busy/out of quota
    # evenings), start the lite models too, and keep the first answer that comes back.
    from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
    pool = ThreadPoolExecutor(len(RACE) + len(LITE))
    lite_only = BUSY.exists() and time.time() - BUSY.stat().st_mtime < 3600
    futs = {pool.submit(ask, m, body, key): m for m in (LITE if lite_only else RACE)}
    lite_started = lite_only
    n429 = 0
    while futs:
        done, _ = wait(futs, timeout=None if lite_started else max(0.1, LITE_AFTER - (time.time() - t0)),
                       return_when=FIRST_COMPLETED)
        if not done and not lite_started:
            futs.update({pool.submit(ask, m, body, key): m for m in LITE}); lite_started = True; continue
        for f in done:
            m = futs.pop(f)
            try:
                text = f.result()
                if text:
                    if "lite" in m: text = tidy(text)
                    log(f"{m}: {len(audio)} bytes -> {len(text)} chars in {time.time() - t0:.1f}s")
                    pool.shutdown(wait=False, cancel_futures=True)
                    return text
            except Exception as e:
                log(f"{m} failed: {e}")
                if "402" in str(e): NOPAY.touch()
                if "429" in str(e) and m in RACE:
                    n429 += 1
                    if n429 == len(RACE): BUSY.touch(); log("all full models 429 -> lite only for 60 min")
        if not futs and not lite_started:
            futs.update({pool.submit(ask, m, body, key): m for m in LITE}); lite_started = True
    pool.shutdown(wait=False)
    if NOPAY.exists() and time.time() - NOPAY.stat().st_mtime < 60:
        log("gemini needs payment (402) -> using KiriSTT")
        return kiri(path)
    if retry and time.time() - t0 < 25:
        # network drops (SSL EOF / URLError) come in short bursts: retry up to 3 times, waiting longer each time
        n = 3 if retry is True else retry
        log(f"all models failed, retrying ({4 - n}/3)")
        time.sleep(2 * (4 - n))
        return transcribe_one(path, retry=n - 1)
    return ""


def tidy(text):
    """Lite models put a space between every Khmer word; Khmer is written without them."""
    import re
    return re.sub(r"(?<=[\u1780-\u17FF]) (?=[\u1780-\u17FF])", "", text)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "toggle"
    if cmd == "file":
        text = transcribe(Path(sys.argv[2]))
    elif cmd == "toggle" and not PID.exists():
        start(); return
    else:
        text = stop()
    if not text and cmd != "file" and WAV.exists():
        keep = HERE / "failed"; keep.mkdir(exist_ok=True)
        dst = keep / time.strftime("%Y%m%d-%H%M%S.wav"); dst.write_bytes(WAV.read_bytes())
        log(f"saved failed recording to {dst}")
    if text:
        subprocess.run(["pbcopy"], input=text.encode(), env={**os.environ, "LANG": "en_US.UTF-8"})
    print(text or "EMPTY", flush=True)
    os._exit(0)   # don't wait for the slower racing requests still in flight


main()

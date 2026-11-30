#!/usr/bin/env ptt-python
"""Toggle dictation that types each phrase as soon as you pause.

The first run records from the mic until the script is run again. Every pause in
speech closes a phrase, which is transcribed by the chosen speech model and typed
with xdotool while recording continues. Models are downloaded on first use into
DATA (or the Hugging Face cache, for granite). The gpt-4o models run on OpenRouter
and need OPENROUTER_API_KEY.
"""

import argparse
import base64
import io
import json
import os
import queue
import re
import signal
import subprocess
import sys
import tempfile
import threading
import urllib.request
import wave

import numpy as np

DATA = os.path.expanduser("~/.local/share/ptt")
PIDFILE = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "ptt.pid")

RATE = 16000
FRAME_MS = 30
FRAME_BYTES = RATE * FRAME_MS // 1000 * 2
QUIET_RMS = 1000  # tuned to the laptop mic: room noise ~200-800, speech ~2000-9000
SETTLE_FRAMES = 400 // FRAME_MS  # the mic pops for a moment after it opens
PAUSE_FRAMES = 500 // FRAME_MS
MIN_SPEECH_FRAMES = 300 // FRAME_MS
MAX_PHRASE_FRAMES = 25_000 // FRAME_MS

NON_SPEECH = re.compile(r"^[\[(].*[\])]$")  # whisper's [BLANK_AUDIO], (wind blowing), ...

# Spellings to steer models that accept a prompt toward.
VOCABULARY = "git, grep, xdotool, sxhkd, NixOS, nixpkgs, home-manager, tmux, dwm, ptt.py, Claude"


def fetch(url, name):
    """Return the path of DATA/name, downloading it from url first if missing."""
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        print(f"downloading {url}", file=sys.stderr)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        urllib.request.urlretrieve(url, path + ".part")
        os.rename(path + ".part", path)
    return path


def whisper(filename):
    model = fetch(f"https://huggingface.co/ggerganov/whisper.cpp/resolve/main/{filename}", filename)

    def transcribe(pcm):
        with tempfile.NamedTemporaryFile(suffix=".wav", dir=os.path.dirname(PIDFILE)) as f:
            f.write(wav(pcm))
            f.flush()
            cmd = ["whisper-cli", "-m", model, "-f", f.name, "-t", "6", "-nt", "-np"]
            return subprocess.run(cmd, capture_output=True, text=True).stdout

    return transcribe


def parakeet():
    import sherpa_onnx

    repo = "https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/resolve/main"
    files = {
        part: fetch(f"{repo}/{name}", f"parakeet-tdt-0.6b-v2/{name}")
        for part, name in [
            ("encoder", "encoder.int8.onnx"),
            ("decoder", "decoder.int8.onnx"),
            ("joiner", "joiner.int8.onnx"),
            ("tokens", "tokens.txt"),
        ]
    }
    recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(**files, num_threads=6, model_type="nemo_transducer")

    def transcribe(pcm):
        stream = recognizer.create_stream()
        stream.accept_waveform(RATE, samples(pcm))
        recognizer.decode_stream(stream)
        return stream.result.text

    return transcribe


def granite():
    import torch
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

    name = "ibm-granite/granite-4.0-1b-speech"
    processor = AutoProcessor.from_pretrained(name)
    model = AutoModelForSpeechSeq2Seq.from_pretrained(name, dtype=torch.float32)  # 2.3B params: too big for a 4 GB GPU
    chat = [{"role": "user", "content": "<|audio|>can you transcribe the speech into a written format?"}]
    prompt = processor.tokenizer.apply_chat_template(chat, tokenize=False, add_generation_prompt=True)

    def transcribe(pcm):
        inputs = processor(prompt, torch.from_numpy(samples(pcm)).unsqueeze(0), return_tensors="pt")
        with torch.inference_mode():
            out = model.generate(**inputs, max_new_tokens=200)
        return processor.tokenizer.decode(out[0, inputs["input_ids"].shape[-1] :], skip_special_tokens=True)

    return transcribe


def openrouter(model):
    previous = ""

    def transcribe(pcm):
        nonlocal previous
        body = {
            "model": model,
            "input_audio": {"data": base64.b64encode(wav(pcm)).decode(), "format": "wav"},
            "language": "en",
            # The previous phrase lets the model continue a sentence split by a pause.
            "prompt": f"{VOCABULARY}. {previous}",
        }
        request = urllib.request.Request(
            "https://openrouter.ai/api/v1/audio/transcriptions",
            json.dumps(body).encode(),
            {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "Content-Type": "application/json"},
        )
        try:
            previous = json.load(urllib.request.urlopen(request, timeout=30))["text"]
        except urllib.error.URLError as e:
            print(f"openrouter: {e}", file=sys.stderr)
            return ""
        return previous

    return transcribe


# TODO: default to large-v3-turbo once whisper-cpp has CUDA (see the gpu group in
# packages.nix); on CPU it takes about a minute per phrase.
MODELS = {
    "parakeet": parakeet,
    "large-v3-turbo": lambda: whisper("ggml-large-v3-turbo-q5_0.bin"),
    "base.en": lambda: whisper("ggml-base.en.bin"),
    "granite": granite,
    "gpt-4o-transcribe": lambda: openrouter("openai/gpt-4o-transcribe"),
    "gpt-4o-mini-transcribe": lambda: openrouter("openai/gpt-4o-mini-transcribe"),
}


def wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


def samples(pcm):
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768


def typist(load_model, phrases):
    transcribe = load_model()
    first = True
    while (pcm := phrases.get()) is not None:
        text = " ".join(transcribe(pcm).split())
        if text and not NON_SPEECH.match(text):
            prefix = "" if first else " "
            subprocess.run(["xdotool", "type", "--clearmodifiers", "--delay", "4", "--", prefix + text])
            first = False


def recording_pid():
    try:
        pid = int(open(PIDFILE).read())
        os.kill(pid, 0)
        return pid
    except (FileNotFoundError, ValueError, ProcessLookupError):
        return None


def record(load_model):
    open(PIDFILE, "w").write(str(os.getpid()))

    rec = subprocess.Popen(
        ["arecord", "-q", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"],
        stdout=subprocess.PIPE,
    )
    signal.signal(signal.SIGUSR1, lambda *_: rec.terminate())

    # The model loads in the typist thread so slow loads overlap with speaking.
    phrases = queue.Queue()
    worker = threading.Thread(target=typist, args=(load_model, phrases))
    worker.start()

    phrase, n_frames, speech, quiet_run = bytearray(), 0, 0, 0
    while frame := rec.stdout.read(FRAME_BYTES):
        phrase += frame
        n_frames += 1
        rms = np.sqrt(np.mean(np.frombuffer(frame, np.int16).astype(np.float32) ** 2))
        loud = rms >= QUIET_RMS and n_frames > SETTLE_FRAMES
        speech += loud
        quiet_run = 0 if loud else quiet_run + 1
        if speech >= MIN_SPEECH_FRAMES and (quiet_run >= PAUSE_FRAMES or len(phrase) >= MAX_PHRASE_FRAMES * FRAME_BYTES):
            phrases.put(bytes(phrase))
            phrase, speech = bytearray(), 0
    if speech >= MIN_SPEECH_FRAMES:
        phrases.put(bytes(phrase))

    phrases.put(None)
    worker.join()
    os.remove(PIDFILE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", choices=MODELS, default="parakeet")
    args = parser.parse_args()
    if pid := recording_pid():
        os.kill(pid, signal.SIGUSR1)
    else:
        record(MODELS[args.model])

#!/usr/bin/env python3
"""morgons — single-file morning bulletin from Perplexity Sonar API with optional TTS."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

DEFAULT_TOPICS = [
    "cybersecurity threats and incidents",
    "semiconductor market and foundry status",
    "wood industry and pulp market",
    "Europe energy market and prices",
    "Nordics economy and business news",
    "geopolitical flashpoints and conflicts",
]

DEFAULT_CACHE_DIR = Path.home() / ".cache" / "morgons"
DEFAULT_WPM = 150
API_URL = "https://api.perplexity.ai/chat/completions"
DEFAULT_MODEL = "sonar"


# ---------------------------------------------------------------------------
# Perplexity API
# ---------------------------------------------------------------------------

def get_api_key() -> str:
    key = os.environ.get("PERPLEXITY_API_KEY", "").strip()
    if not key:
        sys.exit("Error: PERPLEXITY_API_KEY environment variable not set.")
    return key


def query_topic(topic: str, api_key: str, model: str) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    f"You are a morning briefing assistant. Today is {today}. "
                    "Provide concise, factual updates focused on the latest developments. "
                    "Prioritise perspective in this order: Finland first, then Europe, then the rest of the world. "
                    "Respond in plain prose only. Do not use markdown, bullet points, headers, "
                    "numbered lists, or citation markers. "
                    "Format each point as a separate paragraph."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Give me a morning briefing on: {topic}. "
                    "Cover the 3–5 most important recent developments, factually and briefly."
                ),
            },
        ],
    }
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode())
            return result["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        print(f"\nAPI error {e.code} for '{topic}': {body}", file=sys.stderr)
        return f"[Error fetching briefing for: {topic}]"
    except Exception as e:
        print(f"\nError for '{topic}': {e}", file=sys.stderr)
        return f"[Error fetching briefing for: {topic}]"


# ---------------------------------------------------------------------------
# Bulletin formatting
# ---------------------------------------------------------------------------

def load_topics_file(path: str) -> list[str]:
    topics = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                topics.append(line)
    return topics


def build_bulletin(topics: list[str], results: dict[str, str]) -> str:
    date_str = datetime.now().strftime("%A, %d %B %Y")
    parts = [f"MORNING BULLETIN — {date_str}", "=" * 60, ""]
    for i, topic in enumerate(topics, 1):
        parts.append(f"{i}. {topic.upper()}")
        parts.append("-" * 40)
        parts.append(results.get(topic, "[no data]"))
        parts.append("")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

def write_cache(
    cache_dir: Path,
    bulletin: str,
    topics: list[str],
    results: dict[str, str],
):
    cache_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().isoformat()
    (cache_dir / "latest.txt").write_text(bulletin, encoding="utf-8")
    (cache_dir / "latest.json").write_text(
        json.dumps({"timestamp": ts, "topics": topics, "results": results}, indent=2),
        encoding="utf-8",
    )
    (cache_dir / "topics-used.txt").write_text(
        "\n".join(topics) + "\n", encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# TTS
# ---------------------------------------------------------------------------

def strip_markdown(text: str) -> str:
    """Remove markdown formatting so TTS reads clean prose."""
    # Fenced code blocks
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    # Inline code
    text = re.sub(r"`[^`]*`", "", text)
    # ATX headings: strip leading hashes
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    # Bold/italic (*** ** * ___ __ _)
    text = re.sub(r"\*{1,3}|_{1,3}", "", text)
    # Links: keep label text
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # Images
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    # Citation markers like [1], [2][3]
    text = re.sub(r"(\[\d+\])+", "", text)
    # Blockquotes
    text = re.sub(r"^>\s?", "", text, flags=re.MULTILINE)
    # Setext headings (underline-style === or ---): keep the heading text, drop the underline
    text = re.sub(r"^([^\n]+)\n[=\-]{3,}\s*$", r"\1", text, flags=re.MULTILINE)
    # Horizontal rules and bare === / --- lines
    text = re.sub(r"^[=\-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    # Unordered list bullets (-, *, +)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)
    # Ordered list numbers
    text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)
    # Collapse excess blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def _speak_piper(text: str, model_path: str) -> bool:
    """Pipe text through piper → aplay. Returns True on success."""
    try:
        proc_piper = subprocess.Popen(
            ["piper", "--model", model_path, "--output_raw"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        proc_aplay = subprocess.Popen(
            ["aplay", "-r", "22050", "-f", "S16_LE", "-t", "raw", "-"],
            stdin=proc_piper.stdout,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        proc_piper.stdin.write(text.encode("utf-8"))
        proc_piper.stdin.close()
        proc_piper.wait()
        proc_aplay.wait()
        return proc_piper.returncode == 0
    except FileNotFoundError:
        return False


def _speak_espeak(text: str) -> bool:
    """Pipe text to espeak-ng --stdin. Returns True on success."""
    try:
        proc = subprocess.Popen(
            ["espeak-ng", "--stdin"],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        proc.stdin.write(text.encode("utf-8"))
        proc.stdin.close()
        proc.wait()
        return proc.returncode == 0
    except FileNotFoundError:
        return False


def find_local_onnx() -> str:
    """Return the first .onnx file (with a paired .onnx.json) found next to this script."""
    script_dir = Path(__file__).resolve().parent
    for onnx in sorted(script_dir.glob("*.onnx")):
        if Path(str(onnx) + ".json").exists():
            return str(onnx)
    return ""


def speak(text: str):
    piper_model = os.environ.get("PIPER_VOICE_MODEL", "").strip() or find_local_onnx()
    if piper_model:
        if shutil.which("piper") is None:
            print("warning: piper not found in PATH — falling back to espeak-ng.", file=sys.stderr)
        elif shutil.which("aplay") is None:
            print("warning: aplay not found in PATH (required by piper) — falling back to espeak-ng.", file=sys.stderr)
        elif _speak_piper(text, piper_model):
            return
        else:
            print("warning: piper failed — falling back to espeak-ng.", file=sys.stderr)

    if shutil.which("espeak-ng") is None:
        print(
            "warning: no TTS engine available — install espeak-ng or set PIPER_VOICE_MODEL.",
            file=sys.stderr,
        )
        return
    _speak_espeak(text)


# ---------------------------------------------------------------------------
# Sync print
# ---------------------------------------------------------------------------

def sync_print(text: str, wpm: int):
    """Print words one at a time at the given words-per-minute rate."""
    words = text.split()
    if not words:
        return
    delay = 60.0 / max(wpm, 1)
    for i, word in enumerate(words):
        end = " " if i < len(words) - 1 else "\n"
        print(word, end=end, flush=True)
        time.sleep(delay)


def speak_paragraphs(bulletin: str):
    """Print and speak the bulletin one paragraph at a time for rough sync."""
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", bulletin) if p.strip()]
    for i, para in enumerate(paragraphs):
        print(para, flush=True)
        print(flush=True)
        speak(strip_markdown(para))
        if i < len(paragraphs) - 1:
            time.sleep(1)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="morgons — morning bulletin via Perplexity Sonar API",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Environment variables:\n"
            "  PERPLEXITY_API_KEY   Required. Your Perplexity API key.\n"
            "  PIPER_VOICE_MODEL    Optional. Path to a Piper .onnx voice model.\n"
        ),
    )
    parser.add_argument(
        "--topic",
        action="append",
        dest="topics",
        metavar="TOPIC",
        help="Topic to cover (repeatable; overrides built-in defaults)",
    )
    parser.add_argument(
        "--topics-file",
        metavar="FILE",
        help="File with one topic per line (overrides built-in defaults)",
    )
    parser.add_argument(
        "--no-speak",
        action="store_false",
        dest="speak",
        help="Do not read the bulletin aloud",
    )
    parser.set_defaults(speak=True)
    parser.add_argument(
        "--sync-print",
        action="store_true",
        help="Print words gradually at approx. speech pace (see --wpm)",
    )
    parser.add_argument(
        "--wpm",
        type=int,
        default=DEFAULT_WPM,
        help=f"Words per minute for --sync-print (default: {DEFAULT_WPM})",
    )
    parser.add_argument(
        "--cache-dir",
        metavar="DIR",
        default=str(DEFAULT_CACHE_DIR),
        help=f"Cache directory (default: {DEFAULT_CACHE_DIR})",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Perplexity model to use (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--replay",
        action="store_true",
        help="Re-read the last cached bulletin without fetching new data",
    )
    args = parser.parse_args()

    cache_dir = Path(args.cache_dir)

    # --replay: load from cache and skip all API calls
    if args.replay:
        cached = cache_dir / "latest.txt"
        if not cached.exists():
            sys.exit(f"No cached bulletin found in {cache_dir}")
        bulletin = cached.read_text(encoding="utf-8")
        if args.speak:
            speak_paragraphs(bulletin)
        elif args.sync_print:
            sync_print(bulletin, args.wpm)
        else:
            print(bulletin)
        return

    # Resolve topics: --topics-file > --topic flags > built-in defaults
    if args.topics_file:
        topics = load_topics_file(args.topics_file)
        if not topics:
            sys.exit(f"No topics found in {args.topics_file!r}")
    elif args.topics:
        topics = args.topics
    else:
        topics = DEFAULT_TOPICS

    api_key = get_api_key()

    print(f"Fetching {len(topics)} briefing(s)…", file=sys.stderr)
    results: dict[str, str] = {}
    for topic in topics:
        print(f"  • {topic} … ", file=sys.stderr, end="", flush=True)
        results[topic] = query_topic(topic, api_key, args.model)
        print("done", file=sys.stderr)

    bulletin = build_bulletin(topics, results)
    write_cache(cache_dir, bulletin, topics, results)

    if args.speak:
        speak_paragraphs(bulletin)
    elif args.sync_print:
        sync_print(bulletin, args.wpm)
    else:
        print(bulletin)


if __name__ == "__main__":
    main()

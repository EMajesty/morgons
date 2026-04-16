# morgons

Single-file manual morning bulletin script for Linux using the Perplexity Sonar API plus optional local TTS.

## Requirements

- Python 3
- `PERPLEXITY_API_KEY` exported in your shell
- Optional speech output:
  - `piper` + `.onnx` + `.onnx.json` voice model + `aplay`, or
  - `espeak-ng`

## Basic use

```sh
chmod +x morgons.py
export PERPLEXITY_API_KEY='your-key-here'
./morgons.py
```

Speech is on by default. Use `--no-speak` to suppress it:

```sh
./morgons.py --no-speak
```

Without any topic arguments the script uses built-in defaults: cybersec, semiconductors, wood/pulp, Europe energy, Nordics economy, and geopolitical flashpoints. Briefings are written from a Finland → Europe → world perspective.

## Custom topics

Use a file:

```sh
./morgons.py --topics-file ~/topics.txt
```

Or pass topics directly:

```sh
./morgons.py \
  --topic "cybersecurity threats and incidents" \
  --topic "semiconductor market and foundry status"
```

## Voice

Drop a `.onnx` + `.onnx.json` pair alongside `morgons.py` and it will be picked up automatically (first match alphabetically). Override with an environment variable:

```sh
export PIPER_VOICE_MODEL="$HOME/voices/en_US-lessac-medium.onnx"
./morgons.py
```

The script pipes text through `piper --output_raw | aplay`. If piper or aplay are missing it falls back to `espeak-ng`. Missing engines are reported as warnings to stderr.

When speaking, the bulletin is printed and spoken one paragraph at a time with a 1-second pause between paragraphs.

## Replay

Re-read the last cached bulletin without fetching new data:

```sh
./morgons.py --replay
./morgons.py --replay --no-speak
```

## Other options

| Flag | Default | Description |
|---|---|---|
| `--model MODEL` | `sonar` | Perplexity model |
| `--sync-print` | off | Print words gradually at speech pace (when `--no-speak`) |
| `--wpm N` | `150` | Words per minute for `--sync-print` |
| `--cache-dir DIR` | `~/.cache/morgons` | Where to write cached output |

## Cache

The script writes to `~/.cache/morgons/` by default:

- `latest.txt`
- `latest.json`
- `topics-used.txt`

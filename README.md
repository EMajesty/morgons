# morgons

Single-file manual morning bulletin script for Linux using the Perplexity Sonar API plus optional local TTS.

## Requirements

- Python 3
- `PERPLEXITY_API_KEY` exported in your shell
- Optional speech output:
  - `piper` + `.onnx` voice model + `aplay`, or
  - `espeak-ng`

## Basic use

```sh
chmod +x morgons.py
export PERPLEXITY_API_KEY='your-key-here'
./morgons.py
```

Without any topic arguments, the script uses built-in defaults for cybersec, semiconductors, wood/pulp, Europe energy, Nordics economy, and geopolitical flashpoints.

## Custom topics

Use a file:

```sh
./morgons.py --topics-file ~/topics.txt
```

Or pass topics directly:

```sh
./morgons.py \
  --topic "cybersecurity threats and incidents" \
  --topic "semiconductor market and foundry status" \
  --topic "wood industry and pulp market" \
  --speak
```

## Voice

Set a Piper model if you want better local speech:

```sh
export PIPER_VOICE_MODEL="$HOME/voices/en_US-lessac-medium.onnx"
./morgons.py --speak
```

If Piper is unavailable or fails, the script falls back to `espeak-ng`, and `--sync-print` makes terminal output appear gradually at an approximate speech pace based on a configurable words-per-minute value.

Pass `--model` to override the default Perplexity model:

```sh
./morgons.py --model sonar-pro
```

## Cache

The script writes to `~/.cache/morgons/` by default:

- `latest.txt`
- `latest.json`
- `topics-used.txt`

You can change that with `--cache-dir`.

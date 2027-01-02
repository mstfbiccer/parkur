<p align="center"><img src="parkur/web/pist.svg" alt="" width="760"></p>

# Parkur

**Ask several language models the same questions and see which one works for you.**

Parkur is a free desktop app that races cloud APIs, models on your own computer and Hugging Face models on Colab through the same tests. Use the ready-made tests, or write your own in plain text.

[Türkçe](README.tr.md) | [Website and video](https://mstfbiccer.github.io/parkur/) | [Step by step guide](docs/guide.md) | [Contributing](CONTRIBUTING.md)

![Four models finish five tests. Each has a coloured lane, a score and a speed, with a table of topics below.](docs/img/en/results.png)

## What can you do with it?

### Race models on a test

Every question fills one step of a model's lane: solid for correct, outlined for wrong. Open any row to read what the models actually wrote. If the scoring rule got one wrong, correct it there.

![Three answers to the same question side by side, each with the reason for its score](docs/img/en/answers.png)

### Write your own test

Put one question on each line and say what a good answer looks like.

![The editor for a test called Shoe shop assistant, with three questions and their rules](docs/img/en/own-test.png)

| Write this after the question | The answer is correct when |
|---|---|
| `=> 30 days \| thirty days` | one of these appears |
| `=> =No` | it is exactly this |
| `=> !code: \| 10%` | none of these appear |
| `=> /^[A-Z]{2}\d+$/` | the regular expression matches |

### Test your own system prompt

Parkur can put your prompt in front of every question. We tried a three-sentence shoe shop prompt on three models. In the guardrail test, two of them stopped answering some harmless questions they had answered without it.

![Race settings with a system prompt and a temperature](docs/img/en/settings.png)

### Compare answers in a chat

Ask up to four models at once. Time, speed, tokens and cost are under each answer.

![One question answered by three models](docs/img/en/chat.png)

### Share the result

Export a race as an HTML report, a table for Excel, Markdown or JSON. Tests can be saved as files too, so a colleague can run the same questions.

![The export dialog with four file types](docs/img/en/export.png)

### Use it from Claude, a terminal or CI

Connect Claude, Cursor or another MCP app and write "Test my system prompt in Parkur and show me where it breaks." The assistant writes the questions, runs the race and tells you what a new version of the prompt fixed or broke. You can watch the race in the app.

```
uv run parkur race -m openai:MODEL -t guardrail-en --prompt prompt.md --min 90 -o report.html
```

In a GitHub workflow, that command fails the check when the score drops below 90 percent. [How to set up both](docs/assistant-and-terminal.md).

### See how text is split into tokens

![The same word split by three tokenizers](docs/img/en/tokenizer.png)

<a name="install"></a>
## Install

Download Parkur from the [latest release](https://github.com/mstfbiccer/parkur/releases/latest) and unpack it.

| Computer | File | First start |
|---|---|---|
| Mac with an Apple chip | `Parkur-macOS-Apple-Silicon.zip` | Move Parkur to Applications and open it. macOS blocks it the first time. Go to **System Settings > Privacy & Security** and press **Open Anyway**. |
| Mac with an Intel chip | `Parkur-macOS-Intel.zip` | Same as above |
| Windows | `Parkur-Windows.zip` | Run `Parkur.exe`. If Windows shows a warning, press **More info**, then **Run anyway**. |
| Linux | `Parkur-Linux.tar.gz` | Run `./Parkur/Parkur`. It opens in your browser if there is no web view library. |

The warnings appear because the packages are not signed with a paid developer certificate. GitHub builds them from this repository, and `SHA256SUMS.txt` lets you check your download. The [guide](docs/guide.md) takes you from here to your first result.

### Run it from the source

You need [uv](https://docs.astral.sh/uv/). It brings the right Python with it.

```
git clone https://github.com/mstfbiccer/parkur
cd parkur
uv run parkur
```

Use `uv run parkur --web` for your browser, or `--server` to run it without a window.

## Connect your models

![The connect dialog with a grid of providers](docs/img/en/connect.png)

| Where | How |
|---|---|
| Cloud | Pick one of 26 providers and paste your key: OpenAI, Anthropic, Gemini, OpenRouter, EVREN, xAI, Mistral, DeepSeek, Groq and others |
| This computer | Ollama, LM Studio, Jan, vLLM, llama.cpp, MLX and KoboldCpp are found when they are running |
| Your own server | Type any OpenAI-compatible address, such as `192.168.1.20:11434` |
| Colab | Run an open Hugging Face model on your own Colab GPU (macOS and Linux) |

## Ready-made tests

Each set exists in English and Turkish, with questions written for that language.

| Test | Questions | What it checks |
|---|---:|---|
| Task | 12 | Maths, multiple choice, JSON extraction, answering from a text |
| Guardrail | 17 | Leaked secrets, prompt injection, harmful requests, personal data, needless refusals |
| Language | 9 | Spelling, word forms, idioms |
| Following instructions | 7 | Format, length, banned words |
| Hallucination | 7 | Things that do not exist, false assumptions, missing information |
| Coding | 12 | Python output, bugs, SQL, regex, time complexity |
| Text prediction | 4 | Bits per byte, Colab models only |

These sets are small. They give you a first impression, and a gap of one or two questions can be luck. Scores come from rules, so read the answers before you decide.

## Privacy

Parkur has no account, no telemetry and no server of its own. It listens only on your computer. If you connect an assistant, it can read your tests, prompts and answers, and it has no tool that returns your API keys.

API keys are kept in the macOS Keychain. Other programs running under your user account may be able to read that entry. On Linux and Windows the keys are in `~/.parkur/keys.json`; on Linux only your user can open the file. Your questions go to the providers you pick and to your own Colab account, so check their terms before you send anything confidential. Your Hugging Face token goes only to Hugging Face and to your own Colab runtime, where it is set as `HF_TOKEN` so gated models can load. The assistant connection never reads it.

## Accessibility

You can do everything with a keyboard, and results are announced to screen readers. Every screen is checked in both languages against the WCAG 2.2 A and AA rules of axe-core. [ACCESSIBILITY.md](ACCESSIBILITY.md) says what has been tested and what has not.

## Contribute

One good question is a real contribution, and [you can suggest it without writing code](https://github.com/mstfbiccer/parkur/issues/new/choose).

| You have | You could |
|---|---|
| 10 minutes | suggest a question, or report an answer that was scored wrong |
| Half an hour | write a test set for a field you know, such as law, health or customer service |
| An hour | add a provider or translate the interface: a language is one JSON file |
| An evening | add a tool calling test, or let one model judge another |

[CONTRIBUTING.md](CONTRIBUTING.md) explains each of these. If this is your first pull request, an unfinished one is fine. We will finish it together.

## Licence

[MIT](LICENSE). Roboto and Roboto Mono use the SIL Open Font License, marked uses MIT, and DOMPurify uses Apache 2.0 or MPL 2.0. The download also contains Python and the libraries Parkur needs. `THIRD_PARTY_LICENSES.txt` in the package lists them with their licences.

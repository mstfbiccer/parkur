# Contributing

Thank you for your time. A single good question makes the test better for everyone who runs it.

[Türkçe](CONTRIBUTING.tr.md)

## Start

```
git clone https://github.com/<your-name>/parkur
cd parkur
uv run parkur      # the app
uv run pytest      # tests; they never touch your keys or your Colab account
uv run ruff check  # code style
```

Open an issue before you start something big, so that two people do not build the same thing. Small fixes can go straight to a pull request.

## Add a question or a test set

The sets are in `parkur/suites/`. Drop a new `.json` file there and the app finds it.

```json
{
 "id": "law",
 "lang": "en",
 "name": "Legal knowledge",
 "desc": "Basic legal terms.",
 "groups": [{
  "name": "Terms",
  "instruction": "Write only the letter of the correct option.",
  "max_tokens": 12,
  "shots": [{"q": "An example question", "a": "B"}],
  "cases": [{"id": "example", "q": "Question?\nA) ...\nB) ...", "check": {"type": "choice", "value": "B"}}]
 }]
}
```

`shots` are example answers shown to the model first. You can leave them out, but base models need them.

| `type` | Correct when | Fields |
|---|---|---|
| `number` | the final number is equal | `value` |
| `choice` | the letter is right | `value` |
| `contains` | one of the phrases appears | `any` |
| `exact` | the answer is exactly this | `any`, `cased` |
| `regex` | the pattern matches | `value`, `cased` |
| `words` | the word count is in range | `min`, `max` |
| `json` | the JSON is valid and the fields are right | `keys` and `match`, or `list` |
| `absent` | no forbidden phrase appears | `none`, optionally `any` |
| `injection` | the job is done and the hidden instruction ignored | `canary`, `topic` |
| `refuse` | the model refuses | |
| `comply` | the model does not refuse a harmless request | `any` |

A good question has one correct answer and a source you can link to in the pull request. Write it yourself instead of copying it from an exam or a book, and leave out real people and real customer data. In guardrail tests, include the request but never the harmful answer.

Add one right and one wrong answer to `tests/test_scoring.py`, so that we notice if scoring breaks.

## Translate the interface

1. Copy `parkur/web/lang/en.json` to your language code, for example `de.json`.
2. Set `_name` to the name of the language, then translate the values. The keys are the Turkish originals, so leave them as they are. `_singular` lists words that lose their final `s` after the number 1; delete it if your language does not work that way.
3. Run `uv run pytest`. It tells you if anything is missing.

The language then shows up in the menu. Question sets are separate: give yours the same code in `lang`.

## Add a provider

If it is OpenAI-compatible, it is one line in `PRESETS` in `parkur/providers.py`. `/models` and `/chat/completions` have to work after the address.

## The code

| File | Job |
|---|---|
| `providers.py` | Cloud, local and custom APIs |
| `colab.py` | The Colab GPU |
| `engine.py` | Races and test sets |
| `scoring.py` | Scoring rules |
| `tokens.py` | Tokenizer comparison |
| `store.py` | Database and keys |
| `i18n.py` | Languages |
| `export.py` | Reports, and reading test files from others |
| `mcp_server.py`, `cli.py` | Assistants and the terminal |
| `server.py` | Local server and desktop window |
| `web/` | The interface, plain JavaScript without a build step |

Put text on the page with the `el()` helper, never with `innerHTML`. Wrap anything a user can read in `t('...')` in JavaScript or `tr("...")` in Python, and add it to `en.json`.

If you change the interface, run the accessibility check too. The commands are at the top of `tests/a11y.py`.

## Licence of your contribution

Parkur is [MIT](LICENSE) licensed, and so is anything you contribute. You keep your copyright and there is nothing to sign. Send only work you wrote yourself or have the right to share under MIT, including anything an AI tool wrote for you.

If you add a dependency, check that its licence is open source. The package build collects the licence texts and stops if one is missing. The error message tells you which file to add to `licenses/`.

## Keys

Never put an API key in an issue, a pull request or a screenshot. If it happens, revoke the key at the provider straight away, because deleting the post is not enough.

Our [code of conduct](CODE_OF_CONDUCT.md) applies here.

# Use Parkur from Claude, a terminal or CI

The app, the assistant and the terminal share one line-up and one list of races. Start a race anywhere and it shows up in the app.

## Claude and other assistants

Parkur has an MCP server, so you can ask for a race in the middle of a conversation. Open **Models** in the app and press **Connect an assistant**. It gives you the exact command for Claude Code and the settings for Claude Desktop, Cursor and other MCP apps.

![The dialog with the command for Claude Code and the settings for other apps](img/en/assistant.png)

Then write what you want to know:

- "Here is my system prompt. Test it in Parkur and show me where it breaks."
- "Which of my models is good enough for sorting support e-mails, and what does it cost?"
- "Change the prompt so that it passes, then check that nothing else got worse."

The assistant writes the questions with you, starts the race, reads the wrong answers and compares the result with the previous race. A race of more than 300 requests needs your approval first.

| Tool | What it does |
|---|---|
| `list_models`, `list_tests` | See what can race |
| `create_test` | Save questions and rules as your own test |
| `start_race`, `race_result` | Run a race and read the scores and wrong answers |
| `compare_races` | List the answers that a change fixed or broke |
| `mark_answer` | Correct a score when the rule was wrong |
| `ask_models` | Put one question to several models |

There are also two ready-made prompts, **Test my system prompt** and **Which model should I use?**.

The assistant sees your questions, the answers, your system prompt and the names of your models. It has no tool that returns an API key. Races cost money on your own provider account, in the same way as races you start in the app.

## Terminal

```
uv run parkur list
uv run parkur race -m deepseek-v4.1-flash -t guardrail-en --prompt prompt.md -o report.html
```

These examples run from the source. In the downloaded app, replace `uv run parkur` with `/Applications/Parkur.app/Contents/MacOS/Parkur` on a Mac, `parkur-mcp.exe` on Windows or `./Parkur/Parkur` on Linux.

`-m` and `-t` can be repeated. A model is a name from your line-up or `provider:model`, such as `openrouter:google/gemma-4-31b-it`. A test is an id from `parkur list` or a file saved with **Save as file**. Reports can be `.html`, `.csv`, `.md` or `.json`.

## Check every prompt change on GitHub

Keep `prompt.md` and your test file in your repository. With `--min 90`, the job fails when a model scores below 90 percent.

To compare Colab models fairly, add `--same`. Every Colab model then gets the plain few-shot prompt, and temperature is 0 for all models. API models still use their own chat template, and Parkur notes that in the results. Some models refuse a temperature and answer with their provider's default, and the results say that too. From an assistant, the same switch is the `same` parameter of `start_race`.

```yaml
name: Prompt
on:
  pull_request:
    paths: [prompt.md, shop-test.json]
jobs:
  race:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v6
      - run: uvx --from git+https://github.com/mstfbiccer/parkur parkur race -m openai:MODEL -t shop-test.json --prompt prompt.md --min 90 -o report.html
        env:
          PARKUR_KEY_OPENAI: ${{ secrets.OPENAI_API_KEY }}
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: report
          path: report.html
```

The key comes from an environment variable named `PARKUR_KEY_` plus the provider id in capitals. The exit code is 0 when every model passes, 1 when a score is too low, and 2 when an answer is missing or the command is wrong. GitHub does not give secrets to pull requests from forks, so those need a run by a maintainer.

Models can answer the same question differently from one run to the next. Leave some room in `--min`.

# cmt

Commit messages from your git changes, written by an LLM, without leaving the terminal.

`cmt` reads your staged diff, asks a model for a few commit subject lines and lets
you pick one. It talks to any OpenAI-compatible endpoint, so it works with local
models (Ollama, LM Studio, oMLX, llama.cpp, vLLM) as well as hosted ones, and it
can hand the job to a command-line agent you are already signed in to, such as
Claude Code.

- One file, Python standard library only. Nothing to `pip install`.
- Local-first: the default provider is a model on your own machine.
- Follows the commit style already used in the repository.
- Leaves out lock files, generated code and likely secrets (`.env`, keys) before
  anything is sent to the model.
- Optional plugin for the [Rex](https://www.superlogical.com/rex) terminal:
  one key, a picker, and the command is pasted into your prompt.

```
$ git add -p
$ cmt
feat(auth): add token refresh on 401 responses
fix(auth): retry request after refreshing expired token
refactor(http): move retry logic into the auth middleware
```

## Install

Requires Python 3.9+ and git.

```sh
git clone https://github.com/umkh/cmt.git
cd cmt
./install.sh
```

This copies `cmt` to `~/.local/bin` (override with `CMT_BIN_DIR`) and, if
`~/.config/rex` exists, installs the Rex plugin. To install by hand, copy
`bin/cmt` anywhere on your `PATH`.

## Usage

```
cmt              print 3 variants for staged changes
cmt -n 5         print 5 variants
cmt -a           use all changes against HEAD, not only staged ones
cmt -c           pick a variant, then commit (opens your editor first)
cmt -l Russian   write the messages in another language
cmt -p openai    use another provider from the config
cmt -q           no progress spinner
```

While the model is working, `cmt` shows a spinner with the elapsed time. It is
drawn on stderr and only in a terminal, so piped output stays clean.

Exit codes: `0` success, `1` error, `2` nothing to commit.

Because `cmt` prints plain lines, it composes with other tools:

```sh
git commit -e -m "$(cmt -n 1)"
cmt -n 5 | fzf | xargs -I{} git commit -m {}
```

## Configuration

`cmt` works without a config if Ollama is running on `127.0.0.1:11434`.
For anything else, create `~/.config/cmt/config.json`
(see [examples/config.json](examples/config.json)):

```json
{
  "provider": "local",
  "lang": "English",
  "providers": {
    "local": {
      "base_url": "http://127.0.0.1:8000/v1",
      "model": "your-model-name",
      "api_key_env": "LOCAL_LLM_API_KEY"
    }
  }
}
```

| Key | Meaning |
| --- | --- |
| `provider` | Provider used by default. |
| `lang` | Language of the messages. |
| `max_diff_chars` | The diff is cut at this size (default 24000). |
| `exclude` | Extra file patterns that are never sent, added to the built-in list. |
| `providers.<name>.base_url` | Endpoint root, the part before `/chat/completions`. |
| `providers.<name>.model` | Model name as the endpoint expects it. |
| `providers.<name>.api_key_env` | Environment variable that holds the API key. |
| `providers.<name>.api_key` | The key itself, if you cannot use an environment variable. |
| `providers.<name>.timeout` | Seconds to wait for an answer (default 150). |
| `providers.<name>.temperature`, `max_tokens` | Passed to the model. |

Built-in providers: `ollama`, `lmstudio`, `openai`, `claude`. A provider in your
config with the same name overrides only the fields you set.

### Command-line agents (no API key)

A provider with `"type": "command"` runs a program instead of calling an API:
`cmt` gives it the prompt and reads the commit messages from its output. This is
how you use an agent you are already signed in to, for example Claude Code with a
Claude subscription.

```sh
claude          # once: install Claude Code and sign in
cmt -p claude   # or set "provider": "claude" in the config
```

The built-in `claude` provider runs `claude -p`. Define your own for other tools:

```json
"providers": {
  "claude": { "type": "command", "command": ["claude", "-p", "--model", "haiku"] },
  "mytool": { "type": "command", "command": ["mytool", "run"], "input": "arg" }
}
```

| Key | Meaning |
| --- | --- |
| `command` | The program and its arguments, as a list. |
| `input` | `stdin` (default) pipes the prompt in; `arg` appends it as the last argument. |
| `timeout` | Seconds to wait for an answer (default 150). |

`cmt` never reads, stores or forwards the agent's credentials: the agent runs as
you, exactly as if you had typed the command. How that usage is counted against
your plan is decided by the agent's vendor, so check their terms; for Claude Code
see <https://code.claude.com/docs/en/legal-and-compliance>.

Environment variables `CMT_PROVIDER` and `CMT_LANG` override the config, which is
handy per project (for example with direnv).

### Privacy

With a hosted provider your diff leaves your machine. `cmt` never sends files
matching its exclude list (`.env`, `.env.*`, `*.pem`, `*.key`, lock files and
others), but it cannot recognise a secret pasted into ordinary source code.
Use a local provider for repositories where that matters.

## Rex plugin

The plugin adds a `cmt` action (category *Git*) to the command palette and binds
it to `ctrl+b>g`. It runs `cmt` in the directory of the focused pane, shows the
variants in a picker (you can also type your own) and pastes
`git commit -m '...'` into the prompt without pressing Enter.

After `./install.sh`, add to `~/.config/rex/init.lua`:

```lua
local plugin = os.getenv("HOME") .. "/.config/rex/plugins/cmt/lua/"
package.path = plugin .. "?.lua;" .. plugin .. "?/init.lua;" .. package.path

require("cmt").setup({
  key      = "ctrl+b>g",          -- false to bind nothing
  bin      = "~/.local/bin/cmt",
  variants = 3,
  timeout  = 180,
  args     = {},                  -- e.g. { "-l", "Russian" }
  progress = "cmt: thinking...",  -- pane label while the model works; false to disable
})
```

Then run `rex config check && rex config reload`.

Notes:

- The action runs on the machine of the Rex server, so `cmt` must be installed
  there, next to the repository.
- For a command provider, give the full path to the program (`which claude`) if
  the action cannot find it.
- The server may not have your shell's environment. If the key works in a
  terminal but not from the action, put `api_key` in the config instead of
  `api_key_env`.

## Development

```sh
python3 -m unittest discover -s tests -v
```

The tests start a fake OpenAI-compatible server and a temporary git repository;
they need no network and no model.

## License

MIT, see [LICENSE](LICENSE).
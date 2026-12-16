# cmt

Commit messages from your git changes, written by an LLM, without leaving the terminal.

`cmt` reads your staged diff, asks a model for a few commit subject lines and lets
you pick one. It talks to any OpenAI-compatible endpoint, so it works with local
models (Ollama, LM Studio, oMLX, llama.cpp, vLLM) as well as hosted ones.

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
```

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

Built-in providers: `ollama`, `lmstudio`, `openai`. A provider in your config with
the same name overrides only the fields you set.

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
})
```

Then run `rex config check && rex config reload`.

Notes:

- The action runs on the machine of the Rex server, so `cmt` must be installed
  there, next to the repository.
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

-- cmt for Rex: generate a commit message for the repository in the current pane.
--
--   require("cmt").setup({
--     key      = "ctrl+b>g",        -- false to bind nothing
--     bin      = "~/.local/bin/cmt",
--     variants = 3,
--     timeout  = 180,               -- seconds to wait for the model
--     args     = {},                -- extra flags, e.g. { "-l", "Russian" }
--     progress = "cmt: thinking...",-- pane label while the model works; false to disable
--   })
--
-- The chosen message is pasted into the prompt as `git commit -m '...'`
-- WITHOUT Enter, so you can still edit it.

local M = {}

local TERMINAL = "com.superlogical.terminal"

local defaults = {
  key      = "ctrl+b>g",
  bin      = "~/.local/bin/cmt",
  variants = 3,
  timeout  = 180,
  args     = {},
  progress = "cmt: thinking...",   -- pane label while the model works; false to disable
}

local function expand(path)
  return (path:gsub("^~", os.getenv("HOME") or "~"))
end

-- The terminal reports its directory as a plain path or as a file:// URL.
local function current_dir()
  local pwd = rex.block.call(TERMINAL, "pwd", {})
  if type(pwd) == "table" then pwd = pwd.pwd or pwd.path or pwd.cwd end
  if type(pwd) ~= "string" or pwd == "" then return nil end
  pwd = pwd:gsub("^file://[^/]*", "")
  pwd = pwd:gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end)
  return pwd
end

local function show(title, text)
  rex.ui.pick{ title = title, items = { (text and text ~= "") and text or "(no details)" } }
end

-- Progress is shown as the label of the pane. Failures here must never break
-- the action, hence pcall.
local function set_label(ctx, label)
  if not (ctx and ctx.block_id) then return end
  pcall(rex.session.set_block_label, { block_id = ctx.block_id, label = label })
end

local function shell_quote(s)
  return "'" .. s:gsub("'", "'\\''") .. "'"
end

function M.generate(opts, ctx)
  local dir = current_dir()
  if not dir then return show("cmt", "Cannot detect the directory of this pane") end

  local argv = { expand(opts.bin), "-n", tostring(opts.variants) }
  for _, a in ipairs(opts.args) do argv[#argv + 1] = a end

  -- Runs on the machine of the Rex server, which is where the repository is.
  if opts.progress then set_label(ctx, opts.progress) end
  local r, err = rex.exec(argv, { cwd = dir, timeout = opts.timeout })
  if opts.progress then set_label(ctx, "") end
  if not r then return show("cmt failed to start", tostring(err)) end
  if not r.ok then
    if r.timed_out then return show("cmt", "The model did not answer in time") end
    return show("cmt", ((r.stderr or ""):gsub("%s+$", "")))
  end

  local items, seen = {}, {}
  for line in (r.stdout or ""):gmatch("[^\r\n]+") do
    if not seen[line] then seen[line] = true; items[#items + 1] = line end
  end
  if #items == 0 then return show("cmt", "The model returned nothing") end

  local choice = items[1]
  if #items > 1 then              -- a single variant needs no picker
    choice = rex.ui.pick{
      title       = "Commit message",
      placeholder = "Pick a variant or type your own",
      items       = items,
      allow_other = true,
    }
    if type(choice) == "table" then choice = choice.text end
  end
  if not choice or choice == "" then return end   -- cancelled

  rex.block.call(TERMINAL, "input", {
    parts = { { paste = "git commit -m " .. shell_quote(choice) } },
  })
end

function M.setup(user)
  local opts = {}
  for k, v in pairs(defaults) do opts[k] = v end
  for k, v in pairs(user or {}) do opts[k] = v end

  rex.action{
    name        = "cmt",
    title       = "cmt: generate commit message",
    description = "Suggest commit messages for the staged changes of this pane",
    category    = "Git",
    keywords    = { "git", "commit", "ai" },
    run         = function(ctx) return M.generate(opts, ctx) end,
  }
  if opts.key then rex.bind(opts.key, "cmt") end
end

return M

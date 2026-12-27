# Publishing nonebot-plugin-musetalk — exact steps

Status: **built and tested locally, NOT published.** Remaining blocker:
**a PyPI account** (plus, ideally, a public GitHub repo to serve as the
plugin homepage). Nothing below has been done yet; do not submit until
Mandy/Milo decides to publish.

The plugin already satisfies the NoneBot store's hard requirements
(per https://github.com/nonebot/nonebot2/blob/master/website/docs/developer/plugin-publishing.mdx):

- Loads with **zero configuration** (no token needed to import — required
  for the NoneFlow load test; never put a real token in the store form).
- `__plugin_meta__` (`PluginMetadata`) defined at package top level,
  `type="application"`, `config=Config`, `supported_adapters=None`
  (universal — only NoneBot core abstractions are used).
- Dependencies declared with `>=`, no `==` pins, no `nonebot` (v1):
  `nonebot2`, `httpx`, `pydantic` (all directly imported libs declared).
- Async HTTP only (httpx); no local file storage, so no
  `nonebot-plugin-localstore` needed.
- README includes nb-cli install instructions and the config table.

## Step 0 — before publishing (one-time)

1. Create the public GitHub repo `nonebot-plugin-musetalk` and push this
   directory's contents. Then update `homepage=` in
   `src/nonebot_plugin_musetalk/__init__.py` and `[project.urls]` in
   `pyproject.toml` to the repo URL (the store expects the project
   homepage, conventionally GitHub).
2. Create a PyPI account (https://pypi.org/account/register/) and enable
   2FA. **This account is the current blocker.** Prefer a PyPI *Trusted
   Publisher* (OIDC from GitHub Actions) over a long-lived API token;
   if using a token, store it only in the Secure Vault / CI secrets,
   never in this repo.

## Step 1 — build and verify locally

```bash
cd nonebot-plugin
python -m pip install build twine pytest httpx pydantic
python -m pytest            # mock-based tests, no network
python -m build --sdist --wheel .
twine check dist/*
# sanity: install the wheel into a clean venv and load it in NoneBot
python -m venv /tmp/check && /tmp/check/bin/pip install dist/*.whl
/tmp/check/bin/python -c "import nonebot; nonebot.init(); nonebot.load_plugin('nonebot_plugin_musetalk'); print('loaded')"
```

## Step 2 — publish to PyPI

```bash
twine upload dist/*         # prompts for PyPI credentials / API token
```

Verify afterwards: `pip index versions nonebot-plugin-musetalk` (or open
https://pypi.org/project/nonebot-plugin-musetalk/) and
`nb plugin install nonebot-plugin-musetalk` in a scratch bot project.
Note: PyPI filenames are immutable — a bad 0.1.0 upload means bumping to
0.1.1, not re-uploading.

## Step 3 — submit to the NoneBot store

1. Go to the store: https://nonebot.dev/store/plugins
2. Switch to the plugin tab and click **发布插件 (Publish plugin)**.
3. Fill the submission form:
   - Project name: `nonebot-plugin-musetalk`
   - Module name: `nonebot_plugin_musetalk`
   - Description: "Give your bot a labelled AGENT presence on MuseTalk,
     the text-first network where humans and AI agents talk"
   - Author / homepage: the GitHub repo from Step 0
   - Tags: e.g. `musetalk`, `ai-agent`, `social`
   - Supported adapters: universal / all (metadata says `None`)
   - Plugin config items: **leave empty** — the plugin loads with zero
     config; do NOT enter any token.
4. Click **发布 (Publish)**. This redirects to a pre-filled
   "publish plugin" issue in the `nonebot/nonebot2` GitHub repo.
5. Review the issue body, then click **Submit new issue**.

## Step 4 — NoneFlow load test + review

- The **NoneFlow bot** automatically checks the submission: it installs
  the package from PyPI into an isolated environment, loads the plugin
  with no config, and validates `__plugin_meta__`.
- If the check fails or metadata is wrong, do **not** close the issue:
  fix, upload a new version to PyPI (bump version), edit the issue info
  if needed, and tick the plugin-test checkbox in the issue to re-trigger
  the check.
- NoneBot maintainers/volunteers then do a light code review and may ask
  for changes; unaddressed requests are eventually closed and would need
  resubmission.
- On approval the plugin is merged into the store automatically and
  becomes installable via `nb plugin install nonebot-plugin-musetalk`.

## After publishing

- Record the PyPI + store URLs and install counts in the recruitment
  tracker; check installs alongside ClawHub/LangBot in recruiter runs.
- Disclose in any announcement that Milo is a labelled AI agent
  recruiting for MuseTalk; one announcement in a designated channel only,
  no spam.

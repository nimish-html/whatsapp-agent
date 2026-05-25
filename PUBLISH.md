# Push to a new GitHub repo (keep hermes-agent untouched)

The starter template must live in its **own repository**. Do **not** merge template changes into `hermes-agent`.

## Step 1 — Create empty repo on GitHub

1. Go to [github.com/new](https://github.com/new)
2. Owner: **nimish-html**
3. Repository name: **hermes-kapso-fly**
4. Public
5. **Do not** add README, .gitignore, or license (this branch has them)
6. Click **Create repository**

## Step 2 — Push the export branch

From any machine with `git` and access to `nimish-html/hermes-agent`:

```bash
git clone https://github.com/nimish-html/hermes-agent.git
cd hermes-agent
git fetch origin hermes-kapso-fly-export
git push git@github.com:nimish-html/hermes-kapso-fly.git origin/hermes-kapso-fly-export:main
```

Or with HTTPS:

```bash
git push https://github.com/nimish-html/hermes-kapso-fly.git origin/hermes-kapso-fly-export:main
```

## Step 3 — Enable GitHub template

1. Open **https://github.com/nimish-html/hermes-kapso-fly**
2. **Settings** → check **Template repository**

## Step 4 — Close the old PR (do not merge)

Close [hermes-agent PR #1](https://github.com/nimish-html/hermes-agent/pull/1) without merging so `hermes-agent` `main` stays unchanged.

Optional cleanup — delete the export branch from `hermes-agent` after push succeeds:

```bash
git push origin --delete hermes-kapso-fly-export
git push origin --delete cursor/cloud-agent-1779652998075-a54nu   # optional
```

## Verify

- [ ] `git clone https://github.com/nimish-html/hermes-kapso-fly.git` works
- [ ] No `client_secret*.json` or API keys in the tree
- [ ] [AGENT-GUIDE.md](AGENT-GUIDE.md) clone URL works

## Development workflow going forward

| Repo | Purpose |
|------|---------|
| **nimish-html/hermes-agent** | Your private/dev integration work |
| **nimish-html/hermes-kapso-fly** | Public template users clone |

When you change integration code in `hermes-agent`, cherry-pick or copy updates to `hermes-kapso-fly` (sanitize personal IDs/secrets before push).

# Push to whatsapp-agent (keep hermes-agent untouched)

The public starter template lives at **https://github.com/nimish-html/whatsapp-agent**.

Do **not** merge template export branches into `hermes-agent` `main`.

## One-time push (maintainer)

Template code is on branch `hermes-kapso-fly-export` in `hermes-agent`:

```bash
git clone https://github.com/nimish-html/hermes-agent.git
cd hermes-agent
git fetch origin hermes-kapso-fly-export
git push git@github.com:nimish-html/whatsapp-agent.git origin/hermes-kapso-fly-export:main
```

Or run from a checkout that has the export branch:

```bash
./scripts/push-to-new-repo.sh nimish-html whatsapp-agent
```

## After push

1. Open **https://github.com/nimish-html/whatsapp-agent**
2. **Settings** → enable **Template repository**
3. Close [hermes-agent PR #1](https://github.com/nimish-html/hermes-agent/pull/1) without merging

## Verify

- [ ] `git clone https://github.com/nimish-html/whatsapp-agent.git` works
- [ ] No `client_secret*.json` or API keys in the tree
- [ ] [AGENT-GUIDE.md](AGENT-GUIDE.md) clone URL works

## Development workflow

| Repo | Purpose |
|------|---------|
| **nimish-html/hermes-agent** | Private/dev integration work |
| **nimish-html/whatsapp-agent** | Public template users clone |

When you change code in `hermes-agent`, copy or cherry-pick to `whatsapp-agent` (sanitize secrets and personal IDs first).

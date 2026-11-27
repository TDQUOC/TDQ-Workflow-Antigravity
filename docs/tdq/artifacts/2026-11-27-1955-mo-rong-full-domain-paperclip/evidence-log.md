# Evidence Log — 2026-11-27-1955-mo-rong-full-domain-paperclip

| # | ID | Shard | Claim | Source | Confidence |
|---|---|---|---|---|---|
| 1 | `0b69d14d9860` | `s1` | Paperclip AGENT_ROLES defines 12 agent roles (ceo, cto, cmo, cfo, security, engineer, designer, pm, qa, devops, researcher, general) | `C:/Users/admin/Documents/paperclip/packages/shared/src/constants.ts:53-82` | `high` |
| 2 | `2803448e805b` | `s1` | Teams catalog bundles 5 teams in catalog.json (core-exec-team, product-design, product-engineering, speko-company-phone-agent, content-machine) | `C:/Users/admin/Documents/paperclip/packages/teams-catalog/generated/catalog.json:1-5` | `high` |
| 3 | `552372be530f` | `s1` | TDQ core ships 4 domain packs, 8 specialized agents, and 12 AGY workflow skills | `scripts/tdq_domains.py:45-57` | `high` |
| 4 | `cdd7d2f28d87` | `s1` | Backend agent permissions grant special authority only to role ceo (canCreateAgents, lowTrust checks) | `C:/Users/admin/Documents/paperclip/server/src/lib/agent-permissions.ts:76-117` | `high` |
| 5 | `ed353fed71fe` | `s1` | Backend authorization grants tasks:manage_active_checkouts specifically to ceo | `C:/Users/admin/Documents/paperclip/server/src/services/authorization.ts:2774` | `high` |
| 6 | `f14a4209c1be` | `s1` | Optional finance skill in Paperclip is a single ramp integration skill; optional research has 0 SKILL.md | `C:/Users/admin/Documents/paperclip/packages/skills-catalog/catalog/optional/finance/ramp/SKILL.md:1-10` | `high` |
| 7 | `510423570740` | `s2` | _read_pack_file only validates non-empty domain_id and accepts missing/typo optional fields without schema rejection | `scripts/tdq_domains.py:87-102` | `high` |
| 8 | `636440f3cdb0` | `s2` | load_domain_packs dynamically loads defaults and merges project overrides from docs/tdq/domains/ without editing Python | `scripts/tdq_domains.py:127-135` | `high` |
| 9 | `6ba82cbc3b7b` | `s2` | Rust domain_requires_code_escalation also merges docs/tdq/domains/*.json at runtime for project custom packs | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:673-707` | `high` |
| 10 | `d0b1be3cafc8` | `s2` | skill_router applies DOMAIN_BOOST=1.25 and PREFERRED_FLOOR_SCORE=0.05 only to skills indexed in skill-index.json | `scripts/skill_router.py:45-47` | `high` |
| 11 | `e12e85e78846` | `s2` | Rust dispatcher embeds the 4 default packs via include_str! requiring recompile if scripts/defaults/domains changes | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:300-303` | `high` |
| 12 | `ee92d60e9191` | `s2` | _select_best_pack falls back to code-build on ambiguous ties when multiple packs share top keyword score | `scripts/tdq_domains.py:224-242` | `high` |
| 13 | `11ce368fc9fc` | `s3` | Marketplace design tools exist: Figma, Canva, Mobbin plugins with MCP servers | `scripts/mcp_policy.py:30-31` | `high` |
| 14 | `43dfb250b724` | `s3` | Marketplace security/devops tools exist: Orca Security, SonarQube, Cloudflare, Harness, Postman | `scripts/mcp_policy.py:30-31` | `high` |
| 15 | `53be422cc673` | `s3` | mcp_policy defaults to balanced mode with only 7 trusted built-in servers and blocks write_prefixes on untrusted servers | `scripts/mcp_policy.py:49-100` | `high` |
| 16 | `58befd16dd54` | `s3` | tdq_paperclip_bridge is a one-way stdlib CLI disabled by default (status, pull, push-report) connecting Paperclip issues to TDQ | `scripts/tdq_paperclip_bridge.py:1-76` | `high` |
| 17 | `67d8a4177bf4` | `s3` | Marketplace finance/PM tools exist: Stripe, Clerk, Linear, Atlassian Teamwork Graph CLI; no full ERP/accounting plugin | `scripts/mcp_policy.py:30-31` | `high` |
| 18 | `d087ae055a69` | `s3` | Marketplace marketing/CRM tools exist: Adspirer Marketing Analytics (read-only), Semrush, Zoho CRM, Bigin | `scripts/mcp_policy.py:30-31` | `high` |

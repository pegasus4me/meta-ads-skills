# Meta ads skills for Claude

Free Claude skills for people who run Meta ads for DTC brands. By [Narrativee](https://narrativee.com).

| Skill | What it does |
|---|---|
| [winners](winners/) | Name a competitor → every active ad scored on longevity, Meta's delivery rank, scale and relaunches → the angles behind their winners and 3 tests to steal. [Example report](winners/examples/open-farm-us-2026-12-03.md) |

## Install

Copy a skill folder into `~/.claude/skills/` (Claude Code) or upload it as a skill in Claude.ai, then ask:

> what's winning for Open Farm on Meta?

Data comes from the Meta Ad Library via [treg](https://treg.to) (no key needed) or your own
[ScrapeCreators](https://scrapecreators.com) key (`SCRAPECREATORS_API_KEY`, 100 free credits). A full run costs about $0.02.
Scripts are Python 3 standard library only.

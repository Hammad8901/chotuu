# Chotuu (چھوٹو): a private AI assistant that runs on your own PC

Chotuu handles everyday questions, small problems and basic tasks **on your own computer**: when there is no internet,
when you would rather not spend paid cloud tokens, and when the topic is too sensitive to send anywhere.

- Chat with two local brains (smart and fast), with memory
- Make and edit pictures on your GPU; edits stay on the part you name
- Files, code search, web search with sources
- A "Butler" agent for browser, file and git tasks, with permissions
- Scheduled automations written in plain words
- Add new models from a link, without code
- Incognito chats that are never saved
- Use it from your phone on your home Wi-Fi

> **Being published in stages.** The code is going up in daily portions (10 in total, started 4 December 2026), so the
> repository is incomplete until the last one lands.

## Requirements at a glance
Tested on **Windows 10, NVIDIA RTX 5070 (12 GB), 32 GB RAM**, with about 130 GB of disk for the full set of models.
Smaller and larger setups: see [hardware tiers](docs/GUIDE.md#4-hardware-minimum-to-best).

## Get started
1. Read the **[complete guide](docs/GUIDE.md)**: installation, model downloads, every feature, security.
2. Install to `F:\local_ai_system`.
3. **Set a password before first use**, then run `Chotuu.bat` and open <http://localhost:3000>.

> Do not expose Chotuu to the internet. It includes an agent that can run commands on your PC.

## Privacy
Your chats, memory, passwords and settings live in `data/`, which git ignores. Nothing personal is part of this repository.

## Licence
No licence file is included yet, so all rights are reserved by the author. Models keep their own licences.

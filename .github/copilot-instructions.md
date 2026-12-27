# Instructions for GitHub Copilot

This repository's instructions live in `AGENTS.md` at the repository root. Read it first: it holds the rules that apply to every task and an index of the guidance files under `guidance/`. Then read only the guidance file the index names for your task.

The rules most often broken, in short:

- Mesh Read/Write off on an avatar mesh makes the avatar Very Poor and blocks upload. Never default it off.
- An avatar's animations live on the VRChat avatar descriptor's playable layers, not on the Animator component.
- Check VRChat numbers against the SDK's own data and the official pages, and say where each number came from.
- No em-dashes, en-dashes or curly quotes, and no jargon in anything a user reads.
- A bug gets fixed, never hidden behind a toggle.

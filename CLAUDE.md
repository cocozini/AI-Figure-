# CLAUDE.md

Guidance for AI assistants (and humans) working in this repository.

## Current status

> **This repository is currently empty** — no source code, build files, or
> commits exist yet as of the initial version of this document. The sections
> below capture what is already known (repository identity and git workflow)
> and provide a scaffold to fill in as the codebase takes shape.
>
> **When you add code, update this file** so it accurately describes the real
> structure, tooling, and conventions. Delete this status block once the
> project has meaningful content.

## Repository

- **Name:** `AI-Figure-`
- **Remote:** `cocozini/AI-Figure-` on GitHub
- **Default branch:** _not yet established_ (no commits pushed yet)

The name suggests an AI-related project (possibly figure/image generation or a
"figure it out" AI tool). Confirm the actual purpose and record it here once the
first code lands.

## Git & branch workflow

- Do development work on a dedicated feature branch, not directly on the
  default branch.
- Use descriptive, imperative commit messages (e.g. "Add image upload endpoint").
- Push with `git push -u origin <branch-name>`.
- Open a pull request only when explicitly requested.

## Project structure

```
scripts/
  setup-video-use.sh   # installs browser-use/video-use as a Claude Code skill
```

## Development workflow

- **Set up video-use (video editing skill):** `bash scripts/setup-video-use.sh`
  - Clones https://github.com/browser-use/video-use to `~/Developer/video-use`,
    installs its Python deps (uv or pip), installs `ffmpeg`, and symlinks the
    repo into `~/.claude/skills/video-use` so Claude Code discovers the skill.
  - Transcription needs an ElevenLabs API key in
    `~/Developer/video-use/.env` (`ELEVENLABS_API_KEY=...`). Never commit it.
  - The script is idempotent; re-run it after a fresh container start.

## Conventions

_To be documented._ Capture language/framework choices, code style, naming
patterns, directory conventions, and anything an assistant should follow to make
changes that match the rest of the codebase.

## Notes for AI assistants

- This file is the source of truth for how to work here — keep it in sync with
  the code as the project evolves.
- If something in this file contradicts what you observe in the repository,
  trust the repository and update this file.

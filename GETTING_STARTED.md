# Getting started with Kotobase

This is a guide for *using* Kotobase, not building it. No code editor, no
IDE, no dev environment — just Docker and a terminal. If you're looking to
work on the code itself, see `docs/DEVCONTAINER.md` instead.

## What this actually is

Kotobase tracks what Japanese you know — kanji, vocabulary, grammar,
business register — as a graph, and only shows you something new once
you're actually ready for it (the right kanji before the words that use
it, the right vocabulary before the grammar patterns that assume it, and
so on). It schedules your reviews so things come back right before you'd
forget them. That's the whole idea.

There are two ways to use it, and they do different jobs:

- **The web app** — your daily review loop. Fast, no typing paragraphs,
  just working through cards.
- **A chat with Claude (or ChatGPT)** — tutoring, conversation practice,
  and lesson planning, grounded in what's actually in your graph. This
  goes through something called MCP, set up once, described below.

## Before you start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/)
installed and running. That's it.

## Get it running

Open a terminal, `cd` into this repo, and run:

```sh
docker compose -f docker-compose.prod.yml up --build -d
```

First run takes a few minutes — it's building the app and loading your
starting knowledge graph (kanji, vocabulary, grammar, business content,
all pre-seeded). When it's done, open:

```
http://localhost:8000
```

That's the whole setup. To stop it: `docker compose -f docker-compose.prod.yml down`
(your progress is saved — it picks up where you left off next time you
run `up`).

## Your first five minutes

You'll land on a home page with two numbers: **Due now** and **Unlockable**.

- **Due now** is empty on day one — nothing's been reviewed yet, so
  nothing's scheduled to come back.
- Click **Introduce new cards**. This pulls in a few things you're ready
  to learn (starting with the very first, simplest kanji) and shows them
  to you one at a time. Look, try to remember it, rate yourself honestly.
- Come back later (or the next day) and there will be things in **Due
  now** — this time you'll be asked to *type* the answer instead of
  self-rating, since that's a more honest test than "yeah, I knew that."
  This is the core loop, every day: review what's due, introduce a few
  new things if there's nothing due yet.

Everything else on the home page — Browse frontier, Immersion, Role-play,
Advisor — is optional and explained below. You don't need any of it to
start.

## Connect a tutor (optional, but this is most of what makes it good)

Role-play, conversation practice, and lesson planning are meant to happen
through a real chat with Claude or ChatGPT — not the small web-app pages
of the same name. This matters for a concrete reason: talking to Claude
this way runs through your existing subscription. The **Role-play** and
**Advisor** pages in the web app, by contrast, call the Anthropic API
directly and will bill you per token if you set `ANTHROPIC_API_KEY` —
there's no reason to do that when the subscription path exists. If you
haven't set that variable, those two pages just show a stub message
instead of failing confusingly, so nothing breaks if you skip this whole
section.

To connect Claude Desktop:

1. Open Claude Desktop → **Settings → Developer → Edit Config**.
2. Copy the JSON from `mcp_server/claude_desktop_config.example.txt` in
   this repo into that config file, adjusting the `cwd` path to wherever
   you cloned the repo.
3. Restart Claude Desktop.
4. Start a new conversation. You should see Kotabase's tools available
   (ask Claude "what tools do you have for Kotabase?" to confirm).

From there, just talk normally: *"quiz me on my weak cards,"* *"let's do
a role-play about ordering at a restaurant,"* *"what should I focus on
next?"* Claude reads and writes your actual graph through these tools —
it's not guessing, and your review sessions in the web app and your
conversations with Claude both count against the same progress.

## What the jargon on screen means

- **Frontier** — things you're ready to learn but haven't started yet
  (everything required to understand them is already known).
- **Due** — things you've already learned that are scheduled to come back
  for review right about now, before you'd naturally forget them.
- **Locked** — things you're not ready for yet; some prerequisite isn't
  learned.
- **Unlockable** — same as frontier: ready, just not started.
- **Mastered / Learning** — how solid something is in your memory.
  Learning means recent and fragile; Mastered means it's held up over
  a long stretch of reviews.

## If something goes wrong

- **Nothing loads at `localhost:8000`** — give it another minute on first
  run (it's still building), then check `docker compose -f docker-compose.prod.yml logs -f app`.
- **Port 8000 is already in use** — set `KOTOBASE_HTTP_PORT` to something
  else in a `.env` file (copy `.env.example` first) and use that port instead.
- **Claude doesn't show any Kotobase tools** — double check the `cwd` path
  in your Desktop config actually points at this repo, and that you fully
  restarted Claude Desktop (not just closed the window).
- **A typed review answer keeps getting marked wrong when you're sure it's
  right** — this happens; the answer-checking is strict and doesn't yet
  know every acceptable variant spelling. Not a sign anything's broken.

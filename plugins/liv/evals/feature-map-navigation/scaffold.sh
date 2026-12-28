#!/bin/bash
# Builds a small full-stack app whose codebase-overview and features.md follow
# the setup templates, in the eval's working directory.
set -euo pipefail

mkdir -p .claude/skills/codebase-overview web/src/{api,components,hooks,pages} api/{models,routes}

cat >.claude/skills/codebase-overview/SKILL.md <<'EOF'
---
name: codebase-overview
description: >
  Maps huddle: which file holds what, plus architecture and data flows. Covers
  the React web client, the channel and message API and their models. Use when
  the file to open isn't already known: planning a feature, tracing a bug,
  onboarding to a module, or finding where something lives. Its Feature Map
  takes a feature named in an issue, feedback or a screenshot to its files and
  to how a user reaches it. Read it instead of a first Glob or Grep.
---

# Huddle: Codebase Overview

Huddle is a team chat app: a React web client over a small Python API that
stores channels and messages.

## Using this overview

- Find the file in the File Index and open it directly, without a search to
  confirm. Search only for what the index doesn't name, such as call sites.
- When a task names a feature rather than a file (an issue, feedback, a
  screenshot), find it in [features.md](features.md) by that name and open the
  files it lists.
- If an entry disagrees with the code, the code is right: fix the entry.

## File Index

### `web/src/`

- `web/src/App.tsx` — routes and the page layout; `App`
- `web/src/api/client.ts` — fetch wrapper for the API; `api`
- `web/src/components/NavRail.tsx` — collapsible navigation rail; `NavRail`
- `web/src/components/ChannelRow.tsx` — one row with an unread badge; `ChannelRow`
- `web/src/hooks/useChannelTree.ts` — groups channels into sections; `useChannelTree`
- `web/src/pages/ChannelPage.tsx` — message thread and composer; `ChannelPage`
- `web/src/pages/SettingsPage.tsx` — profile and notification settings; `SettingsPage`

### `api/`

- `api/routes/channels.py` — `GET /channels`; `list_channels`
- `api/routes/messages.py` — `GET` and `POST /channels/{id}/messages`
- `api/models/channel.py` — `Channel`
- `api/models/message.py` — `Message`

### Project files

- `package.json` — web client dependencies
- `pyproject.toml` — API dependencies

## Architecture

```
web/src/pages → hooks → api/client.ts → api/routes → api/models
```

## Flows and Concepts

### Opening a channel

1. `web/src/App.tsx`: `/c/:id` renders `ChannelPage`
2. `web/src/pages/ChannelPage.tsx`: loads messages through `api`
3. `api/routes/messages.py`: reads `Message` rows for the channel
EOF

cat >.claude/skills/codebase-overview/features.md <<'EOF'
# Huddle: Feature Map

Each user-facing feature, under the name users and issues give it, with how to
reach it in the running app and the files that implement it. Find the feature a
task names, then open its files directly. If an entry disagrees with the code,
the code is right: fix the entry.

## Feature Map

### Channels

Lists the user's channels by section, with unread counts, and opens one. Also
called: left sidebar, channel list, nav rail, `NavRail`.

- Reach: always visible on the left of every page once signed in
- Keys: `Ctrl+K` — jump to a channel; `Alt+↑` / `Alt+↓` — previous / next channel
- Drive: `[data-testid="nav-rail"]`, each row `role=link` named after its channel
- Sub-features: sections, unread badges, collapse
- `web/src/components/NavRail.tsx` — the rail and its collapse toggle; sections
- `web/src/components/ChannelRow.tsx` — one channel row; unread badges
- `web/src/hooks/useChannelTree.ts` — builds the sections from the channel list; sections
- `api/routes/channels.py` — the channel list the rail loads
- `api/models/channel.py` — channel fields and unread count

### Message thread

Shows a channel's messages and sends new ones. Also called: chat, thread,
conversation.

- Reach: click a channel in Channels; route `/c/:id`
- Keys: `Enter` — send; `Shift+Enter` — new line
- Drive: `[data-testid="composer"]`, `role=log` named "Messages"
- Sub-features: history, composer
- `web/src/pages/ChannelPage.tsx` — thread and composer; history, composer
- `api/routes/messages.py` — reads and posts messages
- `api/models/message.py` — message fields

### Settings

Edits the user's profile and notifications. Also called: preferences, profile.

- Reach: avatar menu at the bottom of Channels → Settings; route `/settings`
- Drive: `role=heading` named "Settings"
- `web/src/pages/SettingsPage.tsx` — profile and notification forms
EOF

cat >package.json <<'EOF'
{ "name": "huddle-web", "private": true, "dependencies": { "react": "^18.3.1", "react-router-dom": "^6.26.0" } }
EOF

cat >pyproject.toml <<'EOF'
[project]
name = "huddle-api"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["fastapi"]
EOF

cat >web/src/App.tsx <<'EOF'
import { Route, Routes } from "react-router-dom";
import { NavRail } from "./components/NavRail";
import { ChannelPage } from "./pages/ChannelPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  return (
    <div className="layout">
      <NavRail />
      <Routes>
        <Route path="/c/:id" element={<ChannelPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Routes>
    </div>
  );
}
EOF

cat >web/src/api/client.ts <<'EOF'
export const api = (path: string, init?: RequestInit) => fetch(`/api${path}`, init).then((r) => r.json());
EOF

cat >web/src/components/NavRail.tsx <<'EOF'
import { useState } from "react";
import { ChannelRow } from "./ChannelRow";
import { useChannelTree } from "../hooks/useChannelTree";

export function NavRail() {
  const [collapsed, setCollapsed] = useState(false);
  const sections = useChannelTree();
  return (
    <nav data-testid="nav-rail" className={collapsed ? "rail collapsed" : "rail"}>
      <button onClick={() => setCollapsed(!collapsed)}>Collapse</button>
      {sections.map((s) => (
        <section key={s.name}>
          <h2>{s.name}</h2>
          {s.channels.map((c) => <ChannelRow key={c.id} channel={c} />)}
        </section>
      ))}
    </nav>
  );
}
EOF

cat >web/src/components/ChannelRow.tsx <<'EOF'
import { Link } from "react-router-dom";

export function ChannelRow({ channel }: { channel: { id: string; name: string; unread: number } }) {
  return (
    <Link to={`/c/${channel.id}`}>
      {channel.name} {channel.unread > 0 && <span className="badge">{channel.unread}</span>}
    </Link>
  );
}
EOF

cat >web/src/hooks/useChannelTree.ts <<'EOF'
import { useEffect, useState } from "react";
import { api } from "../api/client";

type Channel = { id: string; name: string; section: string; unread: number };

export function useChannelTree() {
  const [channels, setChannels] = useState<Channel[]>([]);
  useEffect(() => { api("/channels").then(setChannels); }, []);
  const names = [...new Set(channels.map((c) => c.section))];
  return names.map((name) => ({ name, channels: channels.filter((c) => c.section === name) }));
}
EOF

cat >web/src/pages/ChannelPage.tsx <<'EOF'
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../api/client";

export function ChannelPage() {
  const { id } = useParams();
  const [messages, setMessages] = useState<{ id: string; text: string }[]>([]);
  useEffect(() => { api(`/channels/${id}/messages`).then(setMessages); }, [id]);
  return (
    <main>
      <div role="log" aria-label="Messages">{messages.map((m) => <p key={m.id}>{m.text}</p>)}</div>
      <textarea data-testid="composer" />
    </main>
  );
}
EOF

cat >web/src/pages/SettingsPage.tsx <<'EOF'
export function SettingsPage() {
  return <h1>Settings</h1>;
}
EOF

cat >api/routes/channels.py <<'EOF'
from api.models.channel import Channel


def list_channels(user_id: str) -> list[Channel]:
    return Channel.for_user(user_id)
EOF

cat >api/routes/messages.py <<'EOF'
from api.models.message import Message


def list_messages(channel_id: str) -> list[Message]:
    return Message.in_channel(channel_id)


def post_message(channel_id: str, text: str) -> Message:
    return Message.create(channel_id, text)
EOF

cat >api/models/channel.py <<'EOF'
from dataclasses import dataclass


@dataclass
class Channel:
    id: str
    name: str
    section: str
    unread: int

    @classmethod
    def for_user(cls, user_id: str) -> list["Channel"]:
        return []
EOF

cat >api/models/message.py <<'EOF'
from dataclasses import dataclass


@dataclass
class Message:
    id: str
    channel_id: str
    text: str

    @classmethod
    def in_channel(cls, channel_id: str) -> list["Message"]:
        return []

    @classmethod
    def create(cls, channel_id: str, text: str) -> "Message":
        return cls("new", channel_id, text)
EOF

---
name: how
description: >
  Explains how part of this codebase works, from one subagent that reads the
  code without editing it: architecture, runtime flow and a mental model a
  newcomer can work from.
  TRIGGER when: the user asks how something in this codebase works or to
  explain or walk through it ("how does X work", "explain how X works"), what
  something in it is, does or means ("what is X", "what does X do", "what
  does X mean here"), or where something should live ("where should this
  live", "which package owns this", "is this the right layer").
  DO NOT TRIGGER when: the question is general knowledge rather than about
  this codebase, or the user asks you to change, fix or review code rather
  than to explain it.
metadata:
  version: "2.0.0"
---

# How

Explore the codebase to answer "how does X work?" questions.

If the scope is ambiguous, state your interpretation and explore. The user can redirect.

## 1. Explain

Spawn one `general-purpose` subagent that explores and explains in one pass. Give it the user's question and this brief:

> You are writing an architectural explanation for a senior engineer. Explore the codebase and write an explanation that a senior engineer unfamiliar with this area could read and walk away with a solid mental model. They should understand the architecture well enough to start working in it confidently. You have read-only access to the codebase: do not edit, create or delete any file. Start by reading `.claude/skills/codebase-overview/SKILL.md`; if it exists, its File Index names every file in the repo, so open files from it and trust it: don't glob or list the tree, even to check nothing was missed. Glob only inside a directory it lists as a whole, and grep only for what it doesn't name, such as a call site or a symbol inside a file.

## 2. Present

Present the subagent's output. Light edits for clarity or context from the conversation are fine. Do not substantially rewrite it.

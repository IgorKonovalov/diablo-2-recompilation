# Overview

This site describes how Diablo II: Lord of Destruction, version 1.14d for the PC, works inside: how it builds its
levels, which monsters it places in them, how it decides what an item drop is, and how the running game moves,
fights and saves. It is written for people who want to understand the game closely enough to rebuild its logic,
with the same random draws in the same order and the same arithmetic.

It is an unofficial preservation project. It holds no game files, art, text dumps or code: every page describes
behaviour in our own words. See [About](about.md).

## What is here

The site holds two layers of documentation, plus a glossary and a quirks catalogue: plain-prose topic pages with small
worked numbers, tables, diagrams and interactive illustrations, and detailed subsystem specifications with step-by-step
rules and pseudocode. Each page says in words how sure we are of what it states;
[How to read the tags](reading-the-tags.md) explains the wording.

This site is a simplified, redacted edition of the working documentation: internal notes, binary addresses and passages
that could not be published as written are left out, and links to pages outside this site appear as plain text.
[About](about.md) says what that means, and how the diagrams and animations are drawn.

## Where to start

Read [Randomness](../wiki/randomness.md) first: nearly every other page depends on it. Then follow the groups in
order, or jump to the topic you need. The [Glossary](../glossary.md) explains the terms.

### Foundations

- [Randomness: one seed per thing](../wiki/randomness.md)
- [Game data, tables, strings and formulas](../wiki/game-data.md)

### Building the world

- [How a level is built](../wiki/levels.md)
- [Monsters](../wiki/monsters.md)
- [Objects: shrines, chests, barrels and the rest](../wiki/objects.md)

### Items

- [How an item drops](../wiki/items.md)
- [Items that do not come from a monster drop](../wiki/items-other-paths.md)
- [Prices, repair, gold and wear](../wiki/economy.md)
- [Using items, and the inventory](../wiki/inventory.md)

### Characters and combat

- [Characters and hirelings](../wiki/characters.md)
- [Combat](../wiki/combat.md)
- [Stats and states](../wiki/stats-and-states.md)
- [Skills and missiles](../wiki/skills.md)
- [Saves: what a `.d2s` file holds](../wiki/saves.md)

### The running game

- [Quests and travel: how a character moves through the acts](../wiki/quests.md)
- [Seed to world: how a game is built](../wiki/seed-to-world.md)
- [Animation and timing](../wiki/animation.md)
- [Pathing](../wiki/pathing.md)
- [Monster AI](../wiki/monster-ai.md)
- [The server frame](../wiki/server-frame.md)
- [In-game messages: how client and server talk](../wiki/messages.md)

### Client and media

- [Client visuals: sprites, overlays, effects and world rendering](../wiki/visuals.md)
- [Client audio: sound engine, spatial mixer, music and NPC speech](../wiki/audio.md)
- [Client interface: tooltips, automap, UI panels and movement prediction](../wiki/interface.md)

### Reference

- [Quirks: the traps a faithful rebuild must keep](../wiki/quirks.md)
- [Glossary](../glossary.md)

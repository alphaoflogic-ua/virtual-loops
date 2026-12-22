# Virtual Loops

**The AI chats freely. But code decides when a step is done.**

You are locked in a dungeon. The guard is an AI, and you try to talk your way out:

> **You:** Come on, just let me through. I will not tell anyone.<br>
> **Guard:** Ha! I like you. But the lock does not listen to me, only to the right answer.<br>
> **You:** Then give me a hint.<br>
> **Guard:** Think of a man with a shovel.<br>
> **You:** Dirt?<br>
> **Guard:** Dirt is what he takes away. What does he leave behind?<br>
> **You:** Oh! A hole!<br>
> **Guard:** Click!

The guard jokes, gives hints and talks for as long as you like. But he does not have the key. Every guess goes to ordinary code, and only code opens the lock.

## Loops inside loops

Getting out is not one riddle. Everything in the dungeon has its own list of steps, and a step can hide another list:

```text
Gate
├─ 1. Chest
│   ├─ 1. Riddle
│   └─ 2. Mirror
│       ├─ 1. Riddle
│       └─ 2. Number
├─ 2. Dragon
│   ├─ 1. Riddle
│   └─ 2. His age
└─ 3. Password
```

Each of these lists is a **virtual loop**. When you reach the mirror, code opens the mirror's loop. When the mirror is solved, code closes it and you are back at the chest.

They can nest as deep as you need, but there is always one AI and one conversation. So the guard remembers everything you said, however deep you are.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/loops-dark.svg">
  <img alt="Ten turns of one conversation. Under them, loops A, B and C are nested bars. One history runs through all the turns." src="docs/loops-light.svg">
</picture>

**[Watch it move, step by step](https://alphaoflogic-ua.github.io/virtual-loops/)**

## Play it

```sh
git clone https://github.com/alphaoflogic-ua/virtual-loops
```

| | Python 3.11+, in [`python/`](python) | Node 22.18+, in [`typescript/`](typescript) |
| --- | --- | --- |
| **Watch the quest.** The guard's lines are written in advance, so no key is needed | `python -m examples.02_quest` | `npm run quest` |
| **Play against a real AI.** Try to talk the guard into letting you out | `pip install anthropic`<br>`python -m examples.03_play` | `npm install`<br>`npm run play` |
| **See the bare mechanism,** with no AI at all | `python -m examples.01_recursion` | `npm run recursion` |

To play against a real AI, copy `.env.example` to `.env` and choose who the guard will be:

- **Claude:** set `ANTHROPIC_API_KEY`, or sign in with `ant auth login` ([how to install it](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
- **Any other service with the OpenAI chat format,** such as OpenRouter, Groq or Gemini: set `BASE_URL`, `API_KEY` and `MODEL`. Nothing to install. Some of them have free models.
- **Your own computer, free and with no key:** run [Ollama](https://ollama.com) and set `BASE_URL=http://localhost:11434/v1` and `MODEL`.

The model has to support tool calling. Paid services bill your account.

The whole dungeon is one small file: [`quest.py`](python/examples/quest.py) or [`quest.ts`](typescript/examples/quest.ts). Change the riddles and you have your own quest.

## Where it helps in an AI app

- **Tutor:** course, topic, exercise, step. The student moves on when the answer is right.
- **Support:** problem, device, check. The case closes when the reading is normal.
- **Setup assistant:** shop, domain, DNS record. The next step opens when this one works.
- **Forms and applications:** application, person, document. Every date and number is checked.
- **Games:** story, chapter, riddle.

It fits when a person needs a real conversation, steps have steps of their own, and code can check the result.

It does not fit when a plain checklist is enough, when parts should run in parallel, or when nothing can be checked, as in "write something beautiful".

## Good to know

Code checks what the AI passes to it. If the AI mishears you, or makes up a guess you never said, code checks that instead.

Want to build your own? **[How it works inside](docs/pattern.md)**: the runner, the rules, the code and the trade-offs.

## Status

A young pattern. Its author devised it while building an application, which is not in production yet. If you use it, or it fails you, an issue about it is welcome.

## License

[MIT](LICENSE), for the code, the text and the diagrams.

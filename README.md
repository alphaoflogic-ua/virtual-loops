# Virtual Loops

**A design pattern: any number of nested LLM loops that run on one real loop.** Inside a loop the model is free and takes as many turns as it needs. Only code opens a loop, and only code closes it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/loops-dark.svg">
  <img alt="Ten turns of one real loop. Under them, virtual loops A, B and C are nested bars. One history runs through all the turns." src="docs/loops-light.svg">
</picture>

**[Step through it in the interactive demo](https://alphaoflogic-ua.github.io/virtual-loops/)**, or read the core, which has no dependencies: the runner ([TypeScript](typescript/src/loops.ts), [Python](python/virtual_loops/loops.py)) and the real loop ([TypeScript](typescript/src/turn.ts), [Python](python/virtual_loops/turn.py)).

A *turn* is one message from the person and everything the model does to answer it. The *real loop* is the ordinary agent loop that runs those turns. A *virtual loop* is a part of the process with its own rules and steps, which the real loop is working through right now.

## Problem

You want a model to lead a person through a process: an incident runbook, an onboarding, a diagnosis. Steps have steps of their own, and how deep they go depends on the data.

- **One big prompt** keeps the conversation natural, but the model decides where it is and when it is done. It skips steps and believes "it's fine now".
- **A state machine** never skips a step, but it turns the model into a form. The person asks "how do I check that?" and there is no state for it.
- **A subagent per level** gives each level its own context. The person ends up talking to several agents, and what was said above is lost below.

## Solution

Keep one real loop and one history. Describe the nesting as data, and let one runner walk it from the root on every message. This is the idea as pseudocode; the real one is `advance` in the runner:

```js
function next(loop) {
  for (const step of loop.steps) {
    if (step.value !== null) continue
    if (step.by === 'user') return step   // stay: the model works here, freely
    step.loop ??= open(step)              // down: another loop does this step
    const found = next(step.loop)
    if (found) return found
    step.value = result(step.loop)        // up: its result closes the step
  }
  return null
}
```

A virtual loop is a full loop for the model: it explains, asks again, calls tools, for one turn or fifty. To the machine it is only frozen steps in the state and a label such as `A › B › C` on each turn.

Five rules hold it together:

1. **The model reports, code decides.** The model passes on the value a person gave. A check in code closes the step or refuses.
2. **The position is computed, never stored.** Walking from the root finds it, so a saved session resumes by itself.
3. **Steps are frozen when a loop opens.** The list of steps of a process under way does not change under the person's feet.
4. **A loop's result closes the step that opened it.** Loops know nothing else about each other; the model, with one history, remembers it all.
5. **History is only appended to.** New rules arrive as a new message, so the cached prefix of the prompt stays valid.

## Try it

The same core and the same three examples, in two languages:

| | [`typescript/`](typescript) (Node 22.18+) | [`python/`](python) (Python 3.11+) |
| --- | --- | --- |
| 1. The runner alone: down, stay, up | `npm run recursion` | `python -m examples.01_recursion` |
| 2. An incident runbook with a scripted model | `npm run free-inside` | `python -m examples.02_free_inside` |
| 3. The same runbook with Claude, and you as the engineer | `npm install`, then `npm run claude` | `pip install anthropic`, then `python -m examples.03_claude` |
| Tests | `npm test` | `python -m unittest` |

```sh
git clone https://github.com/alphaoflogic-ua/virtual-loops
cd virtual-loops/python   # or virtual-loops/typescript
```

The first two examples need no key and nothing installed. CI checks that both languages print exactly the same.

In the second one, checkout is failing. Checkout needs payments, and payments needs the database, so the runner goes down to the database first. The open step there is `payments/database/reading`: its path from the root. Each service is healthy when its reading is below a limit.

Watch the turns that close nothing. The bars show the depth:

```text
  │   │   │ user   How do I see that?
  │   │   │ model  Run `df -h` on the database host and read the Use% column of the data volume.

  │   │   │ user   97%. Is that bad?
  │   │   │ report payments/database/reading = 97
  │   │   │ code   Not accepted. 97 is not below 85. Fix it and read it again.
  │   │   │ model  Yes, it is nearly full. Old write-ahead logs are the usual cause. Shall we look there?

  │   │   │ user   I think it is fine now, let us move on.
  │   │   │ model  Let us make sure first: what does `df -h` say now?

  │   │   │ user   It says 61.
  │   │   │ report payments/database/reading = 61
  │   │   │ code   Accepted.
  │   │ model  The database is healthy. What is the p95 latency of payments?
```

That runbook ([TypeScript](typescript/examples/runbook.ts), [Python](python/examples/runbook.py)) is a single loop that opens itself for each dependency, as deep as the services go.

The third example is billed to your Anthropic account. It uses `claude-opus-5-6` unless you set `MODEL`. Sign in with `ant auth login` ([CLI quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)) or set `ANTHROPIC_API_KEY`. For another provider, write one function of type `Model`, as in [`claude.ts`](typescript/examples/claude.ts) or [`claude.py`](python/examples/claude.py).

## In code

In Python; the TypeScript version is folded below.

```python
from virtual_loops import LoopDefinition, Loops


def below(value, limit):
    return None if value.isdigit() and int(value) < limit else f'"{value}" is not below {limit}.'


loops = Loops(
    checks={"below": below},
    loops={
        "deploy": LoopDefinition(
            rules="Help the engineer ship safely.",
            steps=lambda _: [
                {"id": "disk", "goal": "there is room on the disk", "opens": "disk", "input": None},
                {"id": "errors", "goal": "errors per minute, below 5", "check": {"use": "below", "expected": 5}},
            ],
        ),
        "disk": LoopDefinition(
            rules="Explain how to read disk usage and how to free space.",
            steps=lambda _: [
                {"id": "used", "goal": "percent used, below 85", "check": {"use": "below", "expected": 85}},
            ],
        ),
    },
)

now = loops.start("deploy")
print(now.position.trail, now.position.step)  # ['deploy', 'disk'] disk/used
now = loops.report(now.state, "disk/used", "61")
print(now.position.trail, now.position.step)  # ['deploy'] errors
```

To put a model in the loop, hand a session to `run_turn`. It gives the model one extra tool, `report`:

```python
session = Session(loops.start("deploy").state)
turn = run_turn(loops, model, session, "How do I check the disk?")
print(turn.reply, turn.done)
```

<details>
<summary>TypeScript</summary>

```ts
import { defineLoops } from './src/index.ts';

const loops = defineLoops({
  checks: {
    below: (value, limit) =>
      (value.trim() !== '' && Number(value) < Number(limit)) || `"${value}" is not below ${limit}.`,
  },
  loops: {
    deploy: {
      rules: 'Help the engineer ship safely.',
      steps: () => [
        { id: 'disk', goal: 'there is room on the disk', opens: 'disk', input: null },
        { id: 'errors', goal: 'errors per minute, below 5', check: { use: 'below', with: 5 } },
      ],
    },
    disk: {
      rules: 'Explain how to read disk usage and how to free space.',
      steps: () => [{ id: 'used', goal: 'percent used, below 85', check: { use: 'below', with: 85 } }],
    },
  },
});

let now = loops.start('deploy');
console.log(now.position?.trail, now.position?.step); // [ 'deploy', 'disk' ] disk/used
now = loops.report(now.state, 'disk/used', '61');
console.log(now.position?.trail, now.position?.step); // [ 'deploy' ] errors
```

```js
const session = { state: loops.start('deploy').state, history: [] };

const { reply, done } = await runTurn({ loops, model, session, text: 'How do I check the disk?' });
```

</details>

The state is plain JSON. Store the session, which is the state and the history, between messages.

This is a reference implementation to read and copy, not a published package.

## When to use it

- Steps contain steps, and the depth comes from the data.
- One person talks to one voice from beginning to end.
- Code can check whether a step is done.

**When not to:**

- The steps are flat. A checklist in the state is enough.
- The parts can run in parallel or need separate contexts. Use subagents.
- "Done" is a matter of taste. Without a check in code, the boundary is only the model's opinion again.

## Trade-offs

| You get | You pay |
| --- | --- |
| Depth adds no agents and no handoffs | Loops run one at a time |
| Inner loops remember everything said above | The shared history grows until you hit the context limit |
| No step closes without a value that passes its check | A value the model misheard or made up is checked like any other |
| The process resumes from saved JSON | You write the steps and the checks |

Recursion has no limit in the pattern. This implementation stops at 100 levels, to catch a loop that opens itself for ever.

## How it differs

| | Agents that nest their own work | Dialogue state machines | Virtual Loops |
| --- | --- | --- | --- |
| Who opens and closes a level | Mostly the model | Code | Code |
| Inside a level | The model is free | Scripted | The model is free |
| When a level is done | Usually the model says so | A transition fires | A check in code passes |
| Where we are | In the model's context | A stored state or stack | Computed from the data |

## Status

A young pattern. Its author devised it while building an application, which is not in production yet. If you use it, or it fails you, an issue about it is welcome.

## License

[MIT](LICENSE), for the code, the text and the diagrams.

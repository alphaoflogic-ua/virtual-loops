# How Virtual Loops works

The [README](../README.md) explains the idea in plain words. This page is for those who want to build it.

- **Turn:** one message from the person and everything the model does to answer it.
- **Real loop:** the ordinary agent loop that runs those turns.
- **Virtual loop:** a part of the process with its own rules and steps, which the real loop is working through right now.

## Problem

You want a model to lead a person through a process: an onboarding, a diagnosis, a quest. Steps have steps of their own, and how deep they go depends on the data.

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

The core has no dependencies. The runner: [TypeScript](../typescript/src/loops.ts), [Python](../python/virtual_loops/loops.py). The real loop: [TypeScript](../typescript/src/turn.ts), [Python](../python/virtual_loops/turn.py).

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

## Before you use it for real

- **Keep the session on your server.** The state holds the expected answers, and the core trusts it. Never send it to the browser or take it back from there.
- **Treat the model as untrusted.** Check the input of your own tools, and let them throw only text the model may see. One wrong value per turn is allowed, so the model cannot guess its way through; limit the number of turns yourself.
- **Harden the edges.** The examples are kept short on purpose. A real app should also stop a person from writing `<loop-runner>` tags, send keys only over HTTPS and keep them out of error messages.
- **Set your own limits** on message length, history and spending.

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

## Any model

The core knows nothing about any provider. It needs one function of type `Model`: the history and the tools in, text and tool calls out. There are two to copy from:

- Claude, through its SDK: [`claude.ts`](../typescript/examples/claude.ts), [`claude.py`](../python/examples/claude.py). It uses `claude-opus-5-6` unless you set `MODEL`.
- The OpenAI chat format, with no library: [`openai-compatible.ts`](../typescript/examples/openai-compatible.ts), [`openai_compatible.py`](../python/examples/openai_compatible.py).

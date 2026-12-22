export type Json = string | number | boolean | null | Json[] | { [key: string]: Json };

/** A check is named, not inlined, so that an opened loop stays plain JSON and can be stored. */
export type CheckRef = { use: string; with?: Json };

/** Closed by a value that passes a check. */
export type ValueStep = { id: string; goal: string; check: CheckRef };

/** Closed by the result of another loop. */
export type LoopStep = { id: string; goal: string; opens: string; input: Json };

export type Step = ValueStep | LoopStep;

export type LoopDefinition = {
  /** What the model is told while this loop is the open one. */
  rules: string;
  /** Called once, when the loop opens. The steps are then frozen in the state; the rest is read live. */
  steps: (input: Json) => Step[];
  /** What the loop hands to the step that opened it. Default: the values of its steps, by id. */
  result?: (values: Record<string, Json>, input: Json) => Json;
};

/** Returns true, or the reason of the refusal. The model reads the reason, so never put the answer in it. */
export type Check = (value: string, expected: Json | undefined) => true | string;

export type OpenedLoop = { loop: string; input: Json; steps: Step[] };

/** Everything there is to save. Keys are paths of step ids: "" is the root, "left/right" is two levels down. */
export type State = {
  opened: Record<string, OpenedLoop>;
  closed: Record<string, Json>;
};

/** Where the process waits. Computed from the state, never stored in it. */
export type Position = {
  /** The names of the open loops, outermost first. */
  trail: string[];
  rules: string;
  /** The path of the open step: what the model passes to `report`. */
  step: string;
  goal: string;
};

export type LoopEvent =
  | { type: 'opened'; path: string; loop: string }
  | { type: 'closed'; path: string; value: Json };

export type Advanced = {
  state: State;
  /** null: the root loop is finished. */
  position: Position | null;
  events: LoopEvent[];
};

export type Reported = Advanced & ({ accepted: true } | { accepted: false; reason: string });

export type Loops = {
  start: (loop: string, input?: Json) => Advanced;
  /** Walks from the root to the first open step, opening and closing loops on the way. */
  advance: (state: State) => Advanced;
  /** Checks a value for the open step and, if it passes, closes the step and advances. */
  report: (state: State, step: string, value: string) => Reported;
  /** The root loop's result, or null while it is open. */
  result: (state: State) => Json | null;
};

const STEP_ID = /^[a-z][\w-]*$/i;
const MAX_DEPTH = 100;

const join = (path: string, id: string): string => (path === '' ? id : `${path}/${id}`);

const lookUp = <T>(table: Record<string, T>, name: string, kind: string): T => {
  if (!Object.hasOwn(table, name)) throw new Error(`Unknown ${kind} "${name}"`);
  return table[name] as T;
};

const assertSteps = (loop: string, steps: Step[]): void => {
  const seen = new Set<string>();
  for (const { id } of steps) {
    if (!STEP_ID.test(id)) throw new Error(`Loop "${loop}": "${id}" is not a valid step id`);
    if (seen.has(id)) throw new Error(`Loop "${loop}": step "${id}" is listed twice`);
    seen.add(id);
  }
};

export const defineLoops = (config: {
  loops: Record<string, LoopDefinition>;
  checks: Record<string, Check>;
}): Loops => {
  const open = (loop: string, input: Json): OpenedLoop => {
    const steps = lookUp(config.loops, loop, 'loop').steps(input);
    assertSteps(loop, steps);
    return { loop, input, steps };
  };

  const computeResult = (state: State, path: string): Json => {
    const { loop, input, steps } = lookUp(state.opened, path, 'opened loop');
    const values = Object.fromEntries(
      steps.map(({ id }) => [id, lookUp(state.closed, join(path, id), 'closed step')]),
    );
    const { result } = lookUp(config.loops, loop, 'loop');
    return result ? result(values, input) : values;
  };

  const advance = (from: State): Advanced => {
    const state: State = { opened: { ...from.opened }, closed: { ...from.closed } };
    const events: LoopEvent[] = [];

    const walk = (path: string, outer: string[]): Position | null => {
      if (outer.length >= MAX_DEPTH) throw new Error(`Loops nest deeper than ${MAX_DEPTH}`);
      const { loop, steps } = lookUp(state.opened, path, 'opened loop');
      const trail = [...outer, loop];

      for (const step of steps) {
        const at = join(path, step.id);
        if (Object.hasOwn(state.closed, at)) continue;

        // Stay: this step is waiting for a value.
        if ('check' in step) {
          const { rules } = lookUp(config.loops, loop, 'loop');
          return { trail, rules, step: at, goal: step.goal };
        }

        // Down: another loop does this step.
        if (!Object.hasOwn(state.opened, at)) {
          state.opened[at] = open(step.opens, step.input);
          events.push({ type: 'opened', path: at, loop: step.opens });
        }
        const waiting = walk(at, trail);
        if (waiting) return waiting;

        // Up: that loop is finished, its result closes the step.
        const value = computeResult(state, at);
        state.closed[at] = value;
        events.push({ type: 'closed', path: at, value });
      }
      return null;
    };

    const position = walk('', []);
    return { state, position, events };
  };

  return {
    advance,

    start: (loop, input = null) => {
      const started = advance({ opened: { '': open(loop, input) }, closed: {} });
      return { ...started, events: [{ type: 'opened', path: '', loop }, ...started.events] };
    },

    report: (from, step, value) => {
      const now = advance(from);
      const refuse = (reason: string): Reported => ({ ...now, accepted: false, reason });

      if (!now.position) return refuse('Every step is already closed.');
      if (now.position.step !== step) return refuse(`The open step is "${now.position.step}".`);

      const slash = step.lastIndexOf('/');
      const { steps } = lookUp(now.state.opened, slash < 0 ? '' : step.slice(0, slash), 'opened loop');
      const { check } = steps.find(({ id }) => id === step.slice(slash + 1)) as ValueStep;
      const verdict = lookUp(config.checks, check.use, 'check')(value, check.with);
      if (verdict !== true) return refuse(verdict);

      const next = advance({ ...now.state, closed: { ...now.state.closed, [step]: value } });
      const events: LoopEvent[] = [...now.events, { type: 'closed', path: step, value }, ...next.events];
      return { ...next, events, accepted: true };
    },

    result: (from) => {
      const { state, position } = advance(from);
      return position ? null : computeResult(state, '');
    },
  };
};

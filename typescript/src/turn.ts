import type { LoopEvent, Loops, Position, State } from './loops.ts';

export type ToolCall = { id: string; name: string; input: Record<string, unknown> };
export type ToolResult = { id: string; content: string; isError?: boolean };

/** Every message carries the trail of the virtual loop it was said in. The model never sees the label. */
export type Message = { loop: string[] } & (
  | { role: 'user'; text: string }
  | { role: 'assistant'; text: string; calls: ToolCall[]; raw?: unknown }
  | { role: 'tool'; results: ToolResult[] }
  | { role: 'rules'; text: string }
);

export type ToolSpec = { name: string; description: string; inputSchema: Record<string, unknown> };
/** The model sees what `run` throws as well as what it returns. Its input comes from the model: check it. */
export type Tool = ToolSpec & { run: (input: Record<string, unknown>) => Promise<string> | string };

/** One call to an LLM. `raw` is the provider's own content, kept so that it can be sent back untouched. */
export type Model = (request: {
  history: readonly Message[];
  tools: readonly ToolSpec[];
}) => Promise<{ text: string; calls: ToolCall[]; raw?: unknown }>;

export type Session = { state: State; history: Message[] };

const REPORT: ToolSpec = {
  name: 'report',
  description:
    'Report the value the person gave for the open step. Pass what they meant, even if you think it ' +
    'is wrong: the code checks it. Do not call this when they gave no value; just keep talking.',
  inputSchema: {
    type: 'object',
    properties: {
      step: { type: 'string', description: 'The open step, exactly as it was named to you.' },
      value: { type: 'string', description: 'The value, without the words around it.' },
    },
    required: ['step', 'value'],
    additionalProperties: false,
  },
};

const describe = (position: Position | null): string =>
  position
    ? [
        `You are now in: ${position.trail.join(' > ')}`,
        position.rules,
        `Open step: "${position.step}" (${position.goal})`,
        'Take as many turns as you need. Only an accepted report closes the step.',
      ].join('\n')
    : 'Every step is closed. Wrap up in a sentence or two.';

/**
 * The one real loop. It calls the model until the model has nothing more to run, and only ever
 * appends to the history. The virtual loops open and close underneath it, inside `report`.
 * The session is updated in place, so a step that was accepted survives a model call that fails.
 */
export const runTurn = async (options: {
  loops: Loops;
  model: Model;
  session: Session;
  text: string;
  tools?: readonly Tool[];
  maxCalls?: number;
  onEvent?: (event: LoopEvent) => void;
}): Promise<{ reply: string; done: boolean }> => {
  const { loops, model, session, text, tools = [], maxCalls = 20, onEvent } = options;
  const { history } = session;
  const said: string[] = [];
  let { position } = loops.advance(session.state);
  let wrongValue = false;

  const trail = (): string[] => position?.trail ?? [];

  // Appended only when the position has changed, so the cached prefix of the prompt stays valid.
  const tellPosition = (): void => {
    const told = history.findLast((message) => message.role === 'rules')?.text;
    const now = describe(position);
    if (now !== told) history.push({ role: 'rules', text: now, loop: trail() });
  };

  const runReport = ({ id, input }: ToolCall): ToolResult => {
    if (typeof input.step !== 'string' || typeof input.value !== 'string') {
      return { id, content: 'Both "step" and "value" must be strings.', isError: true };
    }
    // Otherwise a model could try value after value until one passes.
    if (wrongValue) {
      return { id, content: 'Not checked. One wrong value per turn: answer the person first.', isError: true };
    }
    const asked = position?.step;
    const reported = loops.report(session.state, input.step, input.value);
    session.state = reported.state;
    position = reported.position;
    reported.events.forEach((event) => onEvent?.(event));
    if (!reported.accepted) {
      wrongValue = input.step === asked;
      return { id, content: `Not accepted. ${reported.reason}` };
    }

    const finished = reported.events.flatMap((event) =>
      event.type === 'closed' && event.path !== input.step
        ? [`${event.path}: ${typeof event.value === 'string' ? event.value : JSON.stringify(event.value)}`]
        : [],
    );
    return { id, content: ['Accepted.', ...finished].join('\n') };
  };

  const runTool = async ({ id, name, input }: ToolCall): Promise<ToolResult> => {
    const tool = tools.find((candidate) => candidate.name === name);
    if (!tool) return { id, content: `There is no tool "${name}".`, isError: true };
    try {
      return { id, content: await tool.run(input) };
    } catch (error) {
      // The model can explain a failed tool or try another way, so it hears about it.
      return { id, content: error instanceof Error ? error.message : String(error), isError: true };
    }
  };

  history.push({ role: 'user', text, loop: trail() });
  tellPosition();

  for (let call = 0; call < maxCalls; call += 1) {
    const reply = await model({ history, tools: [REPORT, ...tools] });
    const answer: Message = { role: 'assistant', ...reply, loop: trail() };
    if (reply.text) said.push(reply.text);

    if (reply.calls.length === 0) {
      if (reply.text) history.push(answer);
      return { reply: said.join('\n\n'), done: position === null };
    }

    const results: ToolResult[] = [];
    // In order, not in parallel: one report may open the step that the next one is for.
    for (const toolCall of reply.calls) {
      results.push(toolCall.name === REPORT.name ? runReport(toolCall) : await runTool(toolCall));
    }
    // Together, so that the history never holds a call without its result.
    history.push(answer, { role: 'tool', results, loop: answer.loop });
    tellPosition();
  }
  throw new Error(`The model made ${maxCalls} calls in one turn without answering`);
};

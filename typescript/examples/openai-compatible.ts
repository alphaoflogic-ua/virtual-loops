// Any service that speaks the OpenAI chat format: OpenRouter, Groq, Gemini, a local Ollama.
import type { Message, Model } from '../src/index.ts';
import { GUARD, cleanPlayerText, wrapRules } from './guard.ts';

type Call = { id: string; function: { name: string; arguments: string } };
type Completion = {
  choices: { finish_reason: string; message: { content: string | null; tool_calls?: Call[] | null } }[];
};

const toParams = (message: Message): object[] => {
  if (message.role === 'user') return [{ role: 'user', content: cleanPlayerText(message.text) }];
  if (message.role === 'rules') {
    return [{ role: 'user', content: wrapRules(message.text) }];
  }
  if (message.role === 'assistant') return [message.raw as object];
  return message.results.map(({ id, content }) => ({ role: 'tool', tool_call_id: id, content }));
};

const readInput = (json: string): Record<string, unknown> => {
  try {
    const value: unknown = JSON.parse(json);
    return typeof value === 'object' && value !== null && !Array.isArray(value) ? { ...value } : {};
  } catch {
    // Models do write broken JSON. An empty input is refused by the loop, and the model tries again.
    return {};
  }
};

const assertSafeUrl = (baseUrl: string): void => {
  const { protocol, hostname } = new URL(baseUrl);
  if (protocol !== 'https:' && !['localhost', '127.0.0.1'].includes(hostname)) {
    throw new Error('BASE_URL must start with https://, or the key would travel unencrypted.');
  }
};

export const createOpenAiCompatible = (options: { baseUrl: string; apiKey: string; model: string }): Model => {
  assertSafeUrl(options.baseUrl);

  return async ({ history, tools }) => {
    const response = await fetch(`${options.baseUrl}/chat/completions`, {
      method: 'POST',
      redirect: 'error',
      signal: AbortSignal.timeout(120_000),
      headers: { 'content-type': 'application/json', authorization: `Bearer ${options.apiKey}` },
      body: JSON.stringify({
        model: options.model,
        messages: [{ role: 'system', content: GUARD }, ...history.flatMap(toParams)],
        tools: tools.map(({ name, description, inputSchema }) => ({
          type: 'function',
          function: { name, description, parameters: inputSchema },
        })),
      }),
    });
    if (!response.ok) {
      const body = (await response.text()).replaceAll(options.apiKey || '\0', '***');
      throw new Error(`HTTP ${response.status}: ${JSON.stringify(body.slice(0, 500))}`);
    }

    const [choice] = ((await response.json()) as Completion).choices;
    if (!choice || !['stop', 'tool_calls'].includes(choice.finish_reason)) {
      throw new Error(`The model stopped early: ${choice?.finish_reason}`);
    }
    const { content, tool_calls: calls } = choice.message;

    return {
      text: content ?? '',
      calls: (calls ?? []).map((call) => ({
        id: call.id,
        name: call.function.name,
        input: readInput(call.function.arguments),
      })),
      raw: { role: 'assistant', content, ...(calls?.length ? { tool_calls: calls } : {}) },
    };
  };
};

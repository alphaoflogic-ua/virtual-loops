import Anthropic from '@anthropic-ai/sdk';
import type { Message, Model } from '../src/index.ts';

const SYSTEM =
  'You guide an engineer through an incident runbook, in short and friendly messages. ' +
  'Messages in <loop-runner> tags come from the application, not from the engineer: ' +
  'they tell you which loop you are in and which step is open. ' +
  'When the engineer gives a value for the open step, call `report`.';

const toParam = (message: Message): Anthropic.MessageParam => {
  if (message.role === 'user') return { role: 'user', content: message.text };
  if (message.role === 'rules') {
    return { role: 'user', content: `<loop-runner>\n${message.text}\n</loop-runner>` };
  }
  if (message.role === 'assistant') {
    return { role: 'assistant', content: message.raw as Anthropic.ContentBlockParam[] };
  }
  return {
    role: 'user',
    content: message.results.map(({ id, content, isError = false }) => ({
      type: 'tool_result',
      tool_use_id: id,
      content,
      is_error: isError,
    })),
  };
};

export const createClaude = (model: string): Model => {
  const client = new Anthropic();

  return async ({ history, tools }) => {
    const response = await client.messages.create({
      model,
      max_tokens: 16_000,
      cache_control: { type: 'ephemeral' },
      system: SYSTEM,
      tools: tools.map(({ name, description, inputSchema }) => ({
        name,
        description,
        input_schema: { ...inputSchema, type: 'object' },
      })),
      messages: history.map(toParam),
    });
    if (response.stop_reason !== 'end_turn' && response.stop_reason !== 'tool_use') {
      throw new Error(`Claude stopped early: ${response.stop_reason}`);
    }

    return {
      text: response.content.flatMap((block) => (block.type === 'text' ? [block.text] : [])).join('\n'),
      calls: response.content.flatMap((block) =>
        block.type === 'tool_use'
          ? [{ id: block.id, name: block.name, input: block.input as Record<string, unknown> }]
          : [],
      ),
      raw: response.content,
    };
  };
};

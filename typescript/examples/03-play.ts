// The same quest with a real model as the guard. You are the player: try to talk your way out.
import { createInterface } from 'node:readline/promises';
import { type Session, runTurn } from '../src/index.ts';
import { createClaude } from './claude.ts';
import { createOpenAiCompatible } from './openai-compatible.ts';
import { quest } from './quest.ts';

const { BASE_URL, API_KEY = '', MODEL } = process.env;
const model = BASE_URL
  ? createOpenAiCompatible({ baseUrl: BASE_URL, apiKey: API_KEY, model: MODEL ?? '' })
  : createClaude(MODEL || 'claude-opus-5-6');
// A model's text could otherwise carry escape codes that drive the terminal.
const toPlainText = (text: string): string => text.replace(/[^\P{Cc}\n\t]/gu, '');
const terminal = createInterface({ input: process.stdin, output: process.stdout });

const session: Session = { state: quest.start('gate').state, history: [] };
let done = false;
console.log('You are locked in a dungeon. The old guard looks at you. Say something (Ctrl+C to leave).');

while (!done) {
  const text = await terminal.question('\n> ');
  if (text.trim() === '') continue;
  const turn = await runTurn({
    loops: quest,
    model,
    session,
    text,
    onEvent: (event) => console.log(`  [${event.type} ${event.path}]`),
  });
  done = turn.done;
  console.log(`\n${toPlainText(turn.reply)}`);
}
terminal.close();

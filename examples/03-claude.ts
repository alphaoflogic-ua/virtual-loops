// The same runbook with a real model. You are the engineer: ask questions, argue, report readings.
import { createInterface } from 'node:readline/promises';
import { type Session, runTurn } from '../src/index.ts';
import { createClaude } from './claude.ts';
import { runbook } from './runbook.ts';

const model = createClaude(process.env.MODEL ?? 'claude-opus-5-6');
const terminal = createInterface({ input: process.stdin, output: process.stdout });

const session: Session = { state: runbook.start('verify', 'checkout').state, history: [] };
let done = false;
console.log('Checkout is failing. Say something (Ctrl+C to leave).');

while (!done) {
  const text = await terminal.question('\n> ');
  if (text.trim() === '') continue;
  const turn = await runTurn({
    loops: runbook,
    model,
    session,
    text,
    onEvent: (event) => console.log(`  [${event.type} ${event.path}]`),
  });
  done = turn.done;
  console.log(`\n${turn.reply}`);
}
terminal.close();

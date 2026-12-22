// The whole pattern with a scripted model, so it runs without a key and prints the same every time.
// Watch the turns that close nothing: the model is free to talk, but only the code can let it out.
import { type Model, type Session, runTurn } from '../src/index.ts';
import { runbook } from './runbook.ts';

const DATABASE = 'payments/database/reading';
const report = (step: string, value: string) => ({
  text: '',
  calls: [{ id: `${step}=${value}`, name: 'report', input: { step, value } }],
});
const say = (text: string) => ({ text, calls: [] });

const script: { user: string; model: Awaited<ReturnType<Model>>[] }[] = [
  {
    user: 'Checkout is failing. Where do I start?',
    model: [say('At the bottom: the database. What does its disk usage say?')],
  },
  {
    user: 'How do I see that?',
    model: [say('Run `df -h` on the database host and read the Use% column of the data volume.')],
  },
  {
    user: '97%. Is that bad?',
    model: [
      report(DATABASE, '97'),
      say('Yes, it is nearly full. Old write-ahead logs are the usual cause. Shall we look there?'),
    ],
  },
  {
    user: 'I think it is fine now, let us move on.',
    model: [say('Let us make sure first: what does `df -h` say now?')],
  },
  {
    user: 'It says 61.',
    model: [report(DATABASE, '61'), say('The database is healthy. What is the p95 latency of payments?')],
  },
  {
    user: '180 ms, and the checkout error rate is down to 0.2%.',
    model: [
      report('payments/reading', '180'),
      report('reading', '0.2'),
      say('Everything is within its limits. The incident is over.'),
    ],
  },
];

const session: Session = { state: runbook.start('verify', 'checkout').state, history: [] };

for (const { user, model } of script) {
  const replies = [...model];
  const before = session.history.length;

  await runTurn({
    loops: runbook,
    session,
    text: user,
    model: async () => replies.shift() ?? say(''),
  });

  for (const message of session.history.slice(before)) {
    const depth = '  │ '.repeat(message.loop.length);
    if (message.role === 'user') console.log(`${depth}user   ${message.text}`);
    if (message.role === 'assistant' && message.text) console.log(`${depth}model  ${message.text}`);
    if (message.role === 'assistant') {
      for (const { input } of message.calls) console.log(`${depth}report ${input.step} = ${input.value}`);
    }
    if (message.role === 'tool') {
      for (const { content } of message.results) console.log(`${depth}code   ${content}`);
    }
  }
  console.log();
}

console.log(`result: ${JSON.stringify(runbook.result(session.state))}`);

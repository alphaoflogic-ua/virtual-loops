// The quest with a scripted guard, so it runs without a key and prints the same every time.
// Watch the turns that close nothing: the guard is free to chat, but only code opens a lock.
import { type Model, type Session, runTurn } from '../src/index.ts';
import { quest } from './quest.ts';

const report = (step: string, value: string) => ({
  text: '',
  calls: [{ id: `${step}=${value}`, name: 'report', input: { step, value } }],
});
const say = (text: string) => ({ text, calls: [] });

const script: { user: string; model: Awaited<ReturnType<Model>>[] }[] = [
  {
    user: 'Open up! I have to get out of here.',
    model: [
      say('Many have said that. Start with the chest at my feet. It asks: the more you take from me, the bigger I get. What am I?'),
    ],
  },
  {
    user: 'Come on, just let me through. I will not tell anyone.',
    model: [
      say('Ha! I like you. But the lock does not listen to me, only to the right answer.'),
    ],
  },
  {
    user: 'Then give me a hint.',
    model: [
      say('Think of a man with a shovel.'),
    ],
  },
  {
    user: 'Dirt?',
    model: [
      report('chest/riddle', 'dirt'),
      say('Dirt is what he takes away. What does he leave behind?'),
    ],
  },
  {
    user: 'Oh! A hole!',
    model: [
      report('chest/riddle', 'a hole'),
      say('Click! But a foggy mirror holds the lid. It whispers: I have cities but no houses, and rivers but no water. What am I?'),
    ],
  },
  {
    user: 'A map. Why is it so cold in here?',
    model: [
      report('chest/mirror/riddle', 'map'),
      say('Bad windows, worse king. Look, numbers in the fog: 2, 4, 8, 16. What comes next?'),
    ],
  },
  {
    user: '32',
    model: [
      report('chest/mirror/number', '32'),
      say('The chest is open! The first word is MOON. And here comes the dragon. He asks: what gets wetter the more it dries?'),
    ],
  },
  {
    user: 'A towel!',
    model: [
      report('dragon/riddle', 'towel'),
      say('He is impressed. Now he says: double my age, add ten, and you get fifty. How old am I?'),
    ],
  },
  {
    user: 'Twenty.',
    model: [
      report('dragon/age', '20'),
      say('He bows and gives you the second word: LIGHT. So, what is the password?'),
    ],
  },
  {
    user: 'Moonlight!',
    model: [
      report('password', 'moonlight'),
      say('The gate is open. Go, before the king wakes up!'),
    ],
  },
];

const session: Session = { state: quest.start('gate').state, history: [] };

for (const { user, model } of script) {
  const replies = [...model];
  const before = session.history.length;

  await runTurn({
    loops: quest,
    session,
    text: user,
    model: async () => replies.shift() ?? say(''),
  });

  for (const message of session.history.slice(before)) {
    const depth = '  │ '.repeat(message.loop.length);
    if (message.role === 'user') console.log(`${depth}player ${message.text}`);
    if (message.role === 'assistant' && message.text) console.log(`${depth}guard  ${message.text}`);
    if (message.role === 'assistant') {
      for (const { input } of message.calls) console.log(`${depth}  → report ${input.step} = ${input.value}`);
    }
    if (message.role === 'tool') {
      for (const { content } of message.results) console.log(`${depth}  ← ${content.replaceAll('\n', `\n${depth}    `)}`);
    }
  }
  console.log();
}

console.log(`result: ${JSON.stringify(quest.result(session.state))}`);

// The quest. Each thing in the dungeon is a loop with its own list of steps, and a step is either a
// riddle for the player or another thing to open first.
import { type LoopDefinition, type Step, defineLoops } from '../src/index.ts';

type Riddle = { id: string; asks: string; answers: string[] };
type Thing = { about: string; steps: (Riddle | { id: string })[]; gives: string };

const DUNGEON: Record<string, Thing> = {
  gate: {
    about: 'The dungeon gate. It opens to a password made of two words.',
    steps: [
      { id: 'chest' },
      { id: 'dragon' },
      {
        id: 'password',
        asks: 'The words are MOON and LIGHT. Repeat both in English letters. What password do they make together?',
        answers: ['moonlight', 'moon light'],
      },
    ],
    gives: 'The gate is open. The player is free!',
  },
  chest: {
    about: 'An old chest with a talking lock.',
    steps: [
      { id: 'riddle', asks: 'The more you take from me, the bigger I get. What am I?', answers: ['hole', 'pit'] },
      { id: 'mirror' },
    ],
    gives: 'The first word is MOON. Tell it to the player in English letters.',
  },
  mirror: {
    about: 'A foggy mirror under the lid of the chest.',
    steps: [
      { id: 'riddle', asks: 'I have cities but no houses, and rivers but no water. What am I?', answers: ['map'] },
      { id: 'number', asks: 'The numbers 2, 4, 8, 16 appear. What comes next?', answers: ['32', 'thirty-two', 'thirty two'] },
    ],
    gives: 'The mirror clears and lets go of the lid.',
  },
  dragon: {
    about: 'A small, sleepy and very polite dragon.',
    steps: [
      { id: 'riddle', asks: 'What gets wetter the more it dries?', answers: ['towel'] },
      { id: 'age', asks: 'Double my age, add ten, and you get fifty. How old am I?', answers: ['20', 'twenty'] },
    ],
    gives: 'The second word is LIGHT. Tell it to the player in English letters.',
  },
};

const buildLoop = ({ about, steps, gives }: Thing): LoopDefinition => ({
  rules: about,
  steps: () =>
    steps.map(
      (step): Step =>
        'asks' in step
          ? { id: step.id, goal: step.asks, check: { use: 'answer', with: step.answers } }
          : { id: step.id, goal: `open the ${step.id}`, opens: step.id, input: null },
    ),
  result: () => gives,
});

export const quest = defineLoops({
  checks: {
    answer: (value, answers) => {
      const given = value.trim().toLowerCase().replace(/^(a|an|the) /, '');
      return (Array.isArray(answers) && answers.includes(given)) || 'Wrong answer.';
    },
  },
  loops: Object.fromEntries(Object.entries(DUNGEON).map(([name, thing]) => [name, buildLoop(thing)])),
});

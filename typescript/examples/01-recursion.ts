// The bare mechanism, with no model at all: loops A > B > C, three levels deep.
import { type Advanced, type Reported, defineLoops } from '../src/index.ts';

const loops = defineLoops({
  checks: {
    equals: (value, expected) => value === expected || 'That is not the value.',
  },
  loops: {
    A: {
      rules: 'Rules of A.',
      steps: () => [
        { id: 'a1', goal: 'the first value', check: { use: 'equals', with: '1' } },
        { id: 'a2', goal: 'whatever B returns', opens: 'B', input: null },
        { id: 'a3', goal: 'the last value', check: { use: 'equals', with: '5' } },
      ],
    },
    B: {
      rules: 'Rules of B.',
      steps: () => [
        { id: 'b1', goal: 'a value of B', check: { use: 'equals', with: '2' } },
        { id: 'b2', goal: 'whatever C returns', opens: 'C', input: null },
      ],
      result: ({ b1, b2 }) => `B(${b1}, ${b2})`,
    },
    C: {
      rules: 'Rules of C.',
      steps: () => [
        { id: 'c1', goal: 'a value of C', check: { use: 'equals', with: '3' } },
        { id: 'c2', goal: 'another value of C', check: { use: 'equals', with: '4' } },
      ],
      result: ({ c1, c2 }) => `C(${c1}, ${c2})`,
    },
  },
});

const show = ({ events, position }: Advanced): void => {
  for (const event of events) {
    const what = event.type === 'opened' ? event.loop : JSON.stringify(event.value);
    console.log(`    ${event.type} ${event.path || '(root)'}: ${what}`);
  }
  console.log(position ? `  waiting in ${position.trail.join(' > ')} for ${position.step}` : '  finished');
};

let now: Advanced = loops.start('A');
show(now);

for (const value of ['1', '2', '7', '3', '4', '5']) {
  if (!now.position) break;
  const reported: Reported = loops.report(now.state, now.position.step, value);
  console.log(`\nreport ${now.position.step} = ${value}: ${reported.accepted ? 'accepted' : reported.reason}`);
  show(reported);
  now = reported;
}

console.log(`\nresult: ${JSON.stringify(loops.result(now.state))}`);

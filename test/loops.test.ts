import assert from 'node:assert/strict';
import { test } from 'node:test';
import { type Step, defineLoops } from '../src/index.ts';

const value = (id: string, expected: string): Step => ({
  id,
  goal: `the value of ${id}`,
  check: { use: 'equals', with: expected },
});
const loop = (id: string, opens: string, input: number | null = null): Step => ({
  id,
  goal: `the result of ${opens}`,
  opens,
  input,
});
const checks = {
  equals: (given: string, expected: unknown) => given === expected || 'Wrong value.',
};

const nested = defineLoops({
  checks,
  loops: {
    A: { rules: 'in A', steps: () => [value('a1', '1'), loop('left', 'B'), loop('right', 'B')] },
    B: {
      rules: 'in B',
      steps: () => [value('b1', '2'), loop('deep', 'C')],
      result: ({ b1, deep }) => `${b1}+${deep}`,
    },
    C: { rules: 'in C', steps: () => [value('c1', '3')], result: ({ c1 }) => c1 ?? null },
  },
});

test('stays, goes down, and comes back up through every finished level', () => {
  let now = nested.start('A');
  assert.deepEqual(now.position?.trail, ['A']);

  now = nested.report(now.state, 'a1', '1');
  assert.deepEqual(now.position?.trail, ['A', 'B']);
  assert.equal(now.position?.rules, 'in B');

  now = nested.report(now.state, 'left/b1', '2');
  assert.deepEqual(now.position?.trail, ['A', 'B', 'C']);

  now = nested.report(now.state, 'left/deep/c1', '3');
  assert.equal(now.state.closed.left, '2+3');
  assert.equal(now.position?.step, 'right/b1');
});

test('the same loop under two steps keeps two separate states', () => {
  let { state } = nested.start('A');
  for (const [step, given] of [['a1', '1'], ['left/b1', '2'], ['left/deep/c1', '3']] as const) {
    ({ state } = nested.report(state, step, given));
  }
  assert.equal(state.closed['left/b1'], '2');
  assert.equal(state.closed['right/b1'], undefined);

  ({ state } = nested.report(state, 'right/b1', '2'));
  assert.equal(nested.result(state), null);
  ({ state } = nested.report(state, 'right/deep/c1', '3'));
  assert.deepEqual(nested.result(state), { a1: '1', left: '2+3', right: '2+3' });
});

test('a refused value closes nothing and says why', () => {
  const { state } = nested.start('A');
  const refused = nested.report(state, 'a1', '9');
  assert.ok(!refused.accepted);
  assert.equal(refused.reason, 'Wrong value.');
  assert.deepEqual(refused.state, state);
});

test('only the open step can be reported', () => {
  const { state } = nested.start('A');
  const early = nested.report(state, 'left/b1', '2');
  assert.equal(early.accepted, false);
  assert.equal(early.position?.step, 'a1');
});

test('the state survives JSON, and the position is worked out again from it', () => {
  const { state, position } = nested.report(nested.start('A').state, 'a1', '1');
  assert.deepEqual(nested.advance(JSON.parse(JSON.stringify(state))).position, position);
});

test('a report never changes the state it was given', () => {
  const { state } = nested.start('A');
  const before = structuredClone(state);
  nested.report(state, 'a1', '1');
  assert.deepEqual(state, before);
});

test('steps are frozen when the loop opens', () => {
  let expected = '1';
  const loops = defineLoops({ checks, loops: { A: { rules: '', steps: () => [value('a', expected)] } } });
  const { state } = loops.start('A');
  expected = '2';
  assert.equal(loops.report(state, 'a', '1').accepted, true);
});

test('a loop may open itself, as deep as its input asks', () => {
  const loops = defineLoops({
    checks,
    loops: {
      down: {
        rules: '',
        steps: (depth) => [Number(depth) > 1 ? loop('next', 'down', Number(depth) - 1) : value('end', 'x')],
      },
    },
  });
  const { position } = loops.start('down', 40);
  assert.equal(position?.trail.length, 40);
  assert.equal(loops.report(loops.start('down', 40).state, position?.step ?? '', 'x').position, null);
});

test('a loop that opens itself for ever is stopped', () => {
  const loops = defineLoops({ checks, loops: { A: { rules: '', steps: () => [loop('a', 'A')] } } });
  assert.throws(() => loops.start('A'), /deeper than/);
});

test('a loop with no steps finishes at once', () => {
  const loops = defineLoops({
    checks,
    loops: {
      A: { rules: '', steps: () => [loop('skip', 'empty'), value('a', '1')] },
      empty: { rules: '', steps: () => [] },
    },
  });
  assert.equal(loops.start('A').position?.step, 'a');
});

test('mistakes in the definitions are named', () => {
  const broken = (steps: Step[]) => () =>
    defineLoops({ checks, loops: { A: { rules: '', steps: () => steps } } }).start('A');
  assert.throws(broken([value('a', '1'), value('a', '2')]), /listed twice/);
  assert.throws(broken([value('a/b', '1')]), /not a valid step id/);
  assert.throws(broken([loop('a', 'missing')]), /Unknown loop "missing"/);
});

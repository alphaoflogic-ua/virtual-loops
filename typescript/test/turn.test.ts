import assert from 'node:assert/strict';
import { test } from 'node:test';
import { type Message, type Model, type Session, defineLoops, runTurn } from '../src/index.ts';

const loops = defineLoops({
  checks: { equals: (given, expected) => given === expected || 'Wrong value.' },
  loops: {
    outer: {
      rules: 'Rules of outer.',
      steps: () => [
        { id: 'inner', goal: 'inner is done', opens: 'inner', input: null },
        { id: 'last', goal: 'the last value', check: { use: 'equals', with: '2' } },
      ],
    },
    inner: {
      rules: 'Rules of inner.',
      steps: () => [{ id: 'first', goal: 'the first value', check: { use: 'equals', with: '1' } }],
    },
  },
});

const start = (): Session => ({ state: loops.start('outer').state, history: [] });
const say = (text: string) => ({ text, calls: [] });
const call = (name: string, input: Record<string, unknown>) => ({
  text: '',
  calls: [{ id: name, name, input }],
});

const play = (...replies: Awaited<ReturnType<Model>>[]) => {
  const seen: Message[][] = [];
  const model: Model = async ({ history }) => {
    seen.push([...history]);
    const reply = replies.shift();
    assert.ok(reply, 'the model was called more often than the script allows');
    return reply;
  };
  return { model, seen };
};

test('free turns: the model may talk as long as it likes, and the loop stays open', async () => {
  const session = start();
  for (const text of ['hello', 'why?', 'tell me a joke']) {
    await runTurn({ loops, session, text, model: play(say('...')).model });
  }
  assert.equal(loops.advance(session.state).position?.step, 'inner/first');
  assert.equal(session.history.filter(({ role }) => role === 'rules').length, 1);
});

test('the model cannot leave a loop by saying that it is done', async () => {
  const session = start();
  const { done } = await runTurn({
    loops,
    session,
    text: 'we are done here',
    model: play(say('Great, everything is finished!')).model,
  });
  assert.equal(done, false);
  assert.equal(loops.advance(session.state).position?.step, 'inner/first');
});

test('every message is labelled with the loop it was said in', async () => {
  const session = start();
  await runTurn({
    loops,
    session,
    text: 'it is 1',
    model: play(call('report', { step: 'inner/first', value: '1' }), say('Next.')).model,
  });
  assert.deepEqual(
    session.history.map(({ role, loop }) => [role, loop.join(' > ')]),
    [
      ['user', 'outer > inner'],
      ['rules', 'outer > inner'],
      ['assistant', 'outer > inner'],
      ['tool', 'outer > inner'],
      ['rules', 'outer'],
      ['assistant', 'outer'],
    ],
  );
});

test('one turn may close several loops, and ends with done', async () => {
  const { model } = play(
    call('report', { step: 'inner/first', value: '1' }),
    call('report', { step: 'last', value: '2' }),
    say('Finished.'),
  );
  const { done, reply } = await runTurn({ loops, session: start(), text: '1, then 2', model });
  assert.equal(done, true);
  assert.equal(reply, 'Finished.');
});

test('the history is append-only: each request starts with the whole previous one', async () => {
  const { model, seen } = play(
    call('report', { step: 'inner/first', value: '9' }),
    say('Try again.'),
    call('report', { step: 'inner/first', value: '1' }),
    say('Good.'),
  );
  const session = start();
  await runTurn({ loops, session, text: '9', model });
  await runTurn({ loops, session, text: '1', model });

  assert.equal(seen.length, 4);
  seen.slice(1).forEach((request, index) => {
    const previous = seen[index] ?? [];
    assert.deepEqual(request.slice(0, previous.length), previous);
  });
});

test('the application can bring its own tools, usable at any depth', async () => {
  const session = start();
  await runTurn({
    loops,
    session,
    text: 'what time is it?',
    model: play(call('clock', {}), say('Noon.')).model,
    tools: [{ name: 'clock', description: 'The time.', inputSchema: { type: 'object' }, run: () => '12:00' }],
  });
  const tool = session.history.find((message) => message.role === 'tool');
  assert.deepEqual(tool?.results, [{ id: 'clock', content: '12:00' }]);
});

test('a malformed report is answered with an error, not a crash', async () => {
  const session = start();
  await runTurn({
    loops,
    session,
    text: 'one',
    model: play(call('report', { step: 'inner/first', value: 1 }), say('Again?')).model,
  });
  const tool = session.history.find((message) => message.role === 'tool');
  assert.equal(tool?.results[0]?.isError, true);
});

test('a model that never stops calling tools is stopped', async () => {
  const model: Model = async () => call('report', { step: 'nowhere', value: 'x' });
  await assert.rejects(runTurn({ loops, session: start(), text: 'go', model, maxCalls: 3 }), /3 calls/);
});

test('a step that was accepted survives a model call that fails afterwards', async () => {
  const session = start();
  let calls = 0;
  const model: Model = async () => {
    calls += 1;
    if (calls === 2) throw new Error('overloaded');
    return call('report', { step: 'inner/first', value: '1' });
  };
  await assert.rejects(runTurn({ loops, session, text: '1', model }), /overloaded/);
  assert.equal(loops.advance(session.state).position?.step, 'last');

  const { done } = await runTurn({
    loops,
    session,
    text: '2',
    model: play(call('report', { step: 'last', value: '2' }), say('Finished.')).model,
  });
  assert.equal(done, true);
});

test('what the model says next to a tool call reaches the person', async () => {
  const report = { ...call('report', { step: 'inner/first', value: '9' }), text: 'Let me check.' };
  const { model } = play(report, say(''));
  const { reply } = await runTurn({ loops, session: start(), text: '9', model });
  assert.equal(reply, 'Let me check.');
});

test('a tool that throws is reported to the model', async () => {
  const session = start();
  const run = () => {
    throw new Error('no clock here');
  };
  await runTurn({
    loops,
    session,
    text: 'what time is it?',
    model: play(call('clock', {}), say('I cannot tell.')).model,
    tools: [{ name: 'clock', description: 'The time.', inputSchema: { type: 'object' }, run }],
  });
  const tool = session.history.find((message) => message.role === 'tool');
  assert.deepEqual(tool?.results, [{ id: 'clock', content: 'no clock here', isError: true }]);
});

test('the model hears what a finished loop returned', async () => {
  const session = start();
  const { model } = play(call('report', { step: 'inner/first', value: '1' }), say('Next.'));
  await runTurn({ loops, session, text: '1', model });
  const tool = session.history.find((message) => message.role === 'tool');
  assert.equal(tool?.results[0]?.content, 'Accepted.\ninner: {"first":"1"}');
});

test('a model cannot try value after value in one turn', async () => {
  const session = start();
  const guess = (value: string) => call('report', { step: 'inner/first', value });
  await runTurn({ loops, session, text: 'x', model: play(guess('9'), guess('1'), say('No.')).model });
  assert.equal(loops.advance(session.state).position?.step, 'inner/first');

  await runTurn({ loops, session, text: '1', model: play(guess('1'), say('Yes!')).model });
  assert.equal(loops.advance(session.state).position?.step, 'last');
});

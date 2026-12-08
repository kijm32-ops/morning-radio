const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, 'Code.js'), 'utf8');

function setup(clock, runs = [], postStatus = 200) {
  const calls = [];
  const values = new Map([['GITHUB_ACTIONS_TOKEN', 'test-token']]);
  const context = vm.createContext({
    Utilities: { formatDate: (_, __, format) => format === 'HH:mm' ? clock : '2026-12-07' },
    LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock: () => {} }) },
    PropertiesService: {
      getScriptProperties: () => ({
        getProperty: name => values.get(name),
        setProperty: (name, value) => values.set(name, value),
      }),
    },
    UrlFetchApp: {
      fetch(url, options) {
        calls.push({ url, method: options.method, payload: options.payload });
        return {
          getResponseCode: () => options.method === 'post' ? postStatus : 200,
          getContentText: () => JSON.stringify({ workflow_runs: runs }),
        };
      },
    },
  });
  vm.runInContext(source, context);
  return { dispatch: context.dispatchMorningRadio, calls, values };
}

test('dispatches in the Seoul window once and supplies the daily input', () => {
  const { dispatch, calls, values } = setup('06:40', [], 204);
  dispatch();
  dispatch();
  assert.equal(calls.length, 2);
  assert.match(calls[0].url, /created=%3E%3D2026-12-06T15%3A00%3A00/);
  assert.equal(calls[1].method, 'post');
  assert.equal(JSON.parse(calls[1].payload).inputs.morning_deadline, 'true');
  assert.equal(values.get('RADIO_DISPATCH_DATE'), '2026-12-07');
});

test('skips calls outside the window and avoids duplicate in-progress runs', () => {
  const early = setup('06:39');
  early.dispatch();
  assert.equal(early.calls.length, 0);
  const active = setup('06:45', [{ status: 'in_progress' }]);
  active.dispatch();
  assert.equal(active.calls.length, 1);
  assert.equal(active.values.has('RADIO_DISPATCH_DATE'), false);
});

test('leaves failures retryable and records existing successful runs', () => {
  const error = setup('06:50', [], 503);
  assert.throws(error.dispatch, /HTTP 503/);
  assert.equal(error.values.has('RADIO_DISPATCH_DATE'), false);
  const existing = setup('06:50', [{ status: 'completed', conclusion: 'success' }]);
  existing.dispatch();
  assert.equal(existing.calls.length, 1);
  assert.equal(existing.values.get('RADIO_DISPATCH_DATE'), '2026-12-07');
});

test('dispatches PTIS in its own window with daily_once', () => {
  const { dispatch, calls, values } = setup('04:10', [], 204);
  dispatch();
  assert.equal(calls.length, 2);
  assert.match(calls[0].url, /repos\/kijm32-ops\/flight-bot\/actions\/workflows\/schedule\.yml\/runs/);
  assert.match(calls[1].url, /flight-bot\/actions\/workflows\/schedule\.yml\/dispatches$/);
  assert.deepEqual(JSON.parse(calls[1].payload).inputs, { daily_once: 'true' });
  assert.equal(values.get('PTIS_DISPATCH_DATE'), '2026-12-07');
  assert.equal(values.has('RADIO_DISPATCH_DATE'), false);
});

test('a PTIS failure is reported but stays retryable', () => {
  const failing = setup('04:20', [], 403);
  assert.throws(failing.dispatch, /PTIS: .*flight-bot returned HTTP 403/);
  assert.equal(failing.values.has('PTIS_DISPATCH_DATE'), false);
});

test('nothing runs between the windows', () => {
  const idle = setup('05:30');
  idle.dispatch();
  assert.equal(idle.calls.length, 0);
});

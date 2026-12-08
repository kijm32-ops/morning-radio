const RADIO_REPO = 'kijm32-ops/morning-radio';
const RADIO_WORKFLOW = 'build-radio.yml';
const RADIO_TIME_ZONE = 'Asia/Seoul';

// Daily GitHub workflows started from here, because GitHub's own schedule starts
// them hours late. Each runs once a day inside its KST window; a run already in
// progress or finished today counts. One time-based trigger (dispatchMorningRadio,
// every 5 minutes) serves all of them.
const DAILY_JOBS = [
  {
    // PTIS mail must be in Gmail before the radio collects its sources at 06:40.
    // flight-bot's schedule.yml skips its own late scheduled run once today succeeded.
    name: 'PTIS',
    repo: 'kijm32-ops/flight-bot',
    workflow: 'schedule.yml',
    from: '04:00',
    to: '04:30',
    dateKey: 'PTIS_DISPATCH_DATE',
    inputs: { daily_once: 'true' },
  },
  {
    name: 'Morning Radio',
    repo: RADIO_REPO,
    workflow: RADIO_WORKFLOW,
    from: '06:40',
    to: '06:55',
    dateKey: 'RADIO_DISPATCH_DATE',
    inputs: { source_mode: 'gmail', morning_deadline: 'true' },
  },
];

function installRadioDispatch() {
  checkRadioDispatchConnection();
  if (!ScriptApp.getProjectTriggers().some(trigger => trigger.getHandlerFunction() === 'dispatchMorningRadio')) {
    ScriptApp.newTrigger('dispatchMorningRadio').timeBased().everyMinutes(5).create();
  }
}

/** Checks the token against every workflow in DAILY_JOBS. */
function checkRadioDispatchConnection() {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_ACTIONS_TOKEN');
  if (!token) throw new Error('GITHUB_ACTIONS_TOKEN is missing.');
  DAILY_JOBS.forEach(job => {
    const result = githubRequest(token, job.repo, job.workflow);
    if (JSON.parse(result.getContentText()).state !== 'active') {
      throw new Error('The ' + job.name + ' workflow (' + job.repo + ') is inactive.');
    }
    Logger.log('OK: ' + job.name + ' (' + job.repo + '/' + job.workflow + ')');
  });
}

/** Time-based trigger handler (every 5 minutes). */
function dispatchMorningRadio() {
  const now = new Date();
  const clock = Utilities.formatDate(now, RADIO_TIME_ZONE, 'HH:mm');
  const day = Utilities.formatDate(now, RADIO_TIME_ZONE, 'yyyy-MM-dd');
  const errors = [];
  DAILY_JOBS.forEach(job => {
    if (clock < job.from || clock > job.to) return;
    try {
      dispatchDailyJob(job, day);
    } catch (error) {
      errors.push(job.name + ': ' + error.message);
    }
  });
  if (errors.length) throw new Error(errors.join(' / '));
}

function dispatchDailyJob(job, day) {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const properties = PropertiesService.getScriptProperties();
    if (properties.getProperty(job.dateKey) === day) return;
    const token = properties.getProperty('GITHUB_ACTIONS_TOKEN');
    if (!token) throw new Error('GITHUB_ACTIONS_TOKEN is missing.');

    const midnight = new Date(day + 'T00:00:00+09:00').toISOString();
    const query = '?branch=main&per_page=20&created=' + encodeURIComponent('>=' + midnight);
    const response = githubRequest(token, job.repo, job.workflow + '/runs' + query);
    const runs = JSON.parse(response.getContentText()).workflow_runs;
    const active = runs.some(run => run.status !== 'completed');
    if (runs.some(run => run.conclusion === 'success')) {
      properties.setProperty(job.dateKey, day);
    } else if (!active) {
      githubRequest(token, job.repo, job.workflow + '/dispatches', { ref: 'main', inputs: job.inputs });
      properties.setProperty(job.dateKey, day);
    }
  } finally {
    lock.releaseLock();
  }
}

function githubRequest(token, repo, route, payload) {
  const options = {
    headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' },
    muteHttpExceptions: true,
    followRedirects: false,
  };
  if (payload) {
    options.method = 'post';
    options.contentType = 'application/json';
    options.payload = JSON.stringify(payload);
  }
  const response = UrlFetchApp.fetch('https://api.github.com/repos/' + repo + '/actions/workflows/' + route, options);
  const status = response.getResponseCode();
  if (status !== 200 && !(payload && status === 204)) {
    throw new Error('GitHub Actions request to ' + repo + ' returned HTTP ' + status + '.');
  }
  return response;
}

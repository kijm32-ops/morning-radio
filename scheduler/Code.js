const RADIO_REPO = 'kijm32-ops/morning-radio';
const RADIO_WORKFLOW = 'build-radio.yml';
const RADIO_TIME_ZONE = 'Asia/Seoul';

function installRadioDispatch() {
  checkRadioDispatchConnection();
  if (!ScriptApp.getProjectTriggers().some(trigger => trigger.getHandlerFunction() === 'dispatchMorningRadio')) {
    ScriptApp.newTrigger('dispatchMorningRadio').timeBased().everyMinutes(5).create();
  }
}

function checkRadioDispatchConnection() {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_ACTIONS_TOKEN');
  if (!token) throw new Error('GITHUB_ACTIONS_TOKEN is missing.');
  const result = radioRequest(token, RADIO_WORKFLOW);
  if (JSON.parse(result.getContentText()).state !== 'active') {
    throw new Error('The Morning Radio workflow is inactive.');
  }
}

function dispatchMorningRadio() {
  const now = new Date();
  const clock = Utilities.formatDate(now, RADIO_TIME_ZONE, 'HH:mm');
  if (clock < '06:40' || clock > '06:55') return;

  const day = Utilities.formatDate(now, RADIO_TIME_ZONE, 'yyyy-MM-dd');
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(1000)) return;
  try {
    const properties = PropertiesService.getScriptProperties();
    if (properties.getProperty('RADIO_DISPATCH_DATE') === day) return;
    const token = properties.getProperty('GITHUB_ACTIONS_TOKEN');
    if (!token) throw new Error('GITHUB_ACTIONS_TOKEN is missing.');

    const midnight = new Date(day + 'T00:00:00+09:00').toISOString();
    const query = '?branch=main&per_page=20&created=' + encodeURIComponent('>=' + midnight);
    const response = radioRequest(token, RADIO_WORKFLOW + '/runs' + query);
    const runs = JSON.parse(response.getContentText()).workflow_runs;
    const active = runs.some(run => run.status !== 'completed');
    if (runs.some(run => run.conclusion === 'success')) {
      properties.setProperty('RADIO_DISPATCH_DATE', day);
    } else if (!active) {
      radioRequest(token, RADIO_WORKFLOW + '/dispatches', {
        ref: 'main',
        inputs: { source_mode: 'gmail', morning_deadline: 'true' },
      });
      properties.setProperty('RADIO_DISPATCH_DATE', day);
    }
  } finally {
    lock.releaseLock();
  }
}

function radioRequest(token, route, payload) {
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
  const response = UrlFetchApp.fetch('https://api.github.com/repos/' + RADIO_REPO + '/actions/workflows/' + route, options);
  const status = response.getResponseCode();
  if (status !== 200 && !(payload && status === 204)) {
    throw new Error('GitHub Actions request returned HTTP ' + status + '.');
  }
  return response;
}

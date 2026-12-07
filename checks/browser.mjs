import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

async function until(predicate, description) {
  for (let attempt = 0; attempt < 100; attempt++) {
    if (await predicate()) return;
    await delay(70);
  }
  throw new Error('Timed out: ' + description);
}

async function connect(child) {
  let info = '';
  let failure;
  child.stderr.on('data', chunk => { info += chunk; });
  child.once('error', error => { failure = error; });
  await until(() => {
    if (failure) throw failure;
    return info.includes('DevTools listening on ws://127.0.0.1:');
  }, 'local browser started');
  const port = /DevTools listening on ws:\/\/127\.0\.0\.1:(\d+)/.exec(info)[1];
  const tabs = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json();
  const socket = new WebSocket(tabs.find(item => item.type === 'page').webSocketDebuggerUrl);
  await once(socket, 'open');
  let sequence = 0;
  const pending = new Map();
  socket.addEventListener('message', event => {
    const result = JSON.parse(event.data);
    if (pending.has(result.id)) pending.get(result.id)(result);
  });
  async function send(method, params = {}) {
    const id = ++sequence;
    let timer;
    const reply = await new Promise((resolve, reject) => {
      timer = setTimeout(() => reject(new Error('Browser request timed out: ' + method)), 8_000);
      pending.set(id, resolve);
      socket.send(JSON.stringify({ id, method, params }));
    }).finally(() => {
      clearTimeout(timer);
      pending.delete(id);
    });
    if (reply.error) throw new Error(reply.error.message);
    return reply.result;
  }
  return {
    close: () => socket.close(), send,
    async evaluate(action) {
      const outcome = await send('Runtime.evaluate', {
        expression: '(' + action.toString() + ')()', returnByValue: true, awaitPromise: true,
      });
      if (outcome.exceptionDetails) throw new Error(outcome.exceptionDetails.exception?.description ?? outcome.exceptionDetails.text);
      return outcome.result.value;
    },
  };
}

const directory = await mkdtemp(join(tmpdir(), 'stagevocab-browser-'));
const windows = process.platform === 'win32';
const server = spawn(windows ? 'py' : 'python', [
  ...(windows ? ['-3.12'] : []), '-B', '-u', '-m', 'stagevocab.web', '--port', '0',
  '--db', join(directory, 'workshop.sqlite'),
], { stdio: ['ignore', 'pipe', 'pipe'] });
let stdout = '', logs = '';
server.stdout.on('data', buffer => { stdout += buffer; });
server.stderr.on('data', buffer => { logs += buffer; });
const serverClosed = new Promise(resolve => server.once('close', resolve));
let browser, browserClosed, page;
try {
  await until(() => /StageVocab http:\/\/127\.0\.0\.1:\d+/.test(stdout), 'StageVocab HTTP service');
  const address = stdout.trim().split(' ').at(-1);
  browser = spawn(process.env.CHROMIUM_BIN ?? 'chromium', [
    '--headless', '--disable-gpu', '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1',
    '--window-size=1360,990', '--user-data-dir=' + join(directory, 'profile'), 'about:blank',
  ], { stdio: ['ignore', 'ignore', 'pipe'] });
  browserClosed = new Promise(resolve => browser.once('close', resolve));
  page = await connect(browser);
  await page.send('Page.navigate', { url: address });
  await until(() => page.evaluate(() => document.querySelector('#demos option[value="overlap"]') !== null), 'demo library');
  await page.evaluate(() => {
    document.querySelector('#demos').value = 'overlap';
    document.querySelector('#open-demo').click();
  });
  await until(() => page.evaluate(() => document.querySelector('#candidate').value === 'wing'), 'offline candidate from actual skeleton');
  await until(() => page.evaluate(() => {
    const badge = document.querySelector('#source-orientation');
    return !badge.hidden && badge.textContent.includes('画面') && badge.textContent.includes('身体');
  }), 'orientation badge explains image and body axes');
  await page.evaluate(() => document.querySelector('#evidence button').click());
  await until(() => page.evaluate(() => {
    const panel = document.querySelector('#evidence-frame');
    return !panel.hidden && panel.textContent.includes('原图 x') &&
      panel.textContent.includes('身体 x') && !document.querySelector('#evidence-orientation').hidden;
  }), 'evidence click opens original frame with both coordinate directions');
  await page.evaluate(() => {
    document.querySelector('#confirmed-word').value = 'seed';
    document.querySelector('#rationale').value = '教师根据示例语境确认';
    document.querySelector('#review-form').requestSubmit();
  });
  await until(() => page.evaluate(() => {
    const article = document.querySelector('#reviews article');
    if (!article?.textContent.includes('错例')) return false;
    [...article.querySelectorAll('button')].find(item => item.textContent === '生成并打开练习').click();
    return true;
  }), 'teacher confirmation flows to the student exercise');
  await until(() => page.evaluate(() => !document.querySelector('#student').hidden), 'practice view');
  await page.evaluate(() => {
    [...document.querySelectorAll('#answers button')].find(item => item.textContent === '开翼').click();
  });
  await until(() => page.evaluate(() => document.querySelector('#feedback').textContent.includes('再观察一次')), 'wrong answer contrast');
  await page.evaluate(() => {
    [...document.querySelectorAll('#answers button')].find(item => item.textContent === '留籽').click();
  });
  await until(() => page.evaluate(() => document.querySelector('#feedback').textContent.includes('答对了')), 'correct answer');
  await page.evaluate(() => {
    document.querySelector('#teacher-tab').click();
    document.querySelector('#classroom-open').click();
    window.desk = document.querySelector('dialog');
    window.press = label => [...desk.querySelectorAll('button')].find(item => item.textContent.trim() === label).click();
    window.setField = (label, value) => {
      const field = [...desk.querySelectorAll('label')]
        .find(item => item.firstChild?.textContent.trim() === label).querySelector('input');
      field.value = value;
      field.dispatchEvent(new Event('input', { bubbles: true }));
    };
  });
  await until(() => page.evaluate(() => desk.textContent.includes('当前源片标签')), 'source media form');
  await page.evaluate(() => {
    setField('课堂片名', '浏览器课堂试片');
    press('保存源片标签');
  });
  await until(() => page.evaluate(() => desk.textContent.includes('源片课堂标签已保存。')), 'clip labels persisted');
  await page.evaluate(() => press('录制质量'));
  await until(() => page.evaluate(() => !!desk.querySelector('svg[aria-label="采集时间分布"]')), 'actual source cadence view');
  await page.evaluate(() => {
    setField('记录人', '观察者');
    setField('逐帧说明', '看实际帧的手腕');
    press('记下当前帧');
  });
  await until(() => page.evaluate(() => desk.textContent.includes('看实际帧的手腕')), 'new original-frame remark');
  await page.evaluate(() => press('取景框核对'));
  await until(() => page.evaluate(() => !!desk.querySelector('svg[aria-label="原始骨架坐标与拍摄框"]')), 'camera diagram from actual points');
  await page.evaluate(() => {
    setField('取景宽度', '5');
    press('核对取景范围');
  });
  await until(() => page.evaluate(() => desk.textContent.includes('已按源片实际二维坐标核对取景范围。') &&
    [...desk.querySelectorAll('.class-metric')].some(item => item.textContent.includes('有点出框') && +item.querySelector('strong').textContent > 0)), 'narrow lens reveals out-of-frame joints');
  await page.evaluate(() => press('定量观察卡'));
  await until(() => page.evaluate(() => desk.textContent.includes('检查结果来自原片已有的阶段和实际指标')), 'measured rubric');
  await page.evaluate(() => press('课堂时间表'));
  await until(() => page.evaluate(() => desk.textContent.includes('已按当前试片的原始段时长核对')), 'lesson scheduling editor');
  await page.evaluate(() => {
    setField('课堂编号', 'browser-trial');
    setField('课堂主题', '课堂时序复核');
    press('保存课堂流程');
  });
  await until(() => page.evaluate(() => desk.textContent.includes('课堂流程第 1 版已保存。')), 'lesson persisted');
  await page.evaluate(() => press('教室周表'));
  await until(() => page.evaluate(() => desk.textContent.includes('课堂时序复核')), 'saved lesson visible in weekly schedule');
  await page.evaluate(() => press('课堂时序复核'));
  await until(() => page.evaluate(() => desk.textContent.includes('下载该课日历')), 'lesson and calendar from weekly view');
  const calendar = await page.evaluate(async () => {
    const link = desk.querySelector('a[href$="/browser-trial/calendar.ics"]');
    return (await fetch(link.href)).text();
  });
  assert.match(calendar, /BEGIN:VEVENT/);
  assert.match(calendar, /SUMMARY:课堂时序复核/);
  await page.evaluate(() => press('关闭课堂准备'));
  assert.equal(await page.evaluate(() => document.querySelector('#candidate').value), 'wing');

  // A camera rotated in the image plane must keep the same word judgment while
  // explaining how image axes map onto body axes, and evidence must reopen the
  // original (un-rotated) frame coordinates.
  const rotated = await page.evaluate(async () => {
    const clip = await (await fetch('/api/exemplars/wing')).json();
    const theta = 34 * Math.PI / 180, c = Math.cos(theta), s = Math.sin(theta);
    for (const frame of clip.frames) {
      for (const [name, [x, y]] of Object.entries(frame.joints)) {
        frame.joints[name] = [
          Number((50 + (x - 50) * c + (y - 35) * s).toFixed(6)),
          Number((35 - (x - 50) * s + (y - 35) * c).toFixed(6)),
        ];
      }
    }
    const saved = await fetch('/api/clips', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(clip),
    }).then(r => r.json());
    return (await fetch('/api/clips/' + saved.id)).json();
  });
  assert.equal(rotated.ranking[0].word.id, 'wing');
  assert.ok(rotated.ranking[0].distance < 0.001, 'rotated take still self-matches');
  assert.ok(Math.abs(rotated.orientation.image_tilt_deg - 34) < 0.05, 'orientation angle reported');
  assert.match(rotated.orientation.summary, /相机整体/);
  const evidence = rotated.ranking[0].evidence[0];
  assert.ok(Math.abs(evidence.source_orientation.image_tilt_deg - 34) < 0.05);
  assert.equal(evidence.reference_orientation.image_tilt_deg, 0);
  const frameInfo = await page.evaluate(async (id) => {
    const frameIndex = (await (await fetch('/api/clips/' + id)).json())
      .ranking[0].evidence[0].source[0];
    const res = await fetch('/api/classroom/clips/' + id + '/frame', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ index: frameIndex }),
    });
    return res.json();
  }, rotated.id);
  assert.ok(Math.abs(frameInfo.orientation_deg - 34) < 0.05);
  assert.ok(frameInfo.joints.every(j => Number.isFinite(j.x) && Number.isFinite(j.body_x)));
  assert.match(frameInfo.body_axes, /身体/);

  console.log('Edge passed: original candidate, teacher review, wrong and correct practice answers, source labels, exact-frame note, camera bounds, rubric, and saved weekly lesson export. Rotated camera keeps the word judgment and exposes image/body orientation evidence.');
} catch (error) {
  const view = page ? await page.evaluate(() => (document.querySelector('dialog[open]') || document.body).innerText.slice(-550)).catch(() => '') : '';
  throw new Error(error.message + '\n' + view + '\n' + logs.slice(-1700), { cause: error });
} finally {
  page?.close();
  browser?.kill();
  server.kill();
  await Promise.all([serverClosed, browserClosed]);
  await rm(directory, { recursive: true, force: true, maxRetries: 8, retryDelay: 120 });
}


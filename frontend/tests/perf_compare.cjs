// Click-to-render and browser resource timing for the isolated lkl-perf project.
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');

const base = process.env.PERF_BASE_URL || 'http://localhost:8080';
const mode = process.env.PERF_MODE || 'unknown';
const repetitions = Number(process.env.PERF_REPETITIONS || 15);

async function measure(page, buttonSelector, targetSelector, readySelector) {
  await page.evaluate(({buttonSelector,targetSelector,readySelector}) => {
    performance.clearResourceTimings();
    const button = document.querySelector(buttonSelector);
    const target = document.querySelector(targetSelector);
    if (!button || !target) throw new Error('Benchmark target missing');
    window.__perfMeasurement = new Promise((resolve,reject) => {
      let timer;
      button.addEventListener('click', () => {
        const start = performance.now();
        const observer = new MutationObserver(() => {
          if (!target.querySelector(readySelector)) return;
          observer.disconnect();
          clearTimeout(timer);
          resolve({
            ui_ms: performance.now()-start,
            resources: performance.getEntriesByType('resource')
              .filter(e => e.startTime >= start && e.name.includes('/api/'))
              .map(e => ({path:new URL(e.name).pathname,duration_ms:e.duration})),
          });
        });
        observer.observe(target,{childList:true,subtree:true});
        timer=setTimeout(()=>{observer.disconnect();reject(new Error('Render timeout'))},30000);
      },{capture:true,once:true});
    });
  },{buttonSelector,targetSelector,readySelector});
  await page.locator(buttonSelector).click();
  return page.evaluate(() => window.__perfMeasurement);
}

function isoLocal(d) {
  return new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(d);
}

(async () => {
  const browser = await chromium.launch({headless:true,channel:'msedge'});
  const context = await browser.newContext({viewport:{width:1440,height:1000}});
  const recipePage = await context.newPage();
  const adminPage = await context.newPage();
  const errors=[];
  for (const page of [recipePage,adminPage]) page.on('pageerror',e=>errors.push(e.message));
  try {
    await recipePage.goto(base+'/#recipes');
    await recipePage.locator('#recipes-list .card').first().waitFor({timeout:30000});
    await recipePage.locator('#recipe-filter [name="sort"]').selectOption('latest');

    await adminPage.goto(base+'/#beans');
    await adminPage.locator('#auth [data-login]').click();
    const dialog=adminPage.getByRole('dialog');
    await dialog.locator('[name="login_id"]').fill('admin');
    await dialog.locator('[name="password"]').fill(process.env.PERF_ADMIN_PASSWORD||'admin1234!');
    await dialog.getByRole('button',{name:'로그인',exact:true}).click();
    await dialog.waitFor({state:'hidden'});
    await adminPage.goto(base+'/#admin');
    await adminPage.locator('[data-admin-tab="stats"]').click();
    await adminPage.locator('[data-admin-list] .stat-grid').waitFor({timeout:30000});
    const today=new Date();
    const start=new Date(today.getTime()-29*86400000);
    await adminPage.locator('[data-admin-filter] [name="start_date"]').fill(isoLocal(start));
    await adminPage.locator('[data-admin-filter] [name="end_date"]').fill(isoLocal(today));

    const result={mode,repetitions,recipe:[],admin_sales_screen:[],errors};
    for (let i=0;i<repetitions;i++) {
      result.recipe.push(await measure(recipePage,'#recipe-filter button[type="submit"]','#recipes-list','.card'));
      result.admin_sales_screen.push(await measure(adminPage,'[data-admin-filter] button[type="submit"]','[data-admin-list]','.stat-grid'));
    }
    const output=process.env.PERF_OUTPUT || path.resolve(__dirname,'../test-results/perf-'+mode+'.json');
    fs.mkdirSync(path.dirname(output),{recursive:true});
    fs.writeFileSync(output,JSON.stringify(result,null,2));
    console.log(JSON.stringify({mode,repetitions,output,errors}));
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});

// Supplemental 20-concurrent-request API benchmark for lkl-perf.
const fs=require('node:fs');
const path=require('node:path');
const {performance}=require('node:perf_hooks');
const base=process.env.PERF_BASE_URL||'http://localhost:8080';
const mode=process.env.PERF_MODE||'unknown';
const waves=Number(process.env.PERF_WAVES||5);
const today=new Date();
const iso=d=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(d);
const start=iso(new Date(today.getTime()-29*86400000));
const end=iso(today);

async function timed(url,headers={}) {
  const t=performance.now();
  const response=await fetch(url,{headers});
  const body=await response.json();
  if(!response.ok) throw new Error(`${response.status}: ${JSON.stringify(body)}`);
  return performance.now()-t;
}

(async()=>{
  const login=await fetch(base+'/api/auth/login',{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({login_id:'admin',password:process.env.PERF_ADMIN_PASSWORD||'admin1234!'})
  });
  if(!login.ok) throw new Error('Admin login failed: '+login.status);
  const cookie=login.headers.get('set-cookie').split(';')[0];
  const targets={
    recipe: {url:base+'/api/recipes?sort=latest&limit=12&offset=0',headers:{}},
    sales: {url:base+`/api/admin/stats/sales?start_date=${start}&end_date=${end}`,headers:{Cookie:cookie}},
  };
  const result={mode,waves,concurrent:20,samples_ms:{recipe:[],sales:[]}};
  for(const [name,target] of Object.entries(targets)) {
    for(let w=0;w<waves;w++) {
      const durations=await Promise.all(Array.from({length:20},()=>timed(target.url,target.headers)));
      result.samples_ms[name].push(...durations);
    }
  }
  const output=process.env.PERF_OUTPUT||path.resolve(__dirname,`../test-results/perf-load-${mode}.json`);
  fs.mkdirSync(path.dirname(output),{recursive:true});
  fs.writeFileSync(output,JSON.stringify(result,null,2));
  console.log(JSON.stringify({mode,waves,output}));
})().catch(e=>{console.error(e);process.exitCode=1});

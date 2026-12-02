const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto'), z=require('node:zlib');
const [root, scan, ...runs]=process.argv.slice(2);
if(!root || !scan) throw Error('Usage: node reduce.cjs RUN_ROOT SCAN_DIRECTORY [RUN ...]');
const requested=runs.map(Number);
const rows=JSON.parse(fs.readFileSync(path.join(scan,'results.json'),'utf8')).filter(m=>!requested.length||requested.includes(m.run));
const median=a=>a.length%2?a[(a.length-1)/2]:(a[a.length/2-1]+a[a.length/2])/2;
function core(a){
 const ordered=[...a].sort((x,y)=>x-y);const p=median(ordered),d=median(a.map(x=>Math.abs(x-p)).sort((x,y)=>x-y)),cut=4*Math.max(1,1.4826*d);
 let n=0,s=0,q=0;for(const x of a)if(Math.abs(x-p)<=cut){n++;s+=x;q+=x*x}
 return {mu:s/n,sigma:Math.sqrt(Math.max(0,q/n-(s/n)**2)),n}
}
function reduce(m){
 const dir=path.join(root,'JanusHeadless_Run'+m.run);
 const b=fs.readFileSync(path.join(dir,'DataFiles','Run'+m.run+'_list.csv'));
 const sha=crypto.createHash('sha256').update(b).digest('hex');
 if(sha!==m.sha256 || !m.confirmed_hv_off)throw Error('provenance '+m.run);
 const config=fs.readFileSync(path.join(dir,'Janus_Config.txt'),'utf8').split(/\r?\n/).filter(x=>/^\s*(TD_CoarseThreshold|TD_FineThreshold|TriggerLogic|MajorityLevel|BunchTrgSource|PtrgPeriod)\s+/i.test(x));
 let header=false, n=0, rows=0, prior=null, mask=0n, railEvent=[0,0], flags=[false,false]; const seen=new Set();
 const h=Array.from({length:64},()=>Array(128).fill(0)), low=Array(64).fill(0), hi=Array(64).fill(0), max=Array(64).fill(-1);
 const tail=Array.from({length:64},()=>({code:-1,ids:[],otherN:0,otherMin:Infinity,otherMax:-Infinity})); const eventTail=[new Set(),new Set()]; const ped=m.trigger_source==='PTRG'?Array.from({length:64},()=>[]):null;
 function endEvent(){if(prior===null)return;if(mask!==0xffffffffffffffffn)throw Error('incomplete channel group '+m.run); n++; for(let g=0;g<2;g++)railEvent[g]+=Number(flags[g]);}
 for(const line of b.toString('utf8').split(/\r?\n/)){
  if(!header){if(line.startsWith('TStamp_us,Trg_Id,Board_Id,Num_Chs,ChannelMask,CH_Id,DataType,PHA_LG,PHA_HG'))header=true;continue;}
  if(!line||line.startsWith('//'))continue;
  const f=line.split(',');const tr=f[1], c=Number(f[5]), lg=Number(f[7]), hg=Number(f[8]);
  if(f.length!==9 || Number(f[2])!==0 || !Number.isInteger(c)|| c<0 || c>=64 || ![lg,hg].every(x=>Number.isInteger(x)&&x>=0&&x<=8191))throw Error('bad row '+m.run+' '+line);
  if(tr!==prior){endEvent();if(seen.has(tr))throw Error('noncontiguous trigger');seen.add(tr);prior=tr;mask=0n;flags=[false,false];}
  const bit=1n<<BigInt(c);if(mask&bit)throw Error('duplicate channel '+m.run);mask|=bit;rows++;
  if(c>=32)continue;
  for(const [g,x] of [hg,lg].entries()){const i=g*32+c;if(ped)ped[i].push(x);else h[i][x>>6]++; if(x===0)low[i]++;if(x===8191){hi[i]++;flags[g]=true;eventTail[g].add(n)};max[i]=Math.max(max[i],x); if(!ped&&x>=7800&&x>=tail[i].code){if(x>tail[i].code)tail[i]={code:x,ids:[],otherN:0,otherMin:Infinity,otherMax:-Infinity}; const t=tail[i], other=g===0?lg:hg;t.ids.push(n);if(other<8191){t.otherN++;t.otherMin=Math.min(t.otherMin,other);t.otherMax=Math.max(t.otherMax,other)}}}
 }
 endEvent();
 if((!header&&n!==0)||n!==m.saved_complete_triggers||rows!==n*64)throw Error('wrong event count '+m.run+': '+n);
 const pcs=ped?ped.map(core):null;const ptrigTail=pcs?[5,10,100].map(k=>{const q=ped.map((a,i)=>a.map(x=>x>pcs[i].mu+(k===100?k:k*pcs[i].sigma)));const one=[],two=[],perChannel=q.map(a=>a.reduce((x,y)=>x+Number(y),0));for(let g=0;g<2;g++){let a=0,b=0;for(let j=0;j<n;j++){let count=0;for(let c=0;c<32;c++)if(q[32*g+c][j])count++;if(count>=1)a++;if(count>=2)b++;}one.push(a);two.push(b);}return {threshold:k===100?"100_ADC":k+"_sigma",one,two,perChannel};}):null; const plateau=tail.map((t,i)=>{const ok=t.otherN>=5&&t.otherMax-t.otherMin>=256;if(ok&&t.code!==8191){h[i][t.code>>6]-=t.ids.length;for(const k of t.ids)eventTail[i>>5].add(k)}else if(t.code===8191)h[i][127]-=hi[i];return ok?t.code:null}); const clip=plateau.map((c,i)=>c===null||c===8191?hi[i]:tail[i].ids.length); return {plateau,clip,clipEvents:eventTail.map(x=>x.size),run:m.run,v:m.bias_setpoint_v,hg:m.hg_gain,lg:m.lg_gain,trigger_source:m.trigger_source,n,time:m.native_elapsed_s,rate:m.native_tlogic_hz??null,sha256:sha,config,ped:pcs,ptrigTail,ptrigHist:ped?ped.map(a=>{const h=Array(257).fill(0);for(const x of a)h[Math.min(x,256)]++;return h}):null,hist:ped?null:h,lo:low,hi,max,railEvent}
}
const out=rows.map(reduce);if(process.env.JANUS_REDUCE_SUMMARY==='1')console.log(JSON.stringify(out.map(({run,v,n,max,config,ped,hi})=>({run,v,n,maxHG:Math.max(...max.slice(0,32)),maxLG:Math.max(...max.slice(32)),hi:hi.reduce((a,b)=>a+b,0),config,sigma0:ped?.[0]?.sigma}))));else console.log(z.gzipSync(JSON.stringify(out)).toString('base64'));

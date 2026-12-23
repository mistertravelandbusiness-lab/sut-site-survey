/* Test jsdom : suppression définitive admin + vérification du bucket. */
const {JSDOM,VirtualConsole}=require('jsdom');
const fs=require('fs'),path=require('path'),assert=require('assert');
const delay=ms=>new Promise(r=>setTimeout(r,ms));

const bucket=new Set(['u1/LOC-1/pano-123.jpg','u1/LOC-1/acces-456.jpg','u1/LOC-1/orphelin-999.jpg']);
let removedCalls=[];

const state={reports:[{id:'r1',user_id:'u1',locality_id:'LOC-1',photo_slots:['pano|u1/LOC-1/pano-123.jpg','acces|u1/LOC-1/acces-456.jpg']}]};

function createClient(){
 let logged=null;
 function query(table){
  let count=false;
  const q={select(){return q;},eq(){return q;},order(){return q;},not(){return q;},update(){return q;},upsert(){return q;},insert(){return q;},
   single(){return Promise.resolve({data:null,error:null});},
   then(res,rej){return Promise.resolve(result(table)).then(res,rej);}};
  return q;
 }
 function result(table){
  if(table==='sut_app_control')return {data:{enabled:true},error:null};
  if(table==='rapports')return {data:state.reports,error:null,count:0};
  return {data:[],error:null,count:0};
 }
 return {
  auth:{getSession:async()=>({data:{session:{user:{id:'admin-id',email:'admin@sut-users.app'}}}}),
        signInWithPassword:async()=>{logged={id:'admin-id'};return {data:{user:logged},error:null};},
        signOut:async()=>({error:null}),signUp:async()=>({data:{},error:{message:'x'}})},
  from:query,
  rpc:async(name)=>{
    if(name==='get_profile')return {data:{id:'admin-id',username:'admin',role:'admin'},error:null};
    if(name==='hard_delete_rapport'){state.reports=[];return {data:true,error:null};}
    return {data:true,error:null};
  },
  channel(){return {on(){return this;},subscribe(){return this;}};},removeChannel(){},
  storage:{from(){return {
    getPublicUrl:p=>({data:{publicUrl:'https://x/'+p}}),
    async remove(paths){removedCalls.push(paths.slice());paths.forEach(p=>bucket.delete(p));return {data:paths,error:null};},
    async list(folder){const pre=folder?folder+'/':'';const out=[];
      const seen=new Set();
      for(const f of bucket){ if(!f.startsWith(pre))continue; const rest=f.slice(pre.length); const seg=rest.split('/')[0];
        if(rest.includes('/')){ if(!seen.has(seg)){seen.add(seg);out.push({name:seg,id:null});} } else out.push({name:seg,id:'x'}); }
      return {data:out,error:null};}
  };}}
 };
}

(async()=>{
 const errors=[],vc=new VirtualConsole();vc.on('jsdomError',e=>errors.push(e.message));
 const dom=new JSDOM('<!doctype html><html><body><div id="splash"></div><main id="app"></main><div id="toast"></div></body></html>',
   {url:'https://appassets.androidplatform.net/assets/www/index.html',runScripts:'dangerously',pretendToBeVisual:true,virtualConsole:vc});
 const w=dom.window;w.scrollTo=()=>{};w.__SUPABASE_URL='https://t.invalid';w.__SUPABASE_ANON='anon';w.__APP_ROLE='admin';
 w.supabase={createClient:()=>createClient()};
 const names=['fields.js','ui.js','photos.js','app.js','report.js','export.js','admin.js','access-control.js'];
 const code=names.map(n=>fs.readFileSync(path.join('admin-app','js',n),'utf8')).join('\n;\n')+'\n;boot();';
 const sc=w.document.createElement('script');sc.textContent=code;w.document.body.appendChild(sc);await delay(120);

 // (session déjà ouverte par le mock : getSession renvoie un admin)
 await delay(200);

 // état simulé
 w.eval(`ALL_REPORTS=[{id:'r1',locality_id:'LOC-1',photo_slots:{pano:'u1/LOC-1/pano-123.jpg',acces:'u1/LOC-1/acces-456.jpg'}}]`);

 // 1) suppression définitive : les 2 photos doivent disparaître du bucket
 w.eval(`(async()=>{ window.__dlg=async()=>true; confirmDialog=async()=>true; await hardDeleteReport('r1','LOC-1'); })()`);
 await delay(300);
 assert(!bucket.has('u1/LOC-1/pano-123.jpg') && !bucket.has('u1/LOC-1/acces-456.jpg'),'photos non supprimées du bucket');
 const toastTxt=w.document.getElementById('toast').textContent;
 assert(/2 photo\(s\) effacée\(s\) du bucket/.test(toastTxt),'message de confirmation absent: '+toastTxt);
 assert(!w.eval('ALL_REPORTS.length'),'rapport encore listé');

 // 2) purge des orphelins : seul orphelin-999.jpg doit partir
 w.eval(`(async()=>{ await purgeOrphanPhotos(); })()`);
 await delay(400);
 assert(!bucket.has('u1/LOC-1/orphelin-999.jpg'),'orphelin non purgé');
 assert.deepStrictEqual(errors,[],'erreurs JS: '+errors.join(' | '));
 console.log('Test suppression admin OK : photos retirées + vérifiées, orphelins purgés.');
 dom.window.close();
})().catch(e=>{console.error(e.stack||e);process.exit(1)});

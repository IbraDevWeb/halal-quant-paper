/* Development smoke test for the dashboard's JS logic in a mocked DOM.
   Does NOT validate visual rendering or real browser events. Node optional. */
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(require('node:path').join(__dirname,'../docs/index.html'),'utf8');
const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const payload=html.match(/id="hq-data" type="application\/json">([\s\S]*?)<\/script>/)[1];
const fakeContext=new Proxy({createLinearGradient:()=>({addColorStop(){}})},{get:(target,key)=>target[key]||(()=>{}),set:(target,key,val)=>(target[key]=val,true)});
function el(id,dataset={}){
  return {id,dataset,value:'',hidden:false,disabled:false,innerHTML:'',textContent:'',style:{},className:'',
    classList:{toggle(){}},addEventListener(){},setAttribute(){},removeAttribute(){},getBoundingClientRect:()=>({width:700,height:265}),
    getContext:()=>fakeContext,querySelectorAll:()=>[],scrollIntoView(){},offsetWidth:100,clientWidth:700};
}
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(x=>x[1]),elements=Object.fromEntries(ids.map(i=>[i,el(i)]));
const views=['overview','collection','conformity','history','journal','system'].map(i=>elements[i]);
const nav=views.map(e=>el('nav-'+e.id,{tab:e.id}));
elements['hq-data'].textContent=payload;
elements['asset-filter'].value='ALL';elements['event-type'].value='ALL';elements.case.value='base';elements['run-case'].value='base';
elements['profile-tabs'].querySelectorAll=()=>['P','E','D','B'].map(profile=>el('p'+profile,{profile}));
elements['chart-tabs'].querySelectorAll=()=>['nav','twr'].map(chart=>el(chart,{chart}));
const document={documentElement:{dataset:{}},getElementById:id=>elements[id],querySelector:()=>({content:'STATIC_PREVIEW'}),querySelectorAll:s=>s==='.view'?views:s==='nav button'?nav:[],addEventListener(){},createElement:()=>({...el('download'),click(){},remove(){}}),body:{appendChild(){}}};
const themeStore=new Map();
const getComputedStyle=()=>({getPropertyValue:()=> '#34564b'});
const localStorage={getItem:k=>themeStore.get(k)||null,setItem:(k,v)=>themeStore.set(k,v)};
let c=vm.createContext({document,getComputedStyle,localStorage,window:{addEventListener(){},scrollTo(){}},location:{protocol:'https:'},devicePixelRatio:1,console,Blob,URL,setTimeout,fetch:()=>{throw Error('offline preview attempted fetch')}});
vm.runInContext(script,c);
const run=s=>vm.runInContext(s,c);
assert.match(elements.metrics.innerHTML,/2\s*761,32/);
assert.equal(document.documentElement.dataset.theme,'light');
assert.equal(elements['theme-toggle'].textContent,'Mode nuit');
elements['theme-toggle'].onclick();
assert.equal(document.documentElement.dataset.theme,'dark');
assert.equal(themeStore.get('hq.theme'),'dark');
assert.equal(elements['theme-toggle'].textContent,'Mode clair');
elements['theme-toggle'].onclick();
assert.equal(document.documentElement.dataset.theme,'light');
assert.match(elements['reference-date'].textContent,/22 décembre 2026/);
assert.match(elements.comparison.innerHTML,/Dynamique/);
run("state.case='stress';state.profile='D';renderOverview()");
assert.match(elements.metrics.innerHTML,/-29,54/);
run("state.chart='twr';renderOverview()");
assert.match(elements['chart-title'].textContent,/TWR/);
run("tab('collection')");assert.equal((elements['collection-filings'].innerHTML.match(/<tr>/g)||[]).length,4);assert.equal((elements['collection-assets'].innerHTML.match(/<tr>/g)||[]).length,7);assert.equal(elements['collection-refresh'].disabled,true);
run("tab('conformity')");assert.equal((elements['asset-table'].innerHTML.match(/<tr>/g)||[]).length,7);
elements['asset-filter'].value='ETF';run('renderAssets()');assert.equal((elements['asset-table'].innerHTML.match(/<tr>/g)||[]).length,3);
assert.match(elements['etf-catalog'].innerHTML,/IUSD/);assert.match(elements['etf-catalog'].innerHTML,/HIWS/);assert.match(elements['etf-catalog'].innerHTML,/ISDU/);assert.match(elements['etf-catalog'].innerHTML,/2026-01-13/);assert.match(elements['etf-catalog'].innerHTML,/2026-04-22/);assert.match(elements['etf-catalog'].innerHTML,/Avis signé/);assert.match(elements['etf-dossier'].href,/DOSSIER_QUALIFICATION_ETF.md/);
assert.match(elements['market-quality'].innerHTML,/253/);
run("tab('history')");assert.match(elements['annual-table'].innerHTML,/Données locales uniquement/);assert.equal(elements['export-annual'].disabled,true);assert.equal(elements['annual-visual'].hidden,true);
run("tab('journal')");elements['event-type'].value='TRADE';run("renderJournal()");assert.match(elements['event-table'].innerHTML,/Trade fictif/);
run("tab('system')");assert.equal(elements.run.disabled,true);assert.equal(elements.backup.disabled,true);assert.match(elements['research-tasks'].innerHTML,/Bloqué/);
assert.match(run("csv([['a','b'],['x','1']])"),/"x";"1"/);
console.log('JavaScript : navigation, graphiques (canvas simulé), filtres, export CSV et garde statique OK.');

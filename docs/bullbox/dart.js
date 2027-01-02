/* Bull Box 'DART 실적'(#dart). 자료는 tools/bull_dart.py 가 만든 ../data/bull_dart.enc, 금액은 모두 원·석 달치.
   index.html 이 dartView(상자, 자료, {el,btn,link,sv}) 로 부른다. 이 화면만 Bull Box 메뉴를 감추고 전체 화면을 쓴다. */
{
const CSS=`
@font-face{font-family:Pretendard;font-weight:400;font-display:swap;src:url(fonts/Pretendard-Regular.subset.woff2) format("woff2")}
@font-face{font-family:Pretendard;font-weight:700;font-display:swap;src:url(fonts/Pretendard-Bold.subset.woff2) format("woff2")}
body.dt-on>header,body.dt-on #nav,body.dt-on .bar1,body.dt-on #foot{display:none}body.dt-on .layout{display:block;min-height:0}body.dt-on main{padding:0;max-width:none}
.dt{--i:#0a0a0a;--m:#66655f;--l:#d9d9d5;--u:#d63a26;--d:#1f5fbf;--p:#a8651a;color-scheme:light;font:14px/1.5 Pretendard,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;color:var(--i);background:#f2f2f0;display:grid;grid-template-columns:210px minmax(0,1fr);min-height:100vh;font-variant-numeric:tabular-nums}
.dt button{font:inherit;color:inherit;border-radius:0}.dt a{color:inherit}.dt :focus-visible{outline:2px solid var(--d);outline-offset:1px}
.dt .strip{background:#0a0a0a;color:#fff;display:flex;flex-direction:column;padding:20px 0 14px}.dt .strip h2{font-size:19px;letter-spacing:.02em;padding:0 20px 18px}
.dt .strip button{display:block;width:100%;text-align:left;border:0;background:none;padding:10px 20px;color:#c9c9c4}.dt .strip button b{display:block;font-size:15px}.dt .strip button span{font-size:12.5px;color:#96968f}
.dt .strip button:hover{background:#1c1c1b}.dt .strip [aria-current],.dt .strip [aria-current]:hover{background:#fff;color:#0a0a0a}.dt .strip [aria-current] span{color:#66655f}.dt .strip .bk{margin-top:auto;padding:10px 20px;font-size:13px;color:#c9c9c4;text-decoration:none}.dt .strip .bk:hover{color:#fff}
.dt .body{min-width:0;padding:12px 18px 14px;display:grid;gap:10px;grid-template-rows:auto auto minmax(0,1.02fr) minmax(0,1fr)}
.dt .top{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center}.dt select{font:inherit;min-height:34px;padding:2px 10px;border:1px solid var(--l);border-radius:0;background:#fff;color:inherit}
.dt .top button{min-width:44px;min-height:34px;border:1px solid var(--l);background:#fff}.dt .top [aria-pressed=true]{background:#fbe3df;border-color:var(--u);color:#a82613;font-weight:700}.dt .top button:disabled{color:#b5b5af;background:#ececea;cursor:not-allowed}.dt .top p{color:var(--m);font-size:13px;margin-left:8px}.dt .top p:last-child{margin-left:auto}
.dt .box{background:#fff;border:1px solid var(--l);padding:12px 16px;min-width:0;min-height:0}.dt h3{font-size:15px}.dt .kp,.dt .two{display:grid;gap:10px;min-height:0}.dt .kp{grid-template-columns:repeat(4,minmax(0,1fr))}.dt .two{grid-template-columns:repeat(2,minmax(0,1fr))}
.dt .kp h3{color:var(--m);font-weight:400;font-size:13.5px}.dt .kp .big{font-size:29px;font-weight:700;line-height:1.25;display:block}.dt .kp p{font-size:13px;color:var(--m);display:flex;flex-wrap:wrap;gap:0 12px;justify-content:space-between}.dt .kp p b{font-size:14.5px}
.dt .up{color:var(--u)}.dt .dn{color:var(--d)}
.dt .hd{display:flex;flex-wrap:wrap;gap:2px 14px;align-items:baseline}.dt .hd>:nth-child(2){margin-left:auto}.dt .hd .k{display:flex;flex-wrap:wrap;gap:2px 14px;font-size:13px}.dt .k i{display:inline-block;width:16px;border-top:2.5px solid;vertical-align:middle;margin-right:6px}
.dt .tr{display:flex;flex-direction:column}.dt .tr .in{flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr) 104px;gap:10px}.dt .ch{position:relative;min-height:0;min-width:0}.dt .ch svg{position:absolute;inset:0;width:100%;height:100%}.dt svg text{font-size:12px;fill:var(--m)}.dt svg text.v{font-weight:700;font-size:13px;fill:var(--i);paint-order:stroke;stroke:#fff;stroke-width:3px}
.dt .pick{align-self:center}.dt .pick button{display:block;width:100%;text-align:left;border:1px solid var(--l);margin-top:-1px;background:#fff;min-height:33px;padding:3px 9px;font-size:13px;color:var(--m)}.dt .pick [aria-pressed=true]{color:var(--i);font-weight:700;background:#f2f2f0;border-left:4px solid var(--c)}.dt .pick button:disabled{color:#b5b5af;cursor:not-allowed}.dt .pick button:last-child{margin-top:8px}
.dt .br{overflow:auto}.dt .br>p{font-size:15px;font-weight:700;margin:8px 0 6px}.dt .br ul{list-style:none}.dt .br li{display:grid;grid-template-columns:20px minmax(0,1fr);padding:7px 0;border-top:1px solid #ecece9}.dt .br li a{color:var(--m);font-size:12.5px;white-space:nowrap}.dt .br .no{font-weight:400;color:var(--m);font-size:14px}
.dt .br dl{border-top:1px solid var(--l);padding-top:7px;display:grid;grid-template-columns:5.6em minmax(0,1fr);gap:4px 8px;font-size:13.5px}.dt .br dt{color:var(--m)}
.dt .pl{display:flex;flex-direction:column}.dt table{width:100%;border-collapse:collapse;flex:1;font-size:13.5px}.dt th,.dt td{text-align:right;padding:1px 6px;border-top:1px solid #ecece9;white-space:nowrap}.dt thead th{border:0;color:var(--m);font-weight:400;font-size:12.5px}.dt tr>:first-child{text-align:left;padding-left:0}.dt tbody th{font-weight:400}.dt .sum>*{font-weight:700;background:#f7f7f5}.dt .nt{font-size:12.5px;color:var(--m);margin-top:5px;line-height:1.45}
.dt .wf{display:flex;flex-direction:column}.dt .wf .ch{flex:1}.dt .wf .hd button{min-height:30px;padding:2px 12px;border:1px solid var(--i);background:#fff;font-size:13px}.dt .wf .hd button:hover{background:#f2f2f0}
.dt dialog{margin:0 0 0 auto;height:100vh;max-height:none;width:min(440px,100vw);border:0;border-left:1px solid var(--i);padding:20px 22px;background:#fff;color:inherit;overflow:auto}.dt dialog::backdrop{background:rgba(10,10,10,.25)}.dt dialog .hd button{border:1px solid var(--l);background:#fff;min-height:34px;padding:2px 14px}.dt dialog section{border-top:1px solid var(--l);padding:12px 0}.dt dialog section:first-of-type{margin-top:14px}.dt dialog section b{display:block;font-size:18px}.dt dialog section p{color:var(--m);font-size:13.5px}
@media(min-width:1200px){.dt{height:100vh;min-height:800px}.dt .strip{overflow:auto}}
@media(max-width:1199px){.dt .body{grid-template-rows:none}.dt .two{grid-template-columns:minmax(0,1fr)}.dt .kp{grid-template-columns:repeat(2,minmax(0,1fr))}.dt .ch{min-height:280px}}
@media(max-width:760px){.dt{display:block}.dt .strip{flex-direction:row;overflow-x:auto;padding:0;position:sticky;top:0;z-index:5;align-items:stretch;scrollbar-width:none}.dt .strip h2{display:none}.dt .strip button{width:auto;white-space:nowrap;padding:8px 14px;min-height:52px}.dt .strip .bk{margin:0;order:-1;white-space:nowrap;display:flex;align-items:center;padding:0 14px}
.dt .body{padding:10px 12px 24px}.dt .kp{grid-template-columns:minmax(0,1fr)}.dt .tr .in{grid-template-columns:minmax(0,1fr)}.dt .pick{display:flex;flex-wrap:wrap;gap:6px}.dt .pick button,.dt .pick button:last-child{width:auto;min-height:44px;margin:0;padding:4px 12px}.dt select,.dt .top button{min-height:44px;font-size:16px}.dt .top p:last-child{margin-left:8px}.dt .wf .hd button,.dt dialog .hd button{min-height:44px}.dt .box{padding:12px}.dt td:nth-child(3),.dt td:nth-child(5),.dt th:nth-child(3),.dt th:nth-child(5){display:none}.dt th,.dt td{padding:5px 4px;font-size:13px}.dt .br li a{display:inline-block;min-height:28px}}
`;
const NM={rev:'매출',cogs:'매출원가',sga:'판관비',opex:'영업비용',op:'영업이익',pre:'세전이익',net:'순이익'},COL=['#0a0a0a','#2f7d6b','#6b4fa0'];
const MINUS='−',has=x=>x!=null;
/* 195.3조, 5.75조, 7,819억. 1억 미만은 백만 단위 */
const amt=v=>{if(!has(v))return '–';const a=Math.abs(v),s=v<0?MINUS:'';return a>=99995e7?s+(a/1e12).toFixed(a>=99995e8?1:2)+'조':a>=1e8?s+Math.round(a/1e8).toLocaleString()+'억':a?s+Math.round(a/1e6)+'백만':'0'};
const sg=v=>has(v)?(v>0?'+':'')+amt(v):'–',pct=(x,k=1)=>has(x)&&isFinite(x)?(x<0?MINUS:'')+Math.abs(x*100).toFixed(k)+'%':'–',cls=v=>v>0?'up':v<0?'dn':'';
/* 작년보다 얼마나 달라졌나. 적자가 끼면 %가 뜻이 없어 말로 적는다 */
function chg(a,b){
 if(!has(a)||!has(b))return['비교할 값 없음',0];
 if(b<0)return a>=0?['흑자 전환',1]:a<b?['적자 확대',-1]:a>b?['적자 축소',1]:['같음',0];
 if(a<0)return['적자 전환',-1];if(!b)return['비교 불가',0];
 const r=a/b;if(Math.abs(r-1)<5e-4)return['0.0%',0];return r>3?[r.toFixed(1)+'배',1]:[(r>1?'+':'')+pct(r-1),Math.sign(r-1)]}
const josa=(w,a,b)=>{const c=w.charCodeAt(w.length-1)-44032;return w+(c>=0&&c%28?a:b)};
const turn=(k,a,b)=>{const [t,s]=chg(a,b),n=josa(NM[k],'은','는');return /배$/.test(t)?n+' '+t+'로 늘었':/%$/.test(t)?n+' '+(s?t.replace(/^[+−]/,'')+(s>0?' 늘었':' 줄었'):'거의 같았'):/전환|확대|축소/.test(t)?n+' '+t.replace(' ','로 ').replace('적자로 확대','적자가 커졌').replace('적자로 축소','적자가 줄었').replace('전환','돌아섰'):''};
function sayYoY(f,i){
 const L=['rev','op','net'].map(k=>[k,f.v[k][i],f.v[k][i-4]]).filter(x=>has(x[1])&&has(x[2])),d=x=>chg(x[1],x[2])[1];if(!L.length)return '1년 전과 비교할 숫자가 없어요.';
 const q=x=>x[1]/x[2]-1;let s='';L.forEach((x,j)=>{const t=turn(...x),nx=L[j+1];if(j===1&&d(x)&&d(x)===d(L[0])&&x[2]>0&&Math.abs(q(x))>Math.abs(q(L[0]))*1.5)s+=' '+t.replace(/(은|는) /,'$1 그보다 더 크게 ');else s+=j?(d(x)===d(L[j-1])?(j===L.length-1&&L.length>2?' '+t.replace(/(은|는) /,'도 '):' '+t):' 하지만 '+t):t;s+=nx&&!j&&d(nx)===d(x)?'고,':'어요.'});
 return s}
const P=p=>[+p.slice(0,4),+p[5]],end=p=>{const [y,q]=P(p);return Date.UTC(y,q*3,0)},lab=p=>p.slice(2,4)+'.'+p[5]+'Q',ko=p=>p.slice(0,4)+'년 '+p[5]+'분기';
const st={c:'',p:'',m:['op'],px:true};
window.dartView=(root,D,{el,btn,link,sv})=>{
 if(!document.getElementById('dtcss')){const s=el('style','',CSS);s.id='dtcss';document.head.append(s)}
 const f=D.firms.find(x=>x.c===st.c)||D.firms[0];st.c=f.c;const ok=f.q.slice(-8).filter(p=>has(f.v.op[f.q.indexOf(p)])||has(f.v.rev[f.q.indexOf(p)]));if(!ok.includes(st.p))st.p=ok.at(-1);
 const again=sel=>{dartView(root,D,{el,btn,link,sv});root.querySelector(sel)?.focus()};
 const i=f.q.indexOf(st.p),V=k=>f.v[k][i],Y=k=>f.v[k][i-4],w=el('div','dt');
 if(!ok.length){root.replaceChildren(el('p','stat','받은 실적이 없습니다.'));return}
 /* 왼쪽 띠 */
 const nav=el('div','strip');nav.setAttribute('role','navigation');nav.setAttribute('aria-label','관심 기업');nav.append(el('h2','','MY DART'));
 for(const x of D.firms){const b=btn('',()=>{st.c=x.c;again('.strip [aria-current]')},'');b.append(el('b','',x.n),el('span','',x.c));if(x===f)b.setAttribute('aria-current','true');nav.append(b)}
 const bk=el('a','bk','← Bull Box');bk.href='#market';nav.append(bk);
 /* 기간 */
 const top=el('div','top'),[y,q]=P(st.p),ys=[...new Set(ok.map(p=>P(p)[0]))],sel=el('select');sel.setAttribute('aria-label','연도');
 for(const v of ys){const o=el('option','',v+'년');o.value=v;sel.append(o)}sel.value=y;
 sel.addEventListener('change',()=>{const n=+sel.value;st.p=ok.includes(n+'Q'+q)?n+'Q'+q:ok.filter(p=>P(p)[0]===n).at(-1);again('.top select')});top.append(sel);
 for(const k of [1,2,3,4]){const p=y+'Q'+k,b=btn('Q'+k,()=>{st.p=p;again('.top [aria-pressed=true]')},'');b.setAttribute('aria-pressed',k===q);if(!ok.includes(p)){b.disabled=true;b.title='볼 수 있는 실적이 없는 분기'}top.append(b)}
 top.append(el('p','',lab(st.p)+'와 1년 전 '+lab(f.q[i-4])+' 비교, 연결 기준 석 달치'),el('p','',D.made+' 수집'));
 /* 카드 */
 const kp=el('div','kp'),c0=el('section','box'),h0=el('p');c0.append(el('h3','',f.c),el('span','big',f.n));
 if(f.ann[st.p])h0.append(el('span','',f.ann[st.p][0].replaceAll('-','.')+' 발표'));if(f.no[st.p])h0.append(link('https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+f.no[st.p],'DART 보고서 ↗'));c0.append(h0);kp.append(c0);
 for(const k of ['rev','op','net']){const c=el('section','box'),p=el('p'),[t,s]=chg(V(k),Y(k)),r=has(V(k))&&V('rev')?V(k)/V('rev'):null;
  p.append(el('span','','작년 '+amt(Y(k))+(k==='rev'?'':', '+(k==='op'?'영업이익률 ':'순이익률 ')+pct(r))),el('b',cls(s),t));c.append(el('h3','',NM[k]),el('span','big',amt(V(k))),p);kp.append(c)}
 /* 트렌드 */
 const tr=el('section','box tr'),hd=el('div','hd'),key=el('div','k'),inn=el('div','in'),ch=el('div','ch'),pk=el('div','pick');pk.setAttribute('role','group');pk.setAttribute('aria-label','그래프에 겹칠 지표');
 const avail=Object.keys(NM).filter(k=>f.v[k].some(has));let M=st.m.filter(k=>avail.includes(k));if(!M.length)M=['op'];
 M.forEach((k,j)=>{const s=el('span'),n=el('i');n.style.borderColor=COL[j];s.append(n,NM[k]+' ',el('b','',amt(V(k))));key.append(s)});
 const lastPx=f.px.at(-1);if(st.px&&lastPx){const s=el('span'),n=el('i');n.style.borderColor='var(--p)';s.append(n,'최근 주가 ',el('b','',lastPx[1].toLocaleString()+'원'));key.append(s)}
 for(const k of avail){const on=M.includes(k),b=btn(NM[k],()=>{st.m=on?M.filter(x=>x!==k):[...M,k];if(!st.m.length)st.m=[k];again(`.pick [data-k=${k}]`)},'');b.dataset.k=k;b.setAttribute('aria-pressed',on);if(on)b.style.setProperty('--c',COL[M.indexOf(k)]);else if(M.length>2){b.disabled=true;b.title='세 개까지 고를 수 있습니다'}pk.append(b)}
 {const b=btn('주가',()=>{st.px=!st.px;again('.pick [data-k=px]')},'');b.dataset.k='px';b.setAttribute('aria-pressed',st.px);b.style.setProperty('--c','var(--p)');pk.append(b)}
 hd.append(el('h3','','지표별 분기 트렌드'),key);inn.append(ch,pk);tr.append(hd,inn);
 const ticks=(lo,hi,n)=>{if(hi===lo)hi=lo+1;const raw=(hi-lo)/n,m=10**Math.floor(Math.log10(raw)),s=[1,2,2.5,5,10].map(x=>x*m).find(x=>x>=raw-1e-9),a=[];for(let v=Math.floor(lo/s)*s;v<hi+s*.999;v+=s)a.push(v);return a};
 const fit=(box,draw)=>{let W=0,H=0;new ResizeObserver(()=>{const r=box.getBoundingClientRect();if(!r.width||Math.abs(r.width-W)<1&&Math.abs(r.height-H)<1)return;W=r.width;H=r.height;const s=sv('svg',{viewBox:`0 0 ${W} ${H}`,role:'img'});draw(s,W,H);box.replaceChildren(s)}).observe(box)};
 fit(ch,(s,W,H)=>{
  s.setAttribute('aria-label','최근 12개 분기 '+M.map(k=>NM[k]+' '+f.q.map((p,j)=>lab(p)+' '+amt(f.v[k][j])).join(', ')).join('. '));
  const px=st.px?f.px:[],x0=end(f.q[0])-86400e3*50,x1=Math.max(end(f.q.at(-1))+86400e3*25,px.length?Date.parse(px.at(-1)[0]):0),l=60,r=px.length?58:12,T=18,B=H-22,X=t=>l+(t-x0)/(x1-x0)*(W-l-r);
  const all=M.flatMap(k=>f.v[k]).filter(has),tk=ticks(Math.min(0,...all),Math.max(...all,0),4),lo=tk[0],hi=tk.at(-1),Yv=v=>T+(hi-v)/(hi-lo)*(B-T),short=v=>!v?'0':Math.abs(v)>=1e12?(+(v/1e12).toFixed(1)+'조').replace('-',MINUS):amt(v);
  for(const v of tk)s.append(sv('line',{x1:l,x2:W-r,y1:Yv(v),y2:Yv(v),stroke:Math.abs(v)<1?'#a5a59f':'#ecece9'}),sv('text',{x:l-6,y:Yv(v)+4,'text-anchor':'end'},short(v)));
  const step=(W-l-r)/f.q.length<38?2:1;f.q.forEach((p,j)=>{if((i-j)%step===0)s.append(sv('text',{x:X(end(p)),y:H-5,'text-anchor':'middle',style:j===i||j===i-4?'font-weight:700;fill:#0a0a0a':''},lab(p)))});
  for(const p in f.ann){const t=Date.parse(f.ann[p][0]);if(t>x0&&t<=x1){const g=sv('line',{x1:X(t),x2:X(t),y1:T,y2:B,stroke:'#8f8f88','stroke-dasharray':'2 4'});g.append(sv('title',{},lab(p)+' 실적 발표 '+f.ann[p][0]));s.append(g)}}
  const line=(pts,c,wd)=>{let d='',on=false;for(const a of pts){if(!a){on=false;continue}d+=(on?'L':'M')+a[0].toFixed(1)+' '+a[1].toFixed(1);on=true}s.append(sv('path',{d,fill:'none',stroke:c,'stroke-width':wd,'stroke-linejoin':'round'}))};
  if(px.length){const Q=px.map(a=>[Date.parse(a[0]),a[1]]).filter(a=>a[0]>=x0),c=Q.map(a=>a[1]),a=Math.min(...c),b=Math.max(...c),pt=ticks(a,b,4),A=pt[0],Z=pt.at(-1),Yp=v=>T+(Z-v)/(Z-A)*(B-T);
   for(const v of pt)s.append(sv('text',{x:W-r+6,y:Yp(v)+4,style:'fill:#a8651a'},v>=1e4?+(v/1e4).toFixed(1)+'만':v.toLocaleString()));line(Q.map(a=>[X(a[0]),Yp(a[1])]),'#a8651a',1.5)}
  const used=[];M.forEach((k,j)=>{const a=f.v[k].map((v,n)=>has(v)?[X(end(f.q[n])),Yv(v)]:null);line(a,COL[j],2.25);
   a.forEach((z,n)=>{if(!z)return;const me=n===i||n===i-4,o=sv('circle',{cx:z[0],cy:z[1],r:me?4.5:2.5,fill:me?COL[j]:'#fff',stroke:COL[j],'stroke-width':1.5});o.append(sv('title',{},lab(f.q[n])+' '+NM[k]+' '+amt(f.v[k][n])));s.append(o);
    if(me){let yy=z[1]-10;if(yy<T+2)yy=z[1]+19;while(used.some(u=>Math.abs(u[0]-z[0])<70&&Math.abs(u[1]-yy)<15))yy+=16;used.push([z[0],yy]);s.append(sv('text',{class:'v',x:Math.min(W-r-24,Math.max(l+24,z[0])),y:yy,'text-anchor':'middle',style:'fill:'+COL[j]},amt(f.v[k][n])))}})})});
 /* 브리핑. 숫자 문장은 여기서 만들고, 이유는 원문 확인을 거친 것만 온다 */
 const br=el('section','box br'),b=(D.brief[f.c]||{})[st.p],ul=el('ul'),dl=el('dl'),src=r=>link(r.u,r.o+' '+r.d.slice(5).replace('-','.')+' ↗');
 br.tabIndex=0;br.setAttribute('aria-label','실적 브리핑');br.append(el('h3','','실적 브리핑'),el('p','',sayYoY(f,i)));
 if(b&&b.r.length){for(const r of b.r){const li=el('li'),m=el('span',r.dir==='up'?'up':'dn',r.dir==='up'?'▲':'▼'),t=el('span','',r.t+' ');m.setAttribute('role','img');m.setAttribute('aria-label',r.dir==='up'?'이익을 늘린 이유':'이익을 줄인 이유');t.append(src(r));li.append(m,t);ul.append(li)}br.append(ul)}
 else br.append(el('p','no',b?'뉴스에서 이유를 찾아봤지만 원문으로 확인된 것이 없었어요.':st.p===f.q.at(-1)?'달라진 이유는 아직 찾지 않았어요. PC에서 자료를 모을 때 채워집니다.':'이 분기는 이유를 찾아 두지 않았어요. 필요하면 Claude에게 이 분기 브리핑을 부탁하세요.'));
 if(has(V('op'))&&has(f.v.op[i-1]))dl.append(el('dt','','직전 분기'),el('dd','',lab(f.q[i-1])+'보다 '+['rev','op'].map(k=>turn(k,V(k),f.v[k][i-1])).filter(Boolean).join('고, ')+'어요.'));
 if(b&&b.next){const d=el('dd','',b.next.t+' ');d.append(link(b.next.u,b.next.o+' ↗'));dl.append(el('dt','','다음에 볼 것'),d)}br.append(dl);
 /* 손익계산서. 소계는 모두 위에서 아래로 빼서 만든 값 */
 const sub=(a,c)=>has(a)&&has(c)?a-c:null,split=has(V('cogs'))&&has(V('sga'))&&has(Y('cogs'))&&has(Y('sga')),one=!split&&(has(V('opex'))&&has(Y('opex'))),R=[['매출','rev',1]];
 const g=k=>[V(k),Y(k)];let rows=[['매출',...g('rev'),1]];
 if(split)rows.push(['− 매출원가',...g('cogs')],['= 매출총이익',sub(V('rev'),V('cogs')),sub(Y('rev'),Y('cogs')),1],['− 판관비',...g('sga')]);
 else if(one)rows.push(['− 영업비용',...g('opex')]);else rows.push(['− 매출원가',...g('cogs')],['− 판관비',...g('sga')]);
 rows.push(['= 영업이익',...g('op'),1],['± 영업외손익',sub(V('pre'),V('op')),sub(Y('pre'),Y('op'))],['= 세전이익',...g('pre'),1],['− 법인세 등',sub(V('pre'),V('net')),sub(Y('pre'),Y('net'))],['= 순이익',...g('net'),1]);
 const pl=el('section','box pl'),ph=el('div','hd'),t=el('table'),tb=el('tbody'),r0=el('tr');ph.append(el('h3','','손익계산서'),el('span','nt',lab(st.p)+' 당기, '+lab(f.q[i-4])+' 전기'));
 r0.append(...['','당기','비중','전기','비중','증감','증감률'].map(x=>el('th','',x)));t.append(el('thead'),tb);t.tHead.append(r0);
 for(const [n,a,c,s] of rows){const r=el('tr',s?'sum':''),d=sub(a,c),[x]=chg(a,c),z=(v,o)=>has(v)&&V('rev')&&Y('rev')?pct(v/(o?Y('rev'):V('rev'))):'–';r.append(el('th','',n),el('td','',amt(a)),el('td','',z(a)),el('td','',amt(c)),el('td','',z(c,1)),el('td',cls(d),sg(d)),el('td',cls(d),has(d)&&(s||a>0&&c>0)?x:'–'));tb.append(r)}
 const note=[...(f.note[st.p]||[]).map(x=>lab(st.p)+': '+x),...(f.note[f.q[i-4]]||[]).map(x=>lab(f.q[i-4])+': '+x)];pl.append(ph,t);if(note.length)pl.append(el('p','nt',note.join(' / ')));
 /* 폭포 차트 */
 const wf=el('section','box wf'),wh=el('div','hd');wh.append(el('h3','','더 팔았나, 비용을 아꼈나'));wf.append(wh);
 const r1=V('rev'),r2=Y('rev'),o1=V('op'),o2=Y('op');
 if((split||one)&&r1>0&&r2>0&&has(o1)&&has(o2)){
  const rate=k=>Y(k)/r2-V(k)/r1,m=o2/r2,S=[['판매 규모',(r1-r2)*m,'매출이 달라진 만큼 × 작년 영업이익률',`(${amt(r1)} − ${amt(r2)}) × ${pct(m,2)}`]];
  for(const [k,n,h] of split?[['cogs','원가율','원가가'],['sga','판관비율','판관비가']]:[['opex','영업비용률','영업비용이']])S.push([n,rate(k)*r1,`매출에서 ${h} 차지하는 비율이 달라진 만큼 × 올해 매출`,`(작년 ${pct(Y(k)/r2,2)} − 올해 ${pct(V(k)/r1,2)}) × ${amt(r1)}`]);
  const dg=el('dialog'),dh=el('div','hd');dg.setAttribute('aria-label','계산 과정');dh.append(el('h3','','계산 과정'),btn('닫기',()=>dg.close(),''));dg.append(dh);
  for(const [n,v,a,c] of S){const e=el('section');e.append(el('h3','',n),el('p','',a),el('p','',c),el('b',cls(v),sg(v)));dg.append(e)}
  const e=el('section');e.append(el('h3','','모두 더하면'),el('p','',S.map(x=>sg(x[1])).join(' ')),el('b',cls(o1-o2),sg(S.reduce((a,x)=>a+x[1],0))),el('p','','실제로 달라진 영업이익: '+amt(o1)+' − '+amt(o2)+' = '+sg(o1-o2)),el('p','','비율은 내려가면 이익이 늘어난 것입니다. 화면의 금액과 비율은 반올림한 값이라 직접 곱하면 조금 다를 수 있습니다.'));dg.append(e);
  dg.addEventListener('click',e=>{if(e.target===dg)dg.close()});wh.append(btn('계산 과정',()=>dg.showModal(),''));const box=el('div','ch');wf.append(box,dg);
  fit(box,(s,W,H)=>{let acc=o2;const bars=[['작년 '+lab(f.q[i-4]),0,o2,'#b9b9b3',amt(o2)]];for(const [n,v] of S){bars.push([n,acc,acc+v,v>=0?'#d63a26':'#1f5fbf',sg(v)]);acc+=v}bars.push(['올해 '+lab(st.p),0,o1,'#0a0a0a',amt(o1)]);
   s.setAttribute('aria-label','영업이익 변화. '+bars.map(x=>x[0]+' '+x[4]).join(', '));const A=bars.flatMap(x=>[x[1],x[2]]),hi=Math.max(...A,0),lo=Math.min(...A,0),T=24,B=H-(lo<0?40:26),Yv=v=>T+(hi-v)/(hi-lo||1)*(B-T),bw=W/bars.length,z=Math.min(110,bw*.62);
   s.append(sv('line',{x1:0,x2:W,y1:Yv(0),y2:Yv(0),stroke:'#a5a59f'}));
   bars.forEach(([n,a,c,k,x],j)=>{const cx=bw*(j+.5),y0=Yv(Math.max(a,c)),h=Math.max(1.5,Math.abs(Yv(a)-Yv(c))),dn=c<0&&a<=0&&c<=a;s.append(sv('rect',{x:cx-z/2,y:y0,width:z,height:h,fill:k}));
    if(j<bars.length-1)s.append(sv('line',{x1:cx+z/2,x2:cx+bw-z/2,y1:Yv(c),y2:Yv(c),stroke:'#8f8f88','stroke-dasharray':'2 3'}));
    s.append(sv('text',{class:'v',x:cx,y:dn?y0+h+15:y0-7,'text-anchor':'middle',style:'fill:'+(k==='#b9b9b3'?'#66655f':k)},x),sv('text',{x:cx,y:H-6,'text-anchor':'middle',style:W<420?'font-size:11px':''},n))})})
 }else wf.append(el('p','nt','매출원가·판관비(또는 영업비용)와 영업이익이 이번 분기와 1년 전에 모두 있어야 나눌 수 있어요. 비어 있는 이유는 손익계산서 아래에 적었습니다.'));
 const a=el('div','two'),c=el('div','two'),bd=el('div','body');a.append(tr,br);c.append(pl,wf);bd.append(top,kp,a,c);w.append(nav,bd);const sc=root.querySelector('.strip')?.scrollLeft;root.replaceChildren(w);if(sc)nav.scrollLeft=sc}
}

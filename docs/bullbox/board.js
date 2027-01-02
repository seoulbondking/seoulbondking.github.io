/* 국내·해외 현황판(#board 국내, #board-us 미국). 자료는 tools/bull_board.py 가 만든 ../data/bull_board_kr.enc, bull_board_us.enc
   국내 그룹은 Bull Box 섹터 분류(S.sectors)를 그대로 쓴다. 등락률은 종가로 계산하고 그룹 값은 단순 평균이다 */
const boardDay=a=>{const n=a.length;return n>1&&a[n-1]!=null&&a[n-2]?(a[n-1]/a[n-2]-1)*100:null};
/* 그룹의 하루 평균 등락률을 이어 붙인 누적 추이(%). 그날 값이 있는 종목만 평균한다 */
function boardLine(L){const o=[0];let v=1;for(let i=1;i<L[0].length;i++){const q=L.filter(a=>a[i]!=null&&a[i-1]).map(a=>a[i]/a[i-1]-1);if(q.length)v*=1+q.reduce((x,y)=>x+y,0)/q.length;o.push((v-1)*100)}return o}
function boardGroups(K,sectors){
 const halt=new Set(K.halt||[]);
 const raw=K.g?K.g.filter(g=>g[0]!=='-').map(([t,f])=>({t,s:'',f:f.map(([n,k,a])=>({n,k,a}))})):sectors.flatMap(s=>s.groups.map(g=>({t:g.t,s:s.name,f:g.f.filter(f=>K.c[f.n]&&!halt.has(f.n)).map(f=>({n:f.n,a:K.c[f.n]}))})));
 return raw.map(g=>{const f=g.f.map(x=>({...x,v:boardDay(x.a)})).filter(x=>x.v!=null).sort((a,b)=>b.v-a.v);
  return{...g,f,v:f.reduce((s,x)=>s+x.v,0)/f.length,l:f.length?boardLine(f.map(x=>x.a)):[]}}).filter(g=>g.f.length>=3).sort((a,b)=>b.v-a.v)}
function boardView(K,sectors,known,{el,sv,btn,card}){
 const us=!!K.g,G=boardGroups(K,sectors),D=K.days,p2=x=>{const r=Math.abs(x).toFixed(2);return(r==='0.00'?'':x>0?'+':'−')+r+'%'},cl=x=>Math.abs(x)<.005?'':x>0?'u':'d',num=(x,t='span')=>el(t,'num '+cl(x),p2(x));
 const day=d=>d.replaceAll('-','.')+'('+'일월화수목금토'[new Date(d+'T00:00Z').getUTCDay()]+')';
 const spark=l=>{const W=84,H=30,lo=Math.min(0,...l),hi=Math.max(0,...l),y=v=>3+(hi-v)/((hi-lo)||1)*(H-6),x=i=>1+i/(l.length-1)*(W-2),s=sv('svg',{class:'bs '+cl(l.at(-1)),viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':'최근 '+(l.length-1)+'거래일 누적 '+p2(l.at(-1))});
  s.append(sv('line',{x1:0,x2:W,y1:y(0),y2:y(0)}),sv('path',{d:l.map((v,i)=>(i?'L':'M')+x(i).toFixed(1)+' '+y(v).toFixed(1)).join('')}));return s};
 const item=f=>{const go=known.has(f.n),a=el(go?'a':'span','bf'+(Math.abs(f.v)>=3?' big':''));if(go)a.href='#co='+encodeURIComponent(f.n);if(f.k)a.title=f.k;a.append(el('span','',f.n),' ',num(f.v));return a};
 const box=g=>{const d=el('article','bg'),h=el('div','bh'),t=el('h4','',g.t),w=el('div','bw');t.append(el('small','',(g.s?g.s+', ':'')+g.f.length+'종목'));h.append(t,num(g.v,'b'),spark(g.l));d.append(h,w);
  const many=g.f.length>9,draw=all=>{const f=g.f;w.replaceChildren();if(!many||all)w.append(...f.map(item));else w.append(...f.slice(0,4).map(item),el('span','bm','…'),...f.slice(-3).map(item));
   if(many){const b=btn(all?'접기':'전체 '+f.length+'종목',()=>{draw(!all);w.querySelector('.lk').focus()},'lk');b.setAttribute('aria-expanded',!!all);w.append(b)}};
  draw(false);return d};
 const sec=(t,x,L)=>{const c=card('','mt'),h=el('h3','',t),g=el('div','bgs');if(x)h.append(el('small','',x));g.append(...L.map(box));c.append(h,g);return c};
 const top=card(),ix=el('div','bix'),I=us?K.i:Object.entries(K.i);
 top.append(el('p','lead',(us?'미국 정규장 ':'국내 정규장 ')+day(D.at(-1))+' 종가'));
 for(const [n,a] of I){const v=boardDay(a);if(v==null)continue;const d=el('div');d.append(el('span','',n),el('b','',n.includes('ETF')?'$'+a.at(-1).toFixed(2):a.at(-1).toLocaleString('ko-KR',{minimumFractionDigits:2,maximumFractionDigits:2})),num(v));ix.append(d)}
 if(ix.children.length)top.append(ix);
 const cnt=(n,[u,d,z])=>{const p=el('p','bc'),t=u+d+z||1,b=el('i','bb');p.append(el('b','',n),'상승 ',el('span','num u',u.toLocaleString()),' 하락 ',el('span','num d',d.toLocaleString()),' 보합 '+z.toLocaleString());
  for(const [c,v] of [['u',u],['z',z],['d',d]]){const s=el('i',c);s.style.width=v/t*100+'%';b.append(s)}p.append(b);return p};
 let got=0;
 if(us){const tally=k=>{const v=[...new Map(K.g.filter(g=>k||g[0]!=='-').flatMap(g=>g[1]).filter(f=>!k||(f[3]||'').includes(k)).map(f=>[f[1],boardDay(f[2])])).values()].filter(x=>x!=null),u=v.filter(x=>x>.005).length,d=v.filter(x=>x<-.005).length;return[u,d,v.length-u-d]};
  for(const [n,k] of [['S&P 500','S'],['나스닥 100','N']]){const t=tally(k);if(t[0]+t[1]+t[2]>=90)top.append(cnt(n,t))}
  got=new Set(K.g.flatMap(g=>g[1].map(f=>f[1]))).size;if(!top.querySelector('.bc'))top.append(cnt('현황판 '+got+'종목',tally('')))}
 else for(const k in K.br)top.append(cnt(k,K.br[k]));
 const up=G.filter(g=>g.v>0).slice(0,6),dn=G.filter(g=>g.v<0&&!up.includes(g)).slice(-6).reverse(),rest=G.filter(g=>!up.includes(g)&&!dn.includes(g)),o=[top];
 if(up.length)o.push(sec('강세 그룹','상위 '+up.length,up));
 if(dn.length)o.push(sec('약세 그룹','하위 '+dn.length,dn));
 if(rest.length){const c=sec('나머지 그룹','등락률 높은 순',rest);o.push(c)}
 o.push(el('p','stat','그룹 값은 종목별 하루 등락률의 단순 평균이고, 작은 그래프는 그 평균을 이어 붙인 최근 '+(D.length-1)+'거래일 추이입니다. 점선은 시작점입니다. 3% 넘게 움직인 종목은 굵게 표시했습니다. '+(us?'한국투자증권 자료, 현지 날짜 기준이며 시간외 거래는 넣지 않았습니다. 종목은 S&P 500과 나스닥 100 전체에 관심 종목을 더했습니다. 구글처럼 주식이 두 종류인 회사가 있어 지수의 종목 수는 500, 100보다 조금 많습니다.'+(got<K.want?' 고른 '+K.want+'종목 중 '+got+'종목만 받았습니다.':''):'한국거래소 종목별 시세(FinanceData 공개 자료). 상승·하락 수는 코스피·코스닥 보통주 전체이고, 거래가 없던 종목은 뺐습니다. 그룹은 Bull Box 섹터 분류입니다.')));
 return o}

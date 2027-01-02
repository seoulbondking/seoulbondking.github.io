/* 주도주 단계(#lead). 자료는 tools/bull_lead.py 가 만든 ../data/bull_lead.enc, 판정 기준도 그 파일에 있다
   rows: [코드, 이름, 최근 20일 단계(끝이 오늘, - 는 계산 불가), 1일, 5일, 20일 등락률, 20일 초과, 20일선과의 거리(%), 20일 평균 거래대금(억), RS, 시장, 목록 밖이면 섹터 id] */
const LEAD=['잠복','부상','주도','집중','과열','이탈'],LEAD_WHY=['뚜렷한 움직임이 없는 단계','시장보다 강해지기 시작한 단계','거래대금이 실리며 신고가를 낸 단계','거래대금까지 크게 몰린 단계','짧은 기간에 너무 많이 오른 단계','강했던 종목이 20일선 아래로 내려온 단계'];
/* tools/bull_lead.py --bt 결과(2027-01-02 계산). 같은 날 전 종목 평균과의 차이 %p: [20일 뒤, 구간, 60일 뒤, 구간] */
const LEAD_BT=[['잠복',.17,'0.1에서 0.3',.20,'0.0에서 0.4'],['부상',-.04,'−0.2에서 0.2',.33,'0.0에서 0.7'],['주도',.03,'−0.3에서 0.3',.51,'0.0에서 1.0'],['집중',-1.10,'−1.5에서 −0.7',-1.27,'−2.0에서 −0.6'],['과열',-2.06,'−2.8에서 −1.3',-5.01,'−6.1에서 −3.9'],['이탈',.09,'−0.2에서 0.3',.12,'−0.3에서 0.6'],['부상에서 주도로 바뀐 날',.03,'−0.3에서 0.3',.42,'0.0에서 0.9']];
let ldPick=2,ldSort=8,ldBoth=false,ldMax=30;
/* 같은 단계가 이어진 날 수. 기록 20일을 다 채우면 20 */
const leadDays=h=>{let n=1;while(n<h.length&&h[h.length-1-n]===h.at(-1))n++;return n};
function leadGroups(K,sectors){
 const by=new Map(K.rows.map(r=>[r[1],r])),on=h=>'123'.includes(h);
 return sectors.flatMap(s=>s.groups.map(g=>{const f=g.f.map(x=>by.get(x.n)).filter(Boolean),n=[0,0,0,0,0,0];for(const r of f)n[+r[2].at(-1)]++;
  const now=f.filter(r=>on(r[2].at(-1))).length,was=f.filter(r=>on(r[2].at(-6))).length;return{t:g.t,s:s.name,f,n,now,was,d:(now-was)/f.length}})).filter(g=>g.f.length>=3).sort((a,b)=>b.d-a.d||b.now/b.f.length-a.now/a.f.length)}
function leadView(K,sectors,FL,go,{el,btn,card,eok}){
 const num=(x,d=1)=>el('span','num '+(Math.abs(x)<.05?'':x>0?'u':'d'),(Math.abs(x)<.05?'':x>0?'+':'−')+Math.abs(x).toFixed(d)+'%'),day=d=>d.replaceAll('-','.'),tag=i=>el('span','ls s'+i,LEAD[i]);
 const where=new Map;for(const s of sectors)for(const g of s.groups)for(const f of g.f)if(!where.has(f.n))where.set(f.n,g.t);
 const sec=r=>where.get(r[1])||K.secs[r[11]]||(sectors.find(s=>s.id===r[11])||{}).name||'';
 const at=r=>+r[2].at(-1),pre=r=>r[2].at(-2)==='-'?null:+r[2].at(-2),cnt=(i,b)=>K.rows.filter(r=>r[2].at(-b)===''+i).length;
 const flow=r=>{const f=FL&&FL.firms[r[1]];if(!f)return null;const s=k=>{const a=f[k].slice(-5);return a.length<5||a.some(x=>x==null)?null:a.reduce((x,y)=>x+y,0)},o=[s('frgn'),s('orgn')];return o[0]==null||o[1]==null?null:o};
 const name=(r,c)=>{const a=el('a',c,r[1]);a.href='#co='+encodeURIComponent(r[1]);a.addEventListener('click',()=>go(r[1],a));return a};
 const G=leadGroups(K,sectors),top=card(),tiles=el('div','lt'),list=card('','mt'),out=[top];
 const pick=i=>{ldPick=i;ldMax=30;draw();list.scrollIntoView({block:'start'})};
 top.append(el('p','lead',day(K.days.at(-1))+' 종가, '+Object.entries(K.i).map(([k,v])=>k+' '+(v[0]>0?'+':v[0]<0?'−':'')+Math.abs(v[0]).toFixed(2)+'%').join(', ')));
 LEAD.forEach((t,i)=>{const n=cnt(i,1),d=n-cnt(i,6),b=btn('',()=>pick(i),'');b.append(tag(i),el('b','',n),el('small','','5일 전보다 '+(d>0?'+':d<0?'−':'')+Math.abs(d)),el('span','',LEAD_WHY[i]));tiles.append(b)});
 const say=(L,f)=>L.map(f).join(', '),up=G.filter(g=>g.now>g.was).slice(0,4),share=i=>[...G].filter(g=>g.n[i]/g.f.length>=.4).sort((a,b)=>b.n[i]/b.f.length-a.n[i]/a.f.length).slice(0,4);
 const ul=el('ul','side');for(const [h,L,f] of [['강한 종목이 늘어난 곳',up,g=>g.t+' '+g.was+'→'+g.now+'/'+g.f.length],['과열이 많은 곳',share(4),g=>g.t+' '+g.n[4]+'/'+g.f.length],['이탈이 많은 곳',share(5),g=>g.t+' '+g.n[5]+'/'+g.f.length]]){const li=el('li');li.append(el('b','',h),el('span','',L.length?say(L,f):'없음'));ul.append(li)}
 top.append(tiles,ul,el('p','stat','강한 종목은 부상·주도·집중 단계이고, 숫자는 5거래일 전→지금/전체입니다.'));
 const mv=card('전날과 단계가 달라진 종목','mt'),mg=el('div','lm');
 for(const [h,i,f] of [['주도로 올라섬',2,r=>[2,3].includes(at(r))&&[0,1,5].includes(pre(r))],['부상 시작',1,r=>at(r)===1&&[0,5].includes(pre(r))],['과열 진입',4,r=>at(r)===4&&pre(r)!=null&&pre(r)!==4],['이탈 시작',5,r=>at(r)===5&&pre(r)!=null&&pre(r)!==5]]){
  const L=K.rows.filter(f).sort((a,b)=>b[8]-a[8]),d=el('div'),h4=el('h4','',h+' '+L.length),w=el('p');h4.prepend(el('i','ld s'+i));
  const put=n=>{w.replaceChildren();L.slice(0,n).forEach(r=>{const s=el('span','lc');s.append(name(r),' ',num(r[3]));w.append(s)});if(!L.length)w.append('없음');if(L.length>n)w.append(btn('외 '+(L.length-n)+'종목',()=>put(999),'lk'))};put(8);d.append(h4,w);mg.append(d)}
 mv.append(mg,el('p','stat','마지막 거래일과 그 전날을 비교했고, 거래대금이 큰 순서입니다. 옆 숫자는 마지막 거래일의 등락률입니다.'));out.push(mv);
 const gc=card('업종별 단계','mt'),gl=el('ul','lg2'),gb=el('div','act'),gput=n=>{gl.replaceChildren(...G.slice(0,n).map(g=>{const li=el('li'),t=el('div'),b=el('div','lb');t.append(el('b','',g.t),el('small','',g.s));
   for(const i of [2,3,1,0,5,4])if(g.n[i]){const x=el('i','s'+i,g.n[i]);x.style.flexGrow=g.n[i];x.title=LEAD[i]+' '+g.n[i]+'종목';b.append(x)}b.setAttribute('role','img');b.setAttribute('aria-label',LEAD.map((s,i)=>g.n[i]?s+' '+g.n[i]:'').filter(Boolean).join(', '));
   const c=el('span','num',g.now+'/'+g.f.length);c.append(el('small','',g.now===g.was?'그대로':'5일 전 '+g.was));li.append(t,b,c);return li}));gb.replaceChildren(...(G.length>n?[btn('나머지 '+(G.length-n)+'개 업종 보기',()=>gput(999))]:[]))};
 const key=el('p','mk');for(const i of [2,3,1,0,5,4]){const s=el('span','',LEAD[i]);s.prepend(el('i','s'+i));key.append(s)}
 gput(12);gc.append(key,gl,gb,el('p','stat','Bull Box 분류로 3종목 이상인 업종만 나옵니다. 오른쪽은 강한 종목(부상·주도·집중) 수이고, 5거래일 동안 그 비율이 많이 늘어난 순서입니다.'));out.push(gc);
 const seg=(L,v,f,a)=>{const d=el('div','mode');d.setAttribute('role','group');d.setAttribute('aria-label',a);d.append(...L.map(([k,t])=>{const b=btn(t,()=>{f(k);ldMax=30;draw()},'');b.setAttribute('aria-pressed',k===v);return b}));return d};
 function draw(){
  let L=K.rows.filter(r=>at(r)===ldPick).map(r=>({r,w:flow(r)}));const all=L.length;if(ldBoth)L=L.filter(x=>x.w&&x.w[0]>0&&x.w[1]>0);L.sort((a,b)=>b.r[ldSort]-a.r[ldSort]);
  const ctl=el('div','ctl'),ol=el('ul','ll'),act=el('div','act'),both=btn('외국인·기관 둘 다 산 종목만',()=>{ldBoth=!ldBoth;ldMax=30;draw()});both.setAttribute('aria-pressed',ldBoth);
  ctl.append(seg([1,2,3,4,5,0].map(i=>[i,LEAD[i]]),ldPick,k=>ldPick=k,'단계'),seg([[8,'거래대금'],[4,'5일'],[5,'20일']],ldSort,k=>ldSort=k,'순서'),...(FL?[both]:[]));
  for(const {r,w} of L.slice(0,ldMax)){const li=el('li'),t=el('div'),n=leadDays(r[2]),p=pre(r),s=el('div','lh');t.append(name(r,'ln'),el('small','',sec(r)));
   const q=el('small','');if(w){q.append('5일 순매수 ');['외국인 ','기관 '].forEach((x,i)=>q.append(i?', ':'',x,el('em',w[i]>0?'u':w[i]<0?'d':'',eok(w[i]))));t.append(q)}
   for(const c of r[2])s.append(el('i',c==='-'?'':'s'+c));s.setAttribute('role','img');s.setAttribute('aria-label','최근 20거래일 단계');
   const h=el('div','lw');h.append(s,el('small','',n===1&&p!=null?LEAD[p]+' → '+LEAD[ldPick]:n>=20?'20일 넘게':n+'일째'));
   const c5=el('span','lp'),c20=el('span','lp');c5.append(el('small','','5일'),num(r[4]));c20.append(el('small','','20일'),num(r[5]));li.append(t,h,c5,c20);ol.append(li)}
  if(L.length>ldMax)act.append(btn('30종목 더 보기',()=>{ldMax+=30;draw()}));
  const h=el('h3','','종목별 단계');h.append(el('small','',LEAD[ldPick]+' '+(ldBoth?L.length+'/':'')+all+'종목'));
  list.replaceChildren(h,ctl,el('p','stat',LEAD_WHY[ldPick]+'. 작은 칸은 최근 20거래일의 단계입니다.'),ol,act);if(!L.length)ol.append(el('li','','해당 종목이 없습니다.'))}
 draw();out.push(list);
 const bt=card('과거에는 어땠나','mt'),tb=el('table','ftab st'),hd=el('tr'),bd=el('tbody'),sc=el('div','scroll');hd.append(...['단계','20거래일 뒤','60거래일 뒤'].map(x=>el('th','',x)));tb.append(el('thead'),bd);tb.tHead.append(hd);
 const pp=(x,g)=>{const t=el('td','num '+(x<-1?'d':''),(Math.abs(x)<.05?'':x>0?'+':'−')+Math.abs(x).toFixed(1)+'%p');t.append(el('small','sm',g));return t};
 for(const [n,a,b,c,d] of LEAD_BT){const r=el('tr');r.append(el('th','',n),pp(a,b),pp(c,d));bd.append(r)}sc.append(tb);
 bt.append(el('p','','집중과 과열 단계에서 사면 이후 성적이 평균보다 나빴습니다. 부상에서 주도로 바뀐 날 사는 것은 평균과 뚜렷한 차이가 없었습니다. 그래서 이 화면은 사는 신호보다 흐름을 보고 과열 종목을 가려내는 용도에 맞습니다.'),sc,
  el('p','stat','2010년부터 2026년까지 상장폐지 종목을 넣어 계산했습니다. 다음 거래일 시가에 사서 정해진 기간 뒤에 판 수익률에서 같은 날 전 종목 평균을 뺀 값이고, 작은 글씨는 95% 구간입니다. 비용과 배당은 뺐습니다.'));out.push(bt);
 const ru=card('단계를 나누는 기준','mt'),rl=el('ul','side');for(const [i,x] of [[4,'20일 평균선보다 15% 넘게 위에 있으면서 20일 동안 20% 넘게 올랐거나, 20일 동안 50% 넘게 올랐을 때'],[5,'최근 60일 안에 RS가 80 이상이었는데, 지금 20일선 아래이고 20일 등락률이 지수보다 낮을 때'],[3,'주도 조건을 채우고, 최근 20일 평균 거래대금이 60일 평균의 1.5배 이상일 때'],[2,'20일선과 60일선 위에 있고, 20일 등락률이 지수보다 5%p 이상 높고, 최근 5일 안에 평소의 1.5배 거래대금으로 20일 신고가를 냈을 때'],[1,'20일선 위에 있고, 20일 등락률이 지수보다 높고, 5일 동안 올랐을 때'],[0,'위의 어디에도 들지 않을 때']]){const li=el('li'),b=el('b');b.append(tag(i));li.append(b,el('span','',x));rl.append(li)}
 ru.append(rl,el('p','stat','위에서부터 먼저 맞는 단계로 정합니다. 지수는 종목이 속한 코스피나 코스닥입니다. 코스피·코스닥 보통주 중 20일 평균 거래대금 '+K.liq+'억원 이상인 '+K.rows.length+'종목이 대상이고, 그날 거래가 없던 종목은 뺐습니다. 수급은 단계 판정에 쓰지 않으며 Bull Box 기업 목록에 있는 종목만 나옵니다'+(FL?'('+day(FL.days.at(-1))+'까지)':'')+'. 단계는 저평가 여부나 매수·매도 신호를 뜻하지 않습니다.'));out.push(ru);
 return out}

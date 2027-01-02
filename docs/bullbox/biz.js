/* Bull Box 기업 화면 '요약' 탭 맨 위의 '어떤 기업인가'. 자료 biz.enc 는 프로젝트 공유 폴더 biz/src/build.py 로 만든다.
   index.html 이 bizCard(기업 이름, 자료, {el,link}) 로 부른다.
   기업 하나: d 소개, p [[제품, 설명, 비중%|null]], b 비중 기준, n 덧붙임, no 접수번호 또는 s [[출처 이름, 주소]], g [사진 번호]
   사진: {f 파일, c 설명, own 그 회사 제품인지, by 찍은 사람, l 이용 조건, lu 조건 주소, u 원본 주소} */
{
const CSS=`
.bi .what{font-size:15.5px;line-height:1.65;max-width:46em}.bi .in{display:grid;gap:18px 28px;margin-top:14px}.bi .in.ph{grid-template-columns:minmax(0,1fr) 300px}
.bi h4{font-size:13.5px;color:var(--head);margin-bottom:2px}.bi h4 small{font-weight:400;color:var(--mute);font-size:12.5px;margin-left:8px}
.bi .pr1 li{display:grid;grid-template-columns:minmax(0,1fr) 5em;gap:0 12px;padding:9px 0;border-top:1px solid var(--line)}.bi .pr1 b{font-size:14.5px}.bi .pr1 small{display:block;color:var(--mute);font-size:13px;line-height:1.5}
.bi .pr1 .num{font-size:14.5px}.bi .pr1 .no{color:var(--mute);font-weight:400;font-size:12.5px}.bi .pr1 .t{grid-column:1/-1;height:6px;margin-top:5px;border-radius:3px;background:var(--soft)}.bi .pr1 .t i{display:block;height:6px;border-radius:3px;background:var(--act);min-width:2px}
.bi .pics{display:grid;gap:12px;align-content:start}.bi figure{margin:0}.bi figure img{display:block;width:100%;aspect-ratio:3/2;object-fit:contain;background:#fff;border:1px solid var(--line);border-radius:10px}
.bi figcaption{font-size:13px;line-height:1.45;margin-top:5px}.bi figcaption small{display:block;color:var(--mute);font-size:12px}.bi figcaption small a{color:inherit}
@media(max-width:1000px){.bi .in.ph{grid-template-columns:minmax(0,1fr)}.bi .pics{grid-template-columns:repeat(auto-fit,minmax(200px,1fr))}}
`;
window.bizCard=(n,D,{el,link})=>{
 const f=D.firms[n];if(!f)return null;
 if(!document.getElementById('bicss')){const s=el('style','',CSS);s.id='bicss';document.head.append(s)}
 const c=el('section','card bi'),g=el('div','in'),l=el('div'),G=(f.g||[]).map(i=>D.pics[i]).filter(Boolean);
 c.append(el('h3','','어떤 기업인가'),el('p','what',f.d));
 if(f.p&&f.p.length){const h=el('h4','','파는 제품과 매출 비중'),u=el('ul','pr1');if(f.b)h.append(el('small','',f.b));
  for(const [t,x,r] of f.p){const li=el('li'),a=el('div');a.append(el('b','',t));if(x)a.append(el('small','',x));
   li.append(a,r==null?el('span','num no','비중 미공개'):el('span','num',(r>0&&r<.1?'0.1% 미만':(+r.toFixed(1))+'%')));
   if(r!=null){const k=el('div','t'),i=el('i');i.style.width=Math.max(0,Math.min(100,r))+'%';k.append(i);li.append(k)}u.append(li)}
  l.append(h,u)}
 if(f.n)l.append(el('p','stat',f.n));
 const s=el('p','stat','출처: ');if(f.no)s.append(link('https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+f.no,(f.r||'정기보고서')+' ↗'));
 (f.s||[]).forEach(([t,u],i)=>s.append(i||f.no?', ':'',link(u,t+' ↗')));if(f.no||(f.s||[]).length)l.append(s);
 g.append(l);
 if(G.length){const q=el('div','pics');g.classList.add('ph');for(const p of G){const e=el('figure'),m=el('img'),k=el('figcaption','',p.c),z=el('small');m.src='pics/'+p.f;m.alt=p.c;m.loading='lazy';
   m.addEventListener('error',()=>e.remove());z.append((p.own?'':'이해를 돕는 같은 종류의 사진. ')+'사진 ',link(p.u,p.by),', ',p.lu?link(p.lu,p.l):p.l,/^CC BY/.test(p.l)?', 크기 줄임':'');k.append(z);e.append(m,k);q.append(e)}g.append(q)}
 c.append(g);return c}
}

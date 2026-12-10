(() => {
  window.dispatchEvent(new Event('review-lens-stop'));
  document.querySelectorAll('[data-review-lens="inline"]').forEach(n=>n.remove());
  const BASE = 'http://127.0.0.1:8767';
  const MODAL = '.previewModal--detailsModal, .previewModal--wrapper, [role="dialog"]';
  const SYNOPSIS = '.previewModal--detailsMetadata-left .preview-modal-synopsis, .preview-modal-synopsis, .title-info-synopsis, [data-uia="title-synopsis"], [data-uia="synopsis"]';
  const TITLE = '.previewModal--player-titleTreatment-logo[alt], .previewModal--player-titleTreatment img[alt], [data-uia="title-treatment"] img[alt], .title-title, [data-uia="title-info-title"], h1';
  // Regional Netflix titles can differ from Douban's primary title.
  const verifiedTitles = new Map([
    ['80104198',{id:'26670671',url:'https://movie.douban.com/subject/26670671/'}],
    ['81947300',{id:'37071123',url:'https://movie.douban.com/subject/37071123/'}],
    ['81696435', {id:'37404933', url:'https://movie.douban.com/subject/37404933/'}]
  ]);
  const labels = new Set(['netflix', 'netflix official site', '影片详情', '詳細資訊', '更多資訊', 'more info']);
  let active;
  let pending;

  function findTitle(raw) {
    const title = (raw || '').replace(/^Watch\s+/i, '').replace(/\s*(?:\||[-–])\s*Netflix.*$/i, '').trim().replace(/^《(.+)》$/, '$1');
    return labels.has(title.toLowerCase()) ? '' : title.slice(0, 160);
  }

  function details() {
    if (/^\/watch\//.test(location.pathname) && !new URLSearchParams(location.search).has('jbv')) return null;
    const modals = [...document.querySelectorAll(MODAL)].reverse();
    const modal = modals.find(el => el.getClientRects().length && (el.querySelector(SYNOPSIS) || el.matches('.previewModal--detailsModal') || (location.search.includes('jbv=') && el.querySelector('.previewModal--detailsMetadata-left'))));
    const titlePage = /^\/(?:[a-z]{2}(?:-[a-z]{2})?\/)?title\/\d+/i.test(location.pathname);
    if (!modal && !titlePage) return null;
    const scope = modal || document;
    const anchor = scope.querySelector(SYNOPSIS);
    if(!modal && !anchor)return null;
    const titleNode = TITLE.split(', ').map(selector => scope.querySelector(selector)).find(Boolean);
    const modalDocumentTitle = /^《(.+)》\s*[-–|]\s*Netflix\s*$/i.exec(document.title)?.[1];
    const about = [...scope.querySelectorAll('h2,h3,h4,[role=heading]')].map(n=>n.textContent.trim().match(/^(?:關於|关于)\s*《(.+?)》/)?.[1]).find(Boolean);
    const logo = modal?.querySelector('img[alt]:not([alt=""])')?.alt;
    const title = findTitle(about) || findTitle(titleNode?.getAttribute('alt') || titleNode?.textContent)
      || (modal ? findTitle(modalDocumentTitle) || findTitle(logo)
                : findTitle(document.querySelector('meta[property="og:title"]')?.content) || findTitle(document.title));
    const yearText = scope.querySelector('.year, .release-year, .title-info-metadata-item, [data-uia="item-year"]')?.textContent || '';
    const year = yearText.match(/\b(?:19|20)\d{2}\b/)?.[0] || '';
    const id = new URLSearchParams(location.search).get('jbv') || (titlePage?location.pathname:scope.querySelector('.previewModal--detailsMetadata-right a[href*="/title/"],.previewModal--tags a[href*="/title/"]')?.href)?.match(/\/title\/(\d+)/)?.[1] || location.pathname;
    return {scope, anchor, title, year, netflixId: id.split('/').pop(), key: [id, title, year].join('|')};
  }

  function node(tag, text, cls) {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  }

  function createCard(info) {
    const host = node('div');
    host.dataset.reviewLens = 'inline';
    const shadow = host.attachShadow({mode:'open'});
    const style = node('style');
    style.textContent = `
      :host{display:block;margin:14px 0;color:#f7f7f7;font:14px/1.45 system-ui,sans-serif}
      .card{background:transparent;border:0;padding:0;min-width:0}
      [hidden]{display:none!important}
      .row,.terms,.choices{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
      .label,.note{color:#c8c8c8}.score{color:#ecff93;font-size:18px}
      .terms:not(:empty),.choices:not(:empty),.note:not(:empty){margin-top:7px}
      .terms{flex-wrap:nowrap;overflow:hidden;white-space:nowrap;gap:0}
      .card:has(svg){display:grid;grid-template-columns:112px minmax(0,1fr);gap:0 16px}
      .card:has(svg) .terms{grid-area:1/1/4/2;width:112px;height:112px;margin:0;align-self:center}
      .card:has(svg) :is(.row,.note,.choices){grid-column:2}
      svg{width:112px;height:112px}
      .word{flex:none;color:#e5e5e5}
      .word+.word::before{content:" · ";color:#aaa;white-space:pre}
      button{border:0;border-radius:4px;padding:3px 7px}
      button,input{font:inherit;background:transparent;color:#fff}button{cursor:pointer}
      input{border:1px solid #666;border-radius:5px;padding:4px 7px;min-width:0}
      a{color:#ecff93;margin-left:auto}button:focus-visible,a:focus-visible{outline:2px solid #ecff93}
    `;
    const card = node('section', '', 'card');
    card.setAttribute('aria-label', '豆瓣口碑');
    const row = node('div', '', 'row');
    const score = node('strong', '', 'score');
    const link = node('a', '完整分析 ↗');
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.hidden = true;
    row.append(node('span','豆瓣评分','label'),score,link);
    const terms = node('div','','terms');
    const note = node('div','','note');
    note.setAttribute('role','status');
    const choices = node('div','','choices');
    card.append(row,terms,note,choices);
    shadow.append(style,card);
    if (info.anchor) info.anchor.after(host);
    else if (info.scope !== document) info.scope.append(host);
    else (document.querySelector('main') || document.body).prepend(host);
    return {host,score,link,terms,note,choices,...info};
  }

  function cloud(box,words){
    box.replaceChildren();
    if(!words.length)return;
    const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
    svg.setAttribute('viewBox','0 0 112 112');
    svg.setAttribute('role','img');
    const used=[],shown=[],ctx=document.createElement('canvas').getContext('2d');
    for(const word of words.slice(0,32)){
      const i=shown.length,v=i%4===2,size=Math.min([24,19,17,16,14][i]||12,104/word.length);
      if(size<11)continue;
      ctx.font='600 '+size+'px system-ui';
      const length=v?size*word.length:ctx.measureText(word).width;
      const w=(v?size:length)+2,h=(v?length:size)+2;
      for(let k=0;k<5000;k++){
        const r=Math.sqrt(k),a=k*.37+i*2.4,x=56+r*Math.cos(a),y=56+r*Math.sin(a);
        if(Math.abs(x-56)+w/2>56||Math.abs(y-56)+h/2>56||
           used.some(b=>2*Math.abs(x-b.x)<w+b.w&&2*Math.abs(y-b.y)<h+b.h))continue;
        used.push({x,y,w,h});shown.push(word);
        const t=document.createElementNS(ns,'text');
        t.setAttribute('x',x);t.setAttribute('y',y);t.setAttribute('text-anchor','middle');
        t.setAttribute('dominant-baseline','central');t.setAttribute('fill',['#ecff93','#a2dfcf','#fff','#d2baff','#ffc8a0'][i%5]);
        if(v)t.setAttribute('writing-mode','vertical-rl');
        t.style.font=ctx.font;t.textContent=word;svg.append(t);break;
      }
    }
    svg.setAttribute('aria-label',shown.join('、'));box.title=shown.join(' · ');box.append(svg);
  }

  async function request(type, payload) {
    const result = await chrome.runtime.sendMessage({type:'review-lens-' + type,...payload});
    if (!result?.data) throw new Error(result?.error || '本地服务暂不可用。');
    return result.data;
  }

  function manual(card, message, initial = '') {
    card.note.textContent = message;
    const form = node('form','','row');
    const input = node('input');
    input.placeholder = '片名、豆瓣链接或编号';
    input.setAttribute('aria-label','豆瓣搜索片名');
    input.required = true;
    input.maxLength = 160;
    input.value = initial;
    form.append(input,node('button','查询'));
    form.addEventListener('submit', event => {
      event.preventDefault();
      if (input.value.trim()) search(card,input.value.trim(),true);
    });
    card.choices.replaceChildren(form);
  }

  async function show(card, item, query, remember=false) {
    card.choices.replaceChildren();
    card.note.textContent = '正在分析口碑…';
    try {
      const result = await request('analysis',{id:item.id});
      if (active !== card) return;
      if(remember && card.memoryKey) chrome.storage.local.set({[card.memoryKey]:{id:item.id,title:result.title.title}}).catch(()=>{});
      card.score.textContent = result.rating == null ? '暂无' : result.rating.toFixed(1) + ' / 10';
      const positive = result.distribution?.positive;
      if (result.count > 0 && Number.isInteger(positive) && positive >= 0 && positive <= result.count) {
        const percent = Math.round(100 * positive / result.count);
        const badge = node('span', '【' + percent + '%好评】');
        badge.style.cssText = 'color:#94e3bb;font-size:16px;white-space:nowrap';
        badge.title = 'SnowNLP 判为正面的短评占本次全部有效短评的比例，含中性短评在内。';
        card.score.append(' ', badge);
      }
      card.score.title=result.title.title;
      cloud(card.terms,result.ranked_keywords??result.keywords);
      card.link.href = '#';
      card.link.onclick = event => {
        event.preventDefault();
        chrome.runtime.sendMessage({type:'review-lens-report',id:item.id});
      };
      card.link.hidden = false;
      const note=result.title.title+(!result.count?' · 暂无短评':result.warnings.length?' · 部分数据可用':'');
      manual(card,note,query);
      card.choices.firstChild.hidden = true;
      if(card.netflixId==='80104198'){
        const seasons=['26670671','30222063','34988765'];
        seasons.forEach((id,index)=>{
          if(id===item.id)return;
          const button=node('button','第'+(index+1)+'季');
          button.addEventListener('click',()=>show(card,{id},query,true));
          card.choices.append(button);
        });
      }
      const change = node('button','更换片名');
      change.addEventListener('click',() => {card.choices.firstChild.hidden = false;change.remove();});
      card.choices.append(change);
    } catch (error) {
      if (active === card) manual(card,error.message,query);
    }
  }

  const normalize = text => (text || '').normalize('NFKC').trim().toLowerCase();

  async function search(card, query, userChoice = false) {
    const revision=card.revision=(card.revision||0)+1;
    card.score.textContent = '';
    card.link.hidden = true;
    card.terms.replaceChildren();
    card.choices.replaceChildren();
    card.note.textContent = '正在匹配豆瓣条目…';
    try {
      const regional = normalize(query).replace(/[: ]/g,'');
      const lioness = ['諜戰行動母獅','谍战行动母狮'].includes(regional);
      const result = await request('search',{query:lioness?'特别行动：母狮':query,netflixId:userChoice?'':card.netflixId});
      if(lioness && !result.matches.length) Object.assign(result,await request('search',{query:'Lioness'}));
      if (active !== card) return;
      if(revision!==card.revision)return;
      const matches = result.matches.filter(item => !item.demo);
      const exact = matches.filter(item => item.query_exact || [item.title,...item.aliases].some(name => normalize(name) === normalize(query)));
      const sameYear = exact.filter(item => card.year && item.year === card.year);
      const preferred = verifiedTitles.get(card.netflixId);
      const linked = matches.find(m=>m.id===preferred?.id && m.query_exact);
      const best = linked || (lioness ? matches.find(m=>m.year==="2023" && /母狮/.test(m.title)) : sameYear.length === 1 ? sameYear[0]
        : exact.length === 1 && (!card.year || !exact[0].year || exact[0].year === card.year) ? exact[0]
        : userChoice && matches.length === 1 && !matches[0].candidateOnly ? matches[0] : null);
      if (best && !best.candidateOnly) return show(card,best,query,userChoice);
      manual(card,result.notice || (matches.length ? '请选择对应的豆瓣条目。' : '未找到匹配项，可以尝试英文名或简体片名。'),query);
      for (const item of matches.slice(0,12)) {
        const button = node('button',[item.title,item.year,item.aliases?.[0]].filter(Boolean).join(' · '));
        button.addEventListener('click',() => show(card,item,query,true));
        card.choices.append(button);
      }
    } catch (error) {
      if (active === card) manual(card,error.message,query);
    }
  }

  function scan() {
    const info = details();
    if (info && active?.key === info.key && active.scope === info.scope && active.host.isConnected) {
      if (info.anchor && info.anchor.nextElementSibling !== active.host) info.anchor.after(active.host);
      return;
    }
    
    active?.host.remove();
    active = null;
    if (!info) return;
    active = createCard(info);
    const card=active;
    card.memoryKey=/^\d+$/.test(info.netflixId)?'match:id:'+info.netflixId:
      info.title?'match:title:'+normalize(info.title)+'|'+info.year:null;
    if(card.memoryKey){
      chrome.storage.local.get(card.memoryKey).then(data=>{
        if(active!==card)return;
        const saved=data[card.memoryKey];
        if(saved && /^\d+$/.test(saved.id))show(card,saved,info.title);
        else resolveTitle(info);
      }).catch(()=>{if(active===card)resolveTitle(info)});
    }else resolveTitle(info);
  }

  function resolveTitle(info){
    const verified = verifiedTitles.get(info.netflixId);
    if (verified) show(active,verified,info.title);
    else if (info.title) search(active,info.title);
    else manual(active,'未能读取 Netflix 片名，请输入片名。');
  }

  const observer=new MutationObserver(() => {
    clearTimeout(pending);
    pending = setTimeout(scan,180);
  }); observer.observe(document.documentElement,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['alt']});
  window.addEventListener('popstate',scan);
  const timer=setInterval(scan,1200);
  window.addEventListener('review-lens-stop',()=>{
    observer.disconnect();clearTimeout(pending);clearInterval(timer);
    window.removeEventListener('popstate',scan);active=null;
  },{once:true});
  scan();
})();

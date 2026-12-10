const el = id => document.getElementById(id);
const status = el('status');
let active;
const fileMode = location.protocol === 'file:';
const extensionMode = location.protocol === 'chrome-extension:';
const apiBase = fileMode || extensionMode ? 'http://127.0.0.1:8767' : '';
if (fileMode || extensionMode) {
  el('api-docs').href = apiBase + '/docs';
  document.querySelector('.brand').href = location.pathname;
  el('local-help').hidden = false;
}


function node(tag, text, cls) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (cls) element.className = cls;
  return element;
}

async function api(path, signal) {
  const response = await fetch(apiBase + path, {signal});
  if (!response.ok) throw new Error('服务暂不可用，请重试。');
  return response.json();
}

function show(result) {
  const {title, rating, count, distribution, cloud, keywords, topics} = result;
  el('title').textContent = title.title;
  el('meta').textContent = [title.year, title.kind, result.imported ? '手动导入短评' : title.demo ? '离线样例 · 合成短评' : result.review_source || '豆瓣短评样本'].filter(Boolean).join(' · ');
  el('score').textContent = rating === null ? '暂无' : `${rating.toFixed(1)} / 10`;
  el('source').textContent = result.rating_source;
  el('warning').textContent = result.warnings.join(' ') || (count ? '' : '没有取得可分析的短评。');
  el('plots').hidden = el('topic-panel').hidden = !count;
  el('count').textContent = `SnowNLP · ${count} 条短评`;
  const colors = ['#ecff93', '#81dbc2', '#b5a8f7', '#efb897', '#d4e7cf'];
  const box=el('cloud');
  box.replaceChildren();
  if (!cloud.length) box.textContent='暂无关键词。';
  else {
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('width','100%');
    svg.setAttribute('role','img');
    svg.setAttribute('aria-label',cloud.map(t=>t.word+' '+t.count+'次').join('，'));
    const ctx=document.createElement('canvas').getContext('2d'), placed=[];
    const sorted=[...cloud].sort((a,b)=>b.count-a.count);
    const low=sorted.at(-1).count, high=sorted[0].count;
    sorted.forEach(({word,count},i)=>{
      const vertical=i%5===3;
      const size=19+65*Math.pow((count-low)/Math.max(1,high-low),.65);
      ctx.font='700 '+size+'px system-ui';
      const length=ctx.measureText(word).width;
      const w=(vertical?size:length)+7,h=(vertical?length:size)+7;
      for(let k=0;k<30000;k++){
        const angle=k*.21+i*2.4,r=2.6*Math.sqrt(k);
        const x=1.52*r*Math.cos(angle),y=r*Math.sin(angle);
        if(placed.some(b=>Math.abs(x-b.x)*2<w+b.w && Math.abs(y-b.y)*2<h+b.h)) continue;
        placed.push({x,y,w,h});
        const t=document.createElementNS(svg.namespaceURI,'text');
        t.setAttribute('transform','translate('+x+' '+y+')');
        t.setAttribute('text-anchor','middle');
        t.setAttribute('dominant-baseline','central');
        if(vertical)t.setAttribute('writing-mode','vertical-rl');
        t.style.font=ctx.font;t.setAttribute('fill',colors[i%colors.length]);
        const tip=document.createElementNS(svg.namespaceURI,'title');
        tip.textContent=word+' · '+count+' 次';
        t.textContent=word;t.append(tip);svg.append(t);break;
      }
    });
    const X=Math.max(...placed.map(b=>Math.abs(b.x)+b.w/2))+6;
    const Y=Math.max(...placed.map(b=>Math.abs(b.y)+b.h/2))+6;
    svg.setAttribute('viewBox',[-X,-Y,2*X,2*Y].join(' '));
    svg.style.maxHeight='410px';box.append(svg);
  }
  el('sentiment').replaceChildren(...Object.entries({positive:'正面',neutral:'中性',negative:'负面'}).map(([key, label]) => {
    const row = node('div', undefined, 'sent-row');
    const bar = node('progress');
    bar.max = count || 1;
    bar.value = distribution[key];
    bar.setAttribute('aria-label', label);
    row.append(node('span', label), bar, node('span', count ? Math.round(100 * distribution[key] / count) + '%' : '—'));
    return row;
  }));
  el('keywords').replaceChildren(...keywords.map(word => node('span', word, 'pill')));
  if (!keywords.length) el('keywords').textContent = '暂无重复出现的内容词。';
  el('topics').replaceChildren(...topics.map(topic => {
    const block = node('div', undefined, 'topic');
    block.append(node('strong', topic.terms.join(' · ')), node('small', `  ${topic.count} 条`), node('p', topic.example));
    return block;
  }));
  if (!topics.length) el('topics').textContent = '短评样本不足，暂无可展示的聚类主题。';
  el('result').hidden = false;
}

async function choose(item, button) {
  active?.abort();
  const task = active = new AbortController();
  for (const candidate of el('matches').children) candidate.setAttribute('aria-pressed', candidate === button);
  status.textContent = '正在实时采集并分析，目标 100 条短评…';
  el('result').hidden = true;
  try {
    let result;
    if (extensionMode) {
      const reply = await chrome.runtime.sendMessage({type:'review-lens-analysis',id:item.id});
      if (!reply?.data) throw new Error(reply?.error || '实时采集失败，请重试。');
      result = reply.data;
    } else {
      result = await api('/api/analysis/' + encodeURIComponent(item.id), task.signal);
    }
    if (task !== active) return;
    show(result);
    status.textContent = '';
  } catch (error) {
    if (task === active) status.textContent = error instanceof TypeError ? '连接不上本地分析服务，请先运行 start.command。' : error.message;
  }
}

async function search() {
  const query = el('query').value.trim();
  if (!query) return;
  if (fileMode) {
    location.assign(apiBase + '/?' + new URLSearchParams({q:query,mode:'live'}));
    return;
  }
  active?.abort();
  const task = active = new AbortController();
  const matches = el('matches');
  matches.hidden = el('result').hidden = true;
  matches.replaceChildren();
  status.textContent = '正在匹配作品…';
  try {
    const data = await api('/api/titles?' + new URLSearchParams({q:query, mode:'live'}), task.signal);
    if (task !== active) return;
    el('local-help').hidden = true;
    data.matches = data.matches.filter(item => !item.demo);
    if (data.notice?.includes('样例')) data.notice = '豆瓣实时搜索暂不可用。';
    status.textContent = [data.notice, data.notice ? '' : data.matches.length ? '请选择作品。' : '没有匹配项，试试完整片名。'].filter(Boolean).join(' ');
    for (const item of data.matches) {
      const button = node('button', item.title, 'candidate');
      button.setAttribute('aria-pressed', 'false');
      button.append(node('small', [...item.aliases, item.year, item.demo ? '样例' : '豆瓣'].filter(Boolean).join(' · ')));
      button.addEventListener('click', () => choose(item, button));
      matches.append(button);
    }
    matches.hidden = !data.matches.length;
    if (data.matches.length === 1 && !data.matches[0].candidateOnly) choose(data.matches[0], matches.firstElementChild);
  } catch (error) {
    if (task === active) status.textContent = error instanceof TypeError ? '连接不上本地分析服务，请先运行 start.command。' : error.message;
  }
}
el('search').addEventListener('submit',event => {event.preventDefault();search();});
const query = new URLSearchParams(location.search).get('q');
if (query) {
  el('query').value = query.slice(0,160);
  search();
}

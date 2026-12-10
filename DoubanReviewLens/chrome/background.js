chrome.runtime.onInstalled.addListener(() => {
  chrome.tabs.query({url:['https://www.netflix.com/*','https://netflix.com/*']}).then(tabs=>{
    for(const tab of tabs) chrome.scripting.executeScript({target:{tabId:tab.id},files:['inline.js']}).catch(()=>{});
  });
  chrome.contextMenus.create({
    id: 'review-lens', title: '查看「%s」的总体评分与关键词', contexts: ['selection'],
    documentUrlPatterns: ['https://www.netflix.com/*']
  });
});
chrome.contextMenus.onClicked.addListener(info => {
  if (info.menuItemId !== 'review-lens' || !info.selectionText?.trim()) return;
  const params = new URLSearchParams({q:info.selectionText.trim().slice(0, 160)});
  chrome.windows.create({url:chrome.runtime.getURL('report.html?' + params),type:'popup',width:450,height:470});
});

const BASE = 'http://127.0.0.1:8767';

async function local(path, options) {
  const response = await fetch(BASE + path, {...options, signal:AbortSignal.timeout(27000)}).catch(()=>{throw Error('本机服务连接失败，请启动新版 start.command。')});
  if (!response.ok) throw new Error((await response.json()).detail || '请启动新版服务');
  return response.json();
}

async function lookup(query,netflixId){
  const params=new URLSearchParams({q:query,netflix_id:netflixId||''});
  return waitFor(await local('/api/lookup?'+params,{method:'POST'}));
}
async function liveAnalysis(id){
  return waitFor(await local('/api/live/'+id,{method:'POST'}));
}
async function waitFor({job}){
  for(let i=0;i<240;i++){
    await new Promise(resolve=>setTimeout(resolve,1000));
    const {result}=await local('/api/jobs/'+job);
    if(result)return result;
  }
  throw Error('采集超时，请稍后重试。');
}

chrome.runtime.onMessage.addListener((message,sender,respond) => {
  const origin = new URL(sender.url).origin;
  if (message.type === 'open-live-report' && origin === BASE && sender.tab) {
    chrome.tabs.update(sender.tab.id,{url:chrome.runtime.getURL('report.html?' + new URLSearchParams({q:message.query}))});
    return;
  }
  if (!['https://www.netflix.com','https://netflix.com',new URL(chrome.runtime.getURL('/')).origin].includes(origin)) return;
  if (message.type === 'review-lens-report' && /^\d+$/.test(message.id)) {
    chrome.tabs.create({url:chrome.runtime.getURL('report.html?q=' + encodeURIComponent('https://movie.douban.com/subject/' + message.id + '/'))});
    return;
  }
  let task;
  if (message.type === 'review-lens-analysis' && /^\d{1,12}$/.test(message.id)) task = liveAnalysis(message.id);
  else if (message.type === 'review-lens-search') task = lookup(message.query,message.netflixId);
  else return;
  task.then(data => respond({data})).catch(error => respond({error:error.message}));
  return true;
});
